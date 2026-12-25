"""Use the calibrated geophysics engine for file-based extraction."""

import math

import numpy as np
from scipy.ndimage import distance_transform_edt

from .engine import extract
from .line_core import _read_grayscale_image
from .outputs import write_response_raster
from .raster_backend import clip_line, open_raster, valid_region, validate_geophysics_grid, write_vectors


def _fill_grid(image, *, enabled, limit):
    valid = np.isfinite(image)
    missing = int(image.size - np.count_nonzero(valid))
    fraction = missing / image.size
    if not missing:
        return image, valid, missing, fraction
    if not enabled:
        raise ValueError('Geophysical FFT filters require a complete grid; fill gaps explicitly before processing.')
    if fraction > limit:
        raise ValueError(f'Gap fraction {fraction:.6g} exceeds max_gap_fraction {limit:.6g}.')
    if missing == image.size:
        raise ValueError('Gap filling requires at least one finite cell.')
    nearest = distance_transform_edt(~valid, return_distances=False, return_indices=True)
    filled = image.copy()
    filled[~valid] = image[tuple(nearest[:, ~valid])]
    return filled, valid, missing, fraction


def _clipped_pairs(pairs, region):
    for line, attributes in pairs:
        for part in clip_line(line, region):
            dx, dy = np.subtract(part.coords[-1], part.coords[0])
            yield part, dict(attributes, azimuth=math.degrees(math.atan2(dx, dy)) % 180)


def extract_file(geotiff, out_base, *, options, cancelled, minimum_length_m=None,
                 fill_gaps=False, max_gap_fraction=.10):
    """Use the calibrated array engine with the established file outputs."""
    with open_raster(geotiff) as source:
        validate_geophysics_grid(source)
        image = _read_grayscale_image(source, rgb_conversion='average')
        image, valid, missing, fraction = _fill_grid(image, enabled=fill_gaps, limit=max_gap_fraction)
        transform = source.transform
        pixel_size = transform.a
        result = extract(image, pixel_size=pixel_size, transform=transform,
                         profile='geophysics', cancelled=cancelled, method=options['method'],
                         threshold=options['threshold'], normalization=options['normalization'],
                         heights=[pixel_size * value for value in options['heights_cells']],
                         scales=[pixel_size * value for value in options['scales_cells']])
        crs = source.crs
    pairs = zip(result.lines, result.attributes)
    if missing and result.lines:
        pairs = _clipped_pairs(pairs, valid_region(valid, transform))
    pairs = [(line, attributes) for line, attributes in pairs
             if minimum_length_m is None or line.length >= minimum_length_m]
    records = [dict(id=index, mode='geophysics', map_len=line.length, angle=attributes['azimuth'],
                    method=attributes['method'], strength=attributes['strength'], profile='geophysics')
               for index, (line, attributes) in enumerate(pairs)]
    write_vectors(out_base, records, [line for line, _ in pairs], crs)
    outputs = {'lineaments': str(out_base.with_suffix('.shp')),
               'geopackage': str(out_base.with_suffix('.gpkg'))}
    if result.azimuth is not None:
        raster = out_base.with_name('anisotropy.tif')
        write_response_raster(result, raster, crs, transform, valid=valid if missing else None)
        outputs['anisotropy'] = str(raster)
    return outputs, {'filled_cells': missing, 'filled_fraction': fraction}
