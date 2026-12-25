"""GeoPackage writer shared by both routes; prefer host GDAL inside QGIS."""
from pathlib import Path
import json

import numpy as np

SCHEMA = {'route': 'str', 'method': 'str', 'length': 'float', 'azimuth': 'float',
          'strength': 'float', 'scale': 'float', 'height': 'float'}


def _write_fiona(result, destination, crs):
    import fiona
    from shapely.geometry import mapping

    with fiona.open(destination, 'w', driver='GPKG', layer='lineaments',
                    crs=crs, schema={'geometry': 'LineString', 'properties': SCHEMA}) as layer:
        for line, record in zip(result.lines, result.attributes):
            layer.write({'geometry': mapping(line), 'properties': record})
    if result.points:
        with fiona.open(destination, 'w', driver='GPKG', layer='worms', crs=crs,
                        schema={'geometry': 'Point', 'properties': {'height': 'float', 'amplitude': 'float'}}) as layer:
            for x, y, height, amplitude in result.points:
                layer.write({'geometry': {'type': 'Point', 'coordinates': (x, y)},
                             'properties': {'height': height, 'amplitude': amplitude}})


def _write_gdal(result, destination, reference):
    from osgeo import ogr

    dataset = ogr.GetDriverByName('GPKG').CreateDataSource(str(destination))
    if dataset is None:
        raise OSError('Could not create GeoPackage.')
    layer = dataset.CreateLayer('lineaments', reference, ogr.wkbLineString)
    for name, kind in SCHEMA.items():
        layer.CreateField(ogr.FieldDefn(name, ogr.OFTString if kind == 'str' else ogr.OFTReal))
    for line, record in zip(result.lines, result.attributes):
        feature = ogr.Feature(layer.GetLayerDefn())
        feature.SetGeometry(ogr.CreateGeometryFromWkb(line.wkb))
        for key, value in record.items():
            if value is not None:
                feature.SetField(key, value)
        if layer.CreateFeature(feature) != 0:
            raise OSError('Could not write lineament.')
    if result.points:
        points = dataset.CreateLayer('worms', reference, ogr.wkbPoint)
        for name in ('height', 'amplitude'):
            points.CreateField(ogr.FieldDefn(name, ogr.OFTReal))
        for x, y, height, amplitude in result.points:
            feature = ogr.Feature(points.GetLayerDefn())
            geometry = ogr.Geometry(ogr.wkbPoint)
            geometry.AddPoint_2D(x, y)
            feature.SetGeometry(geometry)
            feature.SetField('height', height)
            feature.SetField('amplitude', amplitude)
            if points.CreateFeature(feature) != 0:
                raise OSError('Could not write worm vertex.')
    dataset = None

def write_response_raster(result, raster, crs, transform, *, valid=None):
    """Write strength, or azimuth and coherence, on the input grid."""
    bands = [('strength', result.strength)] if result.azimuth is None else [
        ('azimuth_degrees', result.azimuth), ('coherence', result.strength),
    ]
    nodata = -9999. if valid is not None else None
    if valid is not None:
        bands = [(name, np.where(valid, array, nodata)) for name, array in bands]
    ny, nx = result.strength.shape
    a, b, c, d, e, f = tuple(transform)[:6]
    try:
        from osgeo import gdal
    except ImportError:
        import rasterio
        from affine import Affine

        with rasterio.open(raster, 'w', driver='GTiff', height=ny, width=nx,
                           count=len(bands), dtype='float32', crs=crs, nodata=nodata,
                           transform=Affine(a, b, c, d, e, f)) as dataset:
            for index, (name, array) in enumerate(bands, 1):
                dataset.write(array.astype('float32'), index)
                dataset.set_band_description(index, name)
    else:
        from .raster_backend import reference_crs

        dataset = gdal.GetDriverByName('GTiff').Create(str(raster), nx, ny, len(bands), gdal.GDT_Float32)
        if dataset is None:
            raise OSError(f'Could not create response raster: {raster}')
        dataset.SetGeoTransform((c, a, b, f, d, e))
        dataset.SetProjection(reference_crs(crs).to_wkt())
        for index, (name, array) in enumerate(bands, 1):
            band = dataset.GetRasterBand(index)
            band.SetDescription(name)
            if nodata is not None:
                band.SetNoDataValue(nodata)
            if band.WriteArray(array) != 0:
                raise OSError(f'Could not write response raster: {raster}')
        band = None
        dataset = None


def write_result(result, destination, crs, *, raster=None, transform=None):
    destination = Path(destination)
    if destination.suffix.lower() != '.gpkg':
        raise ValueError('The vector destination must end in .gpkg.')
    for path in (destination, raster):
        if path is not None and Path(path).exists():
            raise FileExistsError(path)
    if raster is not None and transform is None:
        raise ValueError('A raster transform is required.')
    # Resolve the writer and the CRS before reserving anything: a request that
    # cannot start must not leave a record that blocks the corrected retry.
    try:
        from osgeo import osr
    except ImportError:
        reference = None
        try:
            from fiona.crs import CRS
            from fiona.errors import CRSError
        except ImportError as exc:
            raise RuntimeError('Install mirage-geo[io] outside QGIS.') from exc
        try:
            CRS.from_user_input(crs)
        except CRSError as exc:
            raise ValueError('Invalid output CRS.') from exc
    else:
        reference = osr.SpatialReference()
        if reference.SetFromUserInput(str(crs)) != 0:
            raise ValueError('Invalid output CRS.')
        reference.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Keep a permanent reservation record: interrupted writes are inspectable.
    reservation = destination.with_suffix('.mirage-reservation.json')
    with reservation.open('x', encoding='utf-8') as handle:
        json.dump({'status': 'writing', 'output': str(destination)}, handle)
    if destination.exists():
        raise FileExistsError(destination)
    try:
        if reference is None:
            _write_fiona(result, destination, crs)
        else:
            _write_gdal(result, destination, reference)
        if raster is not None:
            write_response_raster(result, raster, crs, transform)
    except Exception as error:
        reservation.write_text(json.dumps({'status': 'failed', 'output': str(destination),
                                           'error': str(error)}), encoding='utf-8')
        raise
    reservation.write_text(json.dumps({'status': 'complete', 'output': str(destination)}), encoding='utf-8')
    return str(destination)
