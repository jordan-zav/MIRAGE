"""Raster checks and output destinations for the guided panel."""

import math
import os
from pathlib import Path

import numpy as np
from osgeo import gdal
from qgis.core import QgsProject

from .core.raster_backend import GDALSource


def suggest_output(layer):
    if layer is None:
        return ''
    raster = Path(layer.source())
    project = QgsProject.instance().homePath()
    local = raster.is_absolute() and raster.is_file()
    base = raster.parent if local else Path(project) if project else None
    if base is None or not base.is_dir():
        return ''
    stem = (raster.stem if local else 'raster') + '_mirage'
    output = base / stem
    suffix = 2
    while os.path.lexists(output):
        output = base / f'{stem}_{suffix}'
        suffix += 1
    return str(output)


def check_output(path):
    if not path:
        raise ValueError('Choose a new output folder.')
    output = Path(path)
    if not output.is_absolute():
        raise ValueError('Enter an absolute path or use Browse to choose a folder.')
    if os.path.lexists(output) and (not output.is_dir() or any(output.iterdir()) or output.is_symlink()):
        raise ValueError('The output path is in use. Choose a new or empty folder.')
    return str(output)


def default_scales(layer, *, calibrated):
    """Starting lengths in metres, proportional to the native cell size.

    Tonal multiples equal 280, 30, 120 and 4 m on a 10 m grid. Calibrated
    methods already drop curves below four cells, so their starting minimum
    adds no stricter filter.
    """
    if layer is None or not layer.isValid() or layer.crs().isGeographic():
        return {}
    cell = abs(layer.rasterUnitsPerPixelX())
    if not math.isfinite(cell) or cell <= 0:
        return {}
    return {'MIN_LENGTH_M': (4 if calibrated else 28) * cell,
            'SMOOTHING_M': 3 * cell, 'GAP_M': 12 * cell, 'SIMPLIFY_M': .4 * cell}


def grid_notices(layer, limit, *, geophysics, adaptive, calibrated):
    """Return visible notices and whether any of them prevent running."""
    if layer is None:
        return [], False
    if not layer.isValid() or layer.providerType() != 'gdal':
        return ['Choose a valid local raster supported by GDAL.'], True
    notices = []
    blocked = False
    with GDALSource(layer.source()) as source:
        if source.count not in (1, 3, 4) or (
                source.count == 4 and source.colorinterp[3] != gdal.GCI_AlphaBand):
            notices.append('Use a single-band, RGB or RGBA raster with an explicit alpha band.')
            blocked = True
        crs = source.crs
        if crs is None:
            return [*notices, 'Raster has no CRS. Assign the correct source CRS and reload it.'], True
        factors = [axis.unit_conversion_factor for axis in crs.axis_info[:2]]
        if not crs.is_projected or len(factors) != 2 or not np.allclose(factors, [1, 1]):
            grid_type = 'Geographic CRS' if crs.is_geographic else 'Non-metric CRS'
            notices.append(f'{grid_type}. Reproject to a projected CRS in metres for physical scales.')
            blocked |= geophysics or adaptive
        t = source.transform
        x, y = math.hypot(t.a, t.d), math.hypot(t.b, t.e)
        if min(x, y) <= 0 or not math.isclose(x, y, rel_tol=1e-6):
            notices.append('Pixels are not square. Warp to a square grid for physical scales.')
            blocked |= geophysics or adaptive
        if geophysics and (t.a <= 0 or t.e >= 0 or abs(t.b) > 1e-12 or abs(t.d) > 1e-12):
            notices.append('Geophysics needs a north-up grid. Warp to remove rotation or shear.')
            blocked = True
        elif adaptive and not math.isclose(t.a*t.b + t.d*t.e, 0, abs_tol=x*y*1e-6):
            notices.append('Pixels are skewed. Warp to an orthogonal grid before comparing.')
            blocked = True
        minimum = 8 if calibrated else 3
        if min(source.width, source.height) < minimum:
            notices.append(f'Raster is smaller than {minimum} × {minimum} pixels. Choose a larger grid.')
            blocked = True
        cells = source.width * source.height
        if cells > limit:
            notices.append(f'{cells:,} pixels exceed the {limit:,} limit. Crop the raster or adjust Advanced.')
            blocked = True
    return notices, blocked


def gap_fraction(layer):
    """Count cells that are masked, non-finite or outside the alpha footprint."""
    with GDALSource(layer.source()) as source:
        dataset = source.dataset
        width, height = source.width, source.height
        rows_per_block = max(1, 262144 // width)
        missing = 0
        for y in range(0, height, rows_per_block):
            rows = min(rows_per_block, height - y)
            window = (0, y, width, rows)
            valid = np.ones((rows, width), dtype=bool)
            for number in range(1, min(source.count, 3) + 1):
                band = dataset.GetRasterBand(number)
                values = band.ReadAsArray(*window, buf_type=gdal.GDT_Float32)
                valid &= np.isfinite(values) & (band.GetMaskBand().ReadAsArray(*window) != 0)
            if source.count == 4:
                valid &= dataset.GetRasterBand(4).ReadAsArray(*window) > 0
            missing += valid.size - np.count_nonzero(valid)
    return missing / (width * height)
