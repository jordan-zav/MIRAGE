"""Synthetic checks for masking, spatial units and non-destructive execution."""

import hashlib
import json
from pathlib import Path
import sys

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.enums import ColorInterp
from rasterio.transform import from_origin
from shapely.geometry import box

from mirage.line_core import _line_record, _normalize_image, first_vertical_derivative, second_vertical_derivative
from mirage.pipeline import run_extraction_job
from mirage.raster_backend import inspect_raster


def raster(path, values, *, crs='EPSG:32718', transform=None, nodata=None, alpha=False):
    values = np.asarray(values)
    if values.ndim == 2:
        values = values[None]
    with rasterio.open(path, 'w', driver='GTiff', width=values.shape[2], height=values.shape[1],
                       count=values.shape[0], dtype=values.dtype, crs=crs,
                       transform=transform or from_origin(300000, 8900000, 10, 10), nodata=nodata) as dataset:
        dataset.write(values)
        if alpha:
            dataset.colorinterp = (ColorInterp.red, ColorInterp.green, ColorInterp.blue, ColorInterp.alpha)
    return path


def stripe():
    result = np.zeros((96, 96), dtype='float32')
    result[46:50, 10:86] = 255
    return result


def run(path, output, **overrides):
    args = dict(geotiff=str(path), out_dir=str(output), radi=2, gthr=60, lthr=8,
                fthr=0, athr=20, dthr=10)
    args.update(overrides)
    return run_extraction_job(**args)


def test_valid_values_control_normalization_not_nodata_sentinel():
    image = np.array([[2., 4.], [np.nan, 6.]])
    result = _normalize_image(image)
    assert result[0, 0] == 0
    assert result[1, 1] == pytest.approx(1, abs=1e-6)
    assert result[0, 1] == result[1, 0]


def test_entirely_invalid_data_is_rejected():
    with pytest.raises(ValueError, match='no valid'):
        _normalize_image(np.full((8, 8), np.nan))


@pytest.mark.parametrize('nodata', [-9999., np.nan])
def test_nodata_is_not_exported_as_linework(tmp_path, nodata):
    values = stripe()
    values[:, 40:56] = nodata
    source = raster(tmp_path/'mask.tif', values, nodata=nodata)
    report = run(source, tmp_path/'out')
    lines = gpd.read_file(report['outputs']['geopackage'])
    invalid = box(300400.1, 8899040, 300559.9, 8900000)
    assert not lines.geometry.intersects(invalid).any()


def test_rgba_transparent_pixels_are_not_exported(tmp_path):
    values = stripe().astype('uint8')
    rgba = np.stack([values, values, values, np.full_like(values, 255)])
    rgba[3, :, 40:56] = 0
    source = raster(tmp_path/'alpha.tif', rgba, alpha=True)
    result = run(source, tmp_path/'out')
    lines = gpd.read_file(result['outputs']['geopackage'])
    assert not lines.geometry.intersects(box(300400.1, 8899040, 300559.9, 8900000)).any()


@pytest.mark.parametrize('crs,transform', [
    ('EPSG:4326', from_origin(-70, -10, .001, .001)),
    ('EPSG:32718', from_origin(300000, 8900000, 10, 20)),
    ('EPSG:2277', from_origin(300000, 8900000, 10, 10)),
])
def test_geophysics_rejects_unsupported_spatial_units(tmp_path, crs, transform):
    source = raster(tmp_path/'input.tif', stripe(), crs=crs, transform=transform)
    with pytest.raises(ValueError, match='projected metric|square pixels|metres'):
        run(source, tmp_path/'out', extraction_mode='geophysics')


def test_geophysics_rejects_gaps_instead_of_filling_fft_data(tmp_path):
    values = stripe()
    values[0, 0] = -9999
    source = raster(tmp_path/'gap.tif', values, nodata=-9999)
    with pytest.raises(ValueError, match='complete grid'):
        run(source, tmp_path/'out', extraction_mode='geophysics')


def test_gap_fill_clips_lines_and_enforces_limit(tmp_path):
    values = stripe()
    values[:, 42:48] = -9999
    source = raster(tmp_path/'gap.tif', values, nodata=-9999)
    options = dict(extraction_mode='geophysics', geophysics_method='thdr', fill_gaps=True)
    summary = run(source, tmp_path/'out', **options)
    gap_fill = summary['gap_fill']
    assert gap_fill['filled_cells'] == 576
    assert gap_fill['filled_fraction'] == .0625
    assert gap_fill['warning'] in Path(summary['outputs']['report_markdown']).read_text(encoding='utf-8')
    invalid = box(300420.001, 8899040, 300479.999, 8900000)
    lines = gpd.read_file(summary['outputs']['geopackage'])
    assert not lines.empty
    assert not lines.geometry.intersects(invalid).any()
    assert list(lines.map_len) == pytest.approx(list(lines.length))
    with pytest.raises(ValueError, match='exceeds max_gap_fraction'):
        run(source, tmp_path/'fail', **options, max_gap_fraction=.06)


def test_gap_fill_preserves_anisotropy_nodata(tmp_path):
    values = stripe()
    values[40:42, 20:24] = np.nan
    source = raster(tmp_path/'gap.tif', values, nodata=np.nan)
    summary = run(source, tmp_path/'out', extraction_mode='geophysics',
                  geophysics_method='anisotropy', fill_gaps=True)
    with rasterio.open(summary['outputs']['anisotropy']) as result:
        assert result.nodata is not None
        expected = np.broadcast_to(~np.isfinite(values), (2, *values.shape))
        np.testing.assert_array_equal(result.read(masked=True).mask, expected)


@pytest.mark.parametrize('method', ['worming', 'thdr', 'wavelets', 'anisotropy'])
def test_calibrated_file_methods_report_actual_options(tmp_path, method):
    if method == 'wavelets':
        pytest.importorskip('pywt')
    source = raster(tmp_path/'input.tif', stripe())
    summary = run(source, tmp_path/'out', extraction_mode='geophysics',
                  geophysics_method=method, geophysics_threshold=.35,
                  geophysics_normalization='percentile')
    effective = summary['effective_geophysics']
    assert effective['method'] == method
    assert 'validation_f1' not in effective
    if method == 'anisotropy':
        assert effective['threshold'] is effective['normalization'] is None
        assert gpd.read_file(summary['outputs']['geopackage']).empty
        with rasterio.open(summary['outputs']['anisotropy']) as result, rasterio.open(source) as original:
            assert result.descriptions == ('azimuth_degrees', 'coherence')
            assert (result.crs, result.transform, result.shape) == (original.crs, original.transform, original.shape)
        assert 'anisotropy.tif' in Path(summary['outputs']['report_markdown']).read_text(encoding='utf-8')
    else:
        assert (effective['threshold'], effective['normalization']) == (.35, 'percentile')
        assert summary['lineaments']['count'] > 0


@pytest.mark.parametrize('options', [
    {'geophysics_profile': 'legacy-v120', 'geophysics_method': 'worming'},
    {'extraction_mode': 'geometry', 'geophysics_normalization': 'maximum'},
    {'geophysics_threshold': 1.01}, {'geophysics_normalization': 'mean'},
])
def test_invalid_calibrated_file_options(tmp_path, options):
    source = raster(tmp_path/'input.tif', stripe())
    args = {'extraction_mode': 'geophysics', **options}
    with pytest.raises(ValueError, match='calibrated geophysics|threshold|normalization'):
        run(source, tmp_path/'out', **args)


def test_default_geometry_parity_with_published_141(tmp_path):
    from mirage import extract

    image = np.zeros((64, 64), dtype='float32')
    image[20:24, 4:60] = 255
    image[36:40, 5:59] = 150
    source = raster(tmp_path/'parity.tif', image)

    def fingerprint(lines):
        return hashlib.sha256(b''.join(sorted(line.wkb for line in lines))).hexdigest()

    # WKB fingerprints generated from v1.4.1 (ddea5e1) on this same fixture.
    assert fingerprint(extract(image).lines) == 'c44a137caec15882b3f9404a68a6ea46312224cf0d10ef730d53ca13b9409ae2'
    cases = [
        ('signature', None, '7768a4c7cf3e16de7d9ebb424a83e2fcae177574fc8c80fabfc25b1ca92a8b25'),
        ('geometry', None, '7768a4c7cf3e16de7d9ebb424a83e2fcae177574fc8c80fabfc25b1ca92a8b25'),
        ('geophysics', 'legacy-v120', '15dc70d50f49de1cd89d830dc0c60b02a529935cd8359fe844a487e36ea99edc'),
        ('geophysics', None, '9f207ddf1b7a7981704f042630b4ba26e5b669ed129e3fda6a87cebb7467533e'),
    ]
    for mode, profile, expected in cases:
        report = run(source, tmp_path/(profile or mode), extraction_mode=mode, geophysics_profile=profile)
        assert fingerprint(gpd.read_file(report['outputs']['geopackage']).geometry) == expected


@pytest.mark.parametrize('change', [{'workers': 0}, {'workers': 17}, {'fthr': float('nan')},
                                   {'rgb_conversion': 'unknown'}, {'lthr': 1}, {'max_pixels': 20}] )
def test_invalid_settings_fail_clearly(tmp_path, change):
    source = raster(tmp_path/'input.tif', stripe())
    with pytest.raises(ValueError):
        run(source, tmp_path/'out', **change)


def test_missing_crs_is_rejected_before_output_is_created(tmp_path):
    source = raster(tmp_path/'input.tif', stripe(), crs=None)
    with pytest.raises(ValueError, match='no CRS'):
        run(source, tmp_path/'out')
    assert not (tmp_path/'out').exists()


def test_existing_output_is_preserved(tmp_path):
    source = raster(tmp_path/'input.tif', stripe())
    output = tmp_path/'out'
    result = run(source, output)
    report = Path(result['outputs']['report']).read_bytes()
    with pytest.raises(FileExistsError):
        run(source, output)
    assert Path(result['outputs']['report']).read_bytes() == report


def test_manifest_and_report_include_finished_outputs_and_version(tmp_path):
    source = raster(tmp_path/'input.tif', stripe())
    result = run(source, tmp_path/'out', profile='Synthetic check', compute_mode='cpu')
    stored = json.loads(Path(result['outputs']['report']).read_text(encoding='utf-8'))
    state = json.loads((tmp_path/'out/mirage_run.json').read_text(encoding='utf-8'))
    assert stored['outputs']['report_markdown'] == result['outputs']['report_markdown']
    assert stored['profile'] == 'Synthetic check'
    assert len(stored['input_sha256']) == 64
    assert state['status'] == 'complete'


def test_markdown_report_lists_only_the_controls_that_were_applied(tmp_path):
    values = np.tile(np.tanh((np.arange(96)-47)/3), (96, 1)).astype('float32')
    source = raster(tmp_path/'field.tif', values)
    calibrated = run(source, tmp_path/'calibrated', extraction_mode='geophysics')
    text = Path(calibrated['outputs']['report_markdown']).read_text(encoding='utf-8')
    assert calibrated['legacy_controls_applied'] is False
    assert 'Perfil Geofísico Calibrado' in text
    assert '**Método:** '+calibrated['effective_geophysics']['method'] in text
    assert 'Parámetros Utilizados' not in text and '(GTHR):' not in text
    legacy = run(source, tmp_path/'legacy', extraction_mode='geophysics',
                 geophysics_profile='legacy-v120', geophys_filters='TDR')
    text = Path(legacy['outputs']['report_markdown']).read_text(encoding='utf-8')
    assert legacy['legacy_controls_applied'] is True
    assert 'Parámetros Utilizados' in text and '(GTHR):' in text
    assert 'Perfil Geofísico Calibrado' not in text


def test_missing_raster_backends_name_the_io_extra(tmp_path, monkeypatch):
    from mirage.raster_backend import open_raster
    monkeypatch.setitem(sys.modules, 'osgeo', None)
    monkeypatch.setitem(sys.modules, 'rasterio', None)
    with pytest.raises(ImportError, match=r'mirage-geo\[io\]'):
        open_raster(tmp_path/'absent.tif')


def test_cancellation_marks_run_without_publishing_outputs(tmp_path):
    source = raster(tmp_path/'input.tif', stripe())
    with pytest.raises(InterruptedError):
        run(source, tmp_path/'out', cancelled=lambda: True)
    assert json.loads((tmp_path/'out/mirage_run.json').read_text())['status'] == 'cancelled'
    assert not (tmp_path/'out/lineaments.gpkg').exists()


def test_periodic_vertical_derivatives_match_analytic_wavenumber():
    x = np.arange(64)*10
    wavenumber = 2*np.pi*4/(64*10)
    image = np.repeat(np.sin(wavenumber*x)[None, :], 48, axis=0)
    assert np.allclose(first_vertical_derivative(image, 10), wavenumber*image, atol=1e-12)
    assert np.allclose(second_vertical_derivative(image, 10), wavenumber**2*image, atol=1e-12)


def test_rotated_geophysics_is_rejected(tmp_path):
    from rasterio.transform import Affine
    source = raster(tmp_path/'input.tif', stripe(), transform=Affine(10, 1, 300000, 0, -10, 8900000))
    with pytest.raises(ValueError, match='north-up'):
        run(source, tmp_path/'out', extraction_mode='geophysics')


def test_raster_limit_can_be_checked_without_reading_pixel_values(tmp_path):
    source = raster(tmp_path/'input.tif', stripe())
    with pytest.raises(ValueError, match='pixel limit'):
        inspect_raster(source, max_pixels=100)


def test_no_detection_is_a_complete_empty_vector_result(tmp_path):
    source = raster(tmp_path/'constant.tif', np.ones((64, 64), dtype='float32'))
    report = run(source, tmp_path/'out')
    assert report['lineaments']['count'] == 0
    assert gpd.read_file(report['outputs']['geopackage']).empty
    assert gpd.read_file(report['outputs']['lineaments']).empty
    assert json.loads((tmp_path/'out/mirage_run.json').read_text())['status'] == 'complete'


def test_pixel_length_is_distinct_from_map_length_on_rectangular_grid():
    from rasterio.transform import Affine
    from shapely.geometry import LineString
    transform = Affine(10, 0, 300000, 0, -20, 8900000)
    line = LineString([transform*(0, 0), transform*(1, 1), transform*(2, 2)])
    record = _line_record(1, line, 'signature', 2, 60, 2, 0, 20, 10, 20, transform=transform)
    assert record['pix_len'] == pytest.approx(2*np.sqrt(2))
    assert record['map_len'] == pytest.approx(2*np.sqrt(10**2+20**2))


def test_geographic_simplification_requires_reprojection_or_zero_tolerance(tmp_path):
    source = raster(tmp_path/'geographic.tif', stripe(), crs='EPSG:4326',
                    transform=from_origin(-70, -10, .0001, .0001))
    with pytest.raises(ValueError, match='FTHR=0'):
        run(source, tmp_path/'out', fthr=4)
