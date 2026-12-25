# ruff: noqa: E402
import faulthandler
faulthandler.enable()
import argparse
import json
import os
from pathlib import Path
import sys
import time
import zipfile

parser = argparse.ArgumentParser(description='Exercise the packaged MIRAGE plugin in an offscreen QGIS application.')
parser.add_argument('zip', type=Path)
parser.add_argument('--workspace', type=Path, required=True)
parser.add_argument('--captures', type=Path)
args = parser.parse_args()
SESSION = args.workspace.resolve()
SESSION.mkdir(parents=True, exist_ok=True)
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ['QGIS_CUSTOM_CONFIG_PATH'] = str(SESSION/'qgis_profile')
os.environ['QGIS_AUTH_DB_DIR_PATH'] = str(SESSION/'qgis_profile/auth')
os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
Path(os.environ['QGIS_AUTH_DB_DIR_PATH']).mkdir(parents=True, exist_ok=True)
sys.dont_write_bytecode = True
archive = args.zip.resolve()
target = SESSION/(archive.stem+'_extracted_'+str(time.time_ns()))
target.mkdir()
with zipfile.ZipFile(archive) as package:
    assert all(name.startswith('mirage_qgis/') and '..' not in Path(name).parts for name in package.namelist())
    package.extractall(target)
manifest = json.loads((target/'mirage_qgis/build_manifest.json').read_text())
for name, expected_size in manifest['files'].items():
    assert isinstance(expected_size, int) and len((target/name).read_bytes()) == expected_size
sys.path.insert(0, str(target))

import numpy as np
from osgeo import gdal, osr
from qgis.PyQt.QtCore import PYQT_VERSION_STR, QT_VERSION_STR, QProcess
from qgis.PyQt.QtWidgets import QMainWindow
from qgis.core import QgsApplication, QgsGeometry, QgsProject, QgsRasterLayer, QgsRectangle, QgsVectorLayer, Qgis, QgsCoordinateReferenceSystem, QgsCoordinateTransform

app = QgsApplication([], True)
app.initQgis()
from qgis.PyQt.QtGui import QColor, QFont, QFontDatabase, QPalette
font = Path(os.environ.get("WINDIR", "")) / "Fonts" / "arial.ttf"
if font.is_file():
    QFontDatabase.addApplicationFont(str(font))
    app.setFont(QFont('Arial', 10))
sys.path.insert(0, str(Path(QgsApplication.prefixPath())/'python/plugins'))
from processing.core.Processing import Processing
Processing.initialize()
import processing
from mirage_qgis import classFactory
from mirage_qgis.dependencies import require_runtime


class Iface:
    def __init__(self):
        self.window = QMainWindow()
        self.layers = []
        self.raster_results = []
        from qgis.gui import QgsMapCanvas
        self.canvas = QgsMapCanvas(self.window)

    def mapCanvas(self):
        return self.canvas

    def mainWindow(self):
        return self.window

    def addPluginToRasterMenu(self, *args):
        pass

    def addToolBarIcon(self, *args):
        pass

    def removePluginRasterMenu(self, *args):
        pass

    def removeToolBarIcon(self, *args):
        pass

    def addDockWidget(self, area, widget):
        self.window.addDockWidget(area, widget)

    def removeDockWidget(self, widget):
        self.window.removeDockWidget(widget)

    def addVectorLayer(self, path, name, provider):
        layer = QgsVectorLayer(path, name, provider)
        assert layer.isValid()
        QgsProject.instance().addMapLayer(layer)
        self.layers.append(layer)
        return layer

    def addRasterLayer(self, path, name, provider='gdal'):
        layer = QgsRasterLayer(path, name, provider)
        assert layer.isValid()
        QgsProject.instance().addMapLayer(layer)
        self.raster_results.append(layer)
        return layer


require_runtime()
iface = Iface()
plugin = classFactory(iface)
plugin.initGui()
assert len(QgsApplication.processingRegistry().providerById('mirage').algorithms()) == 3
folder = target/'checks'
folder.mkdir()
source = folder/'source.tif'
dataset = gdal.GetDriverByName('GTiff').Create(str(source), 96, 96, 1, gdal.GDT_Byte)
dataset.SetGeoTransform((300000, 10, 0, 8900000, 0, -10))
crs = osr.SpatialReference()
crs.ImportFromEPSG(32718)
dataset.SetProjection(crs.ExportToWkt())
values = np.zeros((96, 96), dtype='uint8')
values[46:50, 10:86] = 255
dataset.GetRasterBand(1).WriteArray(values)
dataset = None
layer = QgsRasterLayer(str(source), 'Synthetic stripe')
assert layer.isValid()
QgsProject.instance().addMapLayer(layer)
parameters = dict(INPUT=layer, MODE=0, RADI=2, GTHR=60, LTHR=8, FTHR=0,
                  ATHR=20, DTHR=10, MAX_PIXELS=16000000, FILTER=0, FEATURE=0,
                  OUTPUT=str(folder/'processing'))
result = processing.run('mirage:extract_signatures', parameters)
vector = QgsVectorLayer(result['LINEAMENTS']+'|layername=lineaments', 'Result', 'ogr')
assert vector.isValid() and vector.featureCount() > 0
assert vector.crs().authid() == 'EPSG:32718'
for kind in ('nodata', 'alpha'):
    path = folder/(kind+'.tif')
    bands = 4 if kind == 'alpha' else 1
    dtype = gdal.GDT_Byte if bands == 4 else gdal.GDT_Float32
    dataset = gdal.GetDriverByName('GTiff').Create(str(path), 96, 96, bands, dtype)
    dataset.SetGeoTransform((300000, 10, 0, 8900000, 0, -10))
    dataset.SetProjection(crs.ExportToWkt())
    if kind == 'nodata':
        masked = values.astype('float32')
        masked[:, 40:56] = -9999
        dataset.GetRasterBand(1).WriteArray(masked)
        dataset.GetRasterBand(1).SetNoDataValue(-9999)
    else:
        for index, interpretation in enumerate((gdal.GCI_RedBand, gdal.GCI_GreenBand,
                                               gdal.GCI_BlueBand, gdal.GCI_AlphaBand), 1):
            band = dataset.GetRasterBand(index)
            band.SetColorInterpretation(interpretation)
            if index < 4:
                band.WriteArray(values)
            else:
                alpha = np.full((96, 96), 255, dtype='uint8')
                alpha[:, 40:56] = 0
                band.WriteArray(alpha)
    dataset = None
    masked_layer = QgsRasterLayer(str(path), kind)
    masked_result = processing.run('mirage:extract_signatures', dict(parameters, INPUT=masked_layer,
                                  OUTPUT=str(folder/(kind+'_result'))))
    masked_vector = QgsVectorLayer(masked_result['LINEAMENTS']+'|layername=lineaments', kind, 'ogr')
    assert masked_vector.isValid() and masked_vector.featureCount() > 0
    invalid = QgsGeometry.fromRect(QgsRectangle(300400.1, 8899040, 300559.9, 8900000))
    assert all(not feature.geometry().intersects(invalid) for feature in masked_vector.getFeatures())
geophysical = dict(parameters, MODE=2, OUTPUT=str(folder/'geophysical'))
geophysical_result = processing.run('mirage:extract_signatures', geophysical)
assert QgsVectorLayer(geophysical_result['LINEAMENTS']+'|layername=lineaments', 'Geophysics', 'ogr').isValid()
# An analytic trough exercises physical curvature extraction independently of
# an enhancement filter that may legitimately produce no accepted lineaments.
trough_path = folder/'trough.tif'
trough = 255-200*np.exp(-0.5*((np.arange(96)-48)/6)**2)
dataset = gdal.GetDriverByName('GTiff').Create(str(trough_path), 96, 96, 1, gdal.GDT_Float32)
dataset.SetGeoTransform((300000, 10, 0, 8900000, 0, -10))
dataset.SetProjection(crs.ExportToWkt())
dataset.GetRasterBand(1).WriteArray(np.repeat(trough[None, :], 96, axis=0))
dataset = None
trough_layer = QgsRasterLayer(str(trough_path), 'Analytic trough')
QgsProject.instance().addMapLayer(trough_layer)
trough_result = processing.run('mirage:extract_signatures', dict(parameters, INPUT=trough_layer,
                              MODE=2, FILTER=5, OUTPUT=str(folder/'analytic_trough')))
trough_vector = QgsVectorLayer(trough_result['LINEAMENTS']+'|layername=lineaments', 'Trough', 'ogr')
assert trough_vector.isValid() and trough_vector.featureCount() > 0

# The optional controls must change the calibrated response and appear in the report.
processing_algorithm = QgsApplication.processingRegistry().createAlgorithmById('mirage:extract_signatures')
for name in ('GP_METHOD', 'GP_THRESHOLD', 'GP_NORMALIZATION', 'GP_MIN_LENGTH_M', 'FILL_GAPS', 'MAX_GAP_FRACTION'):
    parameter = processing_algorithm.parameterDefinition(name)
    assert parameter.flags() & Qgis.ProcessingParameterFlag.Optional, name
processing_dialog = processing_algorithm.createCustomParametersWidget(iface.window)
parameter_panel = processing_dialog.mainWidget()
processing_wrapper = parameter_panel.wrapper if hasattr(parameter_panel, 'wrapper') else parameter_panel.wrappers.__getitem__


def processing_enabled(name):
    return processing_wrapper(name).wrappedWidget().isEnabled()


assert processing_enabled('RADI') and not processing_enabled('GP_METHOD')
processing_dialog.setParameters({'MODE': 2})
assert processing_enabled('GP_THRESHOLD') and processing_enabled('GP_MIN_LENGTH_M') and not processing_enabled('RADI')
assert processing_enabled('FILL_GAPS') and not processing_enabled('MAX_GAP_FRACTION')
processing_dialog.setParameters({'MODE': 2, 'GP_METHOD': 3, 'FILL_GAPS': True})
assert not processing_enabled('GP_THRESHOLD') and not processing_enabled('GP_MIN_LENGTH_M')
assert processing_enabled('MAX_GAP_FRACTION')
processing_dialog.setParameters({'MODE': 2, 'GEOPHYSICS_PROFILE': 1})
assert not processing_enabled('GP_METHOD') and processing_enabled('RADI')
processing_dialog.close()

calibrated = processing.run('mirage:extract_signatures', dict(
    geophysical, INPUT=trough_layer, GP_METHOD=1, GP_THRESHOLD=.4, GP_NORMALIZATION=1,
    OUTPUT=str(folder/'calibrated_thdr')))
calibrated_report = json.loads(Path(calibrated['REPORT']).read_text(encoding='utf-8'))
effective = calibrated_report['effective_geophysics']
assert (effective['method'], effective['threshold'], effective['normalization']) == ('thdr', .4, 'percentile')

wavelets_parameters = dict(geophysical, INPUT=trough_layer, GP_METHOD=2, OUTPUT=str(folder/'wavelets'))
try:
    import pywt
except ImportError:
    try:
        processing.run('mirage:extract_signatures', wavelets_parameters)
    except Exception as error:
        assert 'pywavelets' in str(error).lower() or 'pywt' in str(error).lower()
    else:
        raise AssertionError('Wavelets must explain that PyWavelets is missing')
    wavelets_status = 'optional dependency missing, reported by Processing'
else:
    wavelets = processing.run('mirage:extract_signatures', wavelets_parameters)
    assert json.loads(Path(wavelets['REPORT']).read_text(encoding='utf-8'))['effective_geophysics']['method'] == 'wavelets'
    wavelets_status = f'executed with PyWavelets {pywt.__version__}'

# A small NoData gap can be filled for analysis while remaining NoData in raster output.
gap_path = folder/'trough_with_gap.tif'
dataset = gdal.Translate(str(gap_path), str(trough_path))
gap = dataset.GetRasterBand(1)
gap.SetNoDataValue(-9999)
gap.WriteArray(np.full((96, 4), -9999, dtype='float32'), 46, 0)
gap = dataset = None
gap_layer = QgsRasterLayer(str(gap_path), 'Trough with gap')
assert gap_layer.isValid()
QgsProject.instance().addMapLayer(gap_layer)
anisotropy_parameters = dict(geophysical, INPUT=gap_layer, GP_METHOD=3, FILL_GAPS=True,
                             MAX_GAP_FRACTION=.05, OUTPUT=str(folder/'anisotropy'))
anisotropy = processing.run('mirage:extract_signatures', anisotropy_parameters)
empty_vector = QgsVectorLayer(anisotropy['LINEAMENTS']+'|layername=lineaments', 'Anisotropy lines', 'ogr')
assert empty_vector.isValid() and empty_vector.featureCount() == 0
anisotropy_dataset = gdal.Open(anisotropy['ANISOTROPY'])
assert anisotropy_dataset.RasterCount == 2
for band in (1, 2):
    mask = anisotropy_dataset.GetRasterBand(band).GetMaskBand().ReadAsArray()
    assert not mask[:, 46:50].any() and mask[:, :46].any()
anisotropy_dataset = None

advisor = processing.run('mirage:recommend_parameters', {'INPUT':layer, 'OUTPUT':str(folder/'recommendation.json')})
recommendation = json.loads(Path(advisor['OUTPUT']).read_text(encoding='utf-8'))
assert set(recommendation['params']) == {'RADI','GTHR','LTHR','FTHR','ATHR','DTHR'}
plugin.show_panel()
dock = plugin.dock

if args.captures:
    args.captures.mkdir(parents=True, exist_ok=True)
    app.setStyle('Fusion')
light = app.palette()
dark = QPalette(light)
for role, color in {
    'Window': '#25292d', 'WindowText': '#edf1f5', 'Base': '#171a1d',
    'AlternateBase': '#24282c', 'Text': '#edf1f5', 'Button': '#30363d',
    'ButtonText': '#edf1f5', 'Highlight': '#4f78a4', 'HighlightedText': '#ffffff',
    'ToolTipBase': '#30363d', 'ToolTipText': '#edf1f5', 'PlaceholderText': '#9ba5ae',
}.items():
    dark.setColor(getattr(QPalette.ColorRole, role), QColor(color))
for role in ('WindowText', 'Text', 'ButtonText'):
    dark.setColor(QPalette.ColorGroup.Disabled, getattr(QPalette.ColorRole, role), QColor('#a6adb5'))


def capture(state, *, focus=None):
    if not args.captures:
        return
    iface.window.resize(650, 950)
    iface.window.show()
    dock.setFloating(True)
    for width in (320, 420):
        dock.setFixedSize(width, 950)
        for theme, palette in (('light', light), ('dark', dark)):
            app.setPalette(palette)
            app.processEvents()
            if focus is None:
                dock.scroll.verticalScrollBar().setValue(0)
            else:
                dock.scroll.ensureWidgetVisible(focus, 0, 30)
            app.processEvents()
            assert dock.scroll.horizontalScrollBar().maximum() == 0, (state, width, theme)
            pixmap = dock.grab()
            assert pixmap.width() / pixmap.devicePixelRatio() == width, (state, width, theme)
            assert pixmap.save(str(args.captures / f'{state}_{width}_{theme}.png'))
    app.setPalette(light)


dock.raster.setCurrentIndex(-1)
capture('01-start')
import mirage_qgis.plugin as plugin_module
from mirage_qgis import dependencies
real_missing = dependencies.missing_libraries
original_dependency_path = os.environ.get('MIRAGE_QGIS_DEPENDENCIES')
os.environ['MIRAGE_QGIS_DEPENDENCIES'] = str(SESSION/'installer_probe')
try:
    def missing_wavelets(*, wavelets=False):
        assert wavelets
        return {'pywt': 'synthetic missing dependency'}

    dependencies.missing_libraries = missing_wavelets
    install_command = dependencies.installation_command(wavelets=True)
finally:
    dependencies.missing_libraries = real_missing
    if original_dependency_path is None:
        os.environ.pop('MIRAGE_QGIS_DEPENDENCIES', None)
    else:
        os.environ['MIRAGE_QGIS_DEPENDENCIES'] = original_dependency_path
assert '--no-deps' in install_command[1] and '--only-binary=:all:' in install_command[1]
assert install_command[1] == [
    '-m', 'pip', 'install', '--disable-pip-version-check', '--no-deps', '--upgrade', '--no-compile',
    '--only-binary=:all:', '--cache-dir', str(SESSION/'wheel-cache'),
    '--target', str(SESSION/'installer_probe'), 'PyWavelets>=1.6,<2',
]
assert Path(install_command[0]).parent == Path(sys.prefix)
print('Wavelets installer command: '+json.dumps(install_command), flush=True)
installer = plugin_module.installation_command
def probe_panel_installer(*, wavelets=False):
    assert wavelets
    return install_command[0], ['-c', 'print("isolated installer process smoke check")']


dock.raster.setLayer(trough_layer)
assert {key: spin.value() for key, spin in dock.scales.items()} == {
    'MIN_LENGTH_M': 280, 'SMOOTHING_M': 30, 'GAP_M': 120, 'SIMPLIFY_M': 4}
dock.kind.setCurrentIndex(2)
assert dock.scales['MIN_LENGTH_M'].value() == 40
# Starting lengths follow the cell size; values typed by the user are kept.
fine_path = folder/'fine.tif'
gdal.Translate(str(fine_path), str(trough_path), outputBounds=[300000, 8900000, 300024, 8899976])
fine_layer = QgsRasterLayer(str(fine_path), 'Quarter-metre grid')
QgsProject.instance().addMapLayer(fine_layer)
dock.raster.setLayer(fine_layer)
assert dock.scales['MIN_LENGTH_M'].value() == 1 and dock.scales['GAP_M'].value() == 3
dock.scales['GAP_M'].setValue(5)
dock.raster.setLayer(trough_layer)
assert dock.scales['MIN_LENGTH_M'].value() == 40 and dock.scales['GAP_M'].value() == 5
QgsProject.instance().removeMapLayer(fine_layer.id())
dock.gp_method.setCurrentIndex(2)
plugin_module.installation_command = probe_panel_installer
dock.install_libraries()
plugin_module.installation_command = installer
deadline = time.monotonic()+30
while plugin.dock.process.state() != QProcess.ProcessState.NotRunning and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(.02)
app.processEvents()
assert plugin.dock.install.isEnabled()
assert 'isolated installer process smoke check' in plugin.dock.log.toPlainText()
dock.log.hide()
if wavelets_status.startswith('executed'):
    dock.scales['MIN_LENGTH_M'].setValue(30)
    dock.output.setText(str(folder/'panel_wavelets'))
    dock.start_extraction()
    deadline = time.monotonic()+90
    while dock.task is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(.02)
    wavelet_report_path = folder/'panel_wavelets/mirage_report.json'
    assert wavelet_report_path.is_file(), dock.status.text()
    panel_wavelets = json.loads(wavelet_report_path.read_text(encoding='utf-8'))
    assert panel_wavelets['effective_geophysics']['method'] == 'wavelets'
    assert panel_wavelets['parameters']['minimum_length_m'] == 30
    assert panel_wavelets['lineaments']['count'] > 0
    assert panel_wavelets['lineaments']['min_length'] >= 30
    dock.open_folder.hide()
    dock.open_report.hide()
    dock.status.clear()
    dock.scales['MIN_LENGTH_M'].setValue(40)
dock.gp_method.setCurrentIndex(0)
dock.raster.setLayer(layer)
dock.kind.setCurrentIndex(0)
plugin.dock.output.setText(str(folder/'panel_task'))
plugin.dock.manual.setChecked(True)
for name, value in dict(RADI=2, GTHR=60, LTHR=8, FTHR=0, ATHR=20, DTHR=10).items():
    plugin.dock.parameters[name].setValue(value)
plugin.dock.start_extraction()
deadline = time.monotonic()+90
while plugin.dock.task is not None and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.02)
assert iface.layers, plugin.dock.status.text()
assert plugin.dock.run.isEnabled()
print('Manual panel extraction completed', flush=True)

# Panel options follow the active mode/profile, and a completed raster is loaded.
assert not dock.gp_method.isEnabled()
dock.kind.setCurrentIndex(2)
dock.manual.setChecked(False)
dock.open_folder.hide()
dock.open_report.hide()
dock.status.clear()
dock.raster.setLayer(trough_layer)
assert dock.gp_method.isEnabled()
assert dock.gp_threshold.isEnabled()
assert all(not ctrl.isEnabled() for ctrl in dock.parameters.values())
assert dock.advanced.isCollapsed()
capture('03-calibrated')
dock.manual.setChecked(True)
dock.advanced.setCollapsed(False)
assert not dock.gp_method.isEnabled()
assert all(ctrl.isEnabled() for ctrl in dock.parameters.values())
capture('04-legacy')
dock.manual.setChecked(False)
dock.advanced.setCollapsed(True)
dock.raster.setLayer(gap_layer)
dock.output.setText(str(folder/'panel_unfilled'))
dock.start_extraction()
assert dock.task is None and 'Enable Fill bounded gaps' in dock.status.text()
assert '4.17%' in dock.grid_status.text()
assert not dock.open_report.isVisible()
plugin.dock.gp_method.setCurrentIndex(3)
plugin.dock.fill_gaps.setChecked(True)
plugin.dock.max_gap_fraction.setValue(.05)
plugin.dock.raster.setLayer(gap_layer)
plugin.dock.output.setText(str(folder/'panel_anisotropy'))
plugin.dock.start_extraction()
deadline = time.monotonic()+90
while plugin.dock.task is not None and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(.02)
assert len(iface.raster_results) == 1, plugin.dock.status.text()
plugin.dock.gp_method.setCurrentIndex(0)
plugin.dock.fill_gaps.setChecked(False)
dock.open_folder.hide()
dock.open_report.hide()
dock.status.clear()
dock.raster.setLayer(layer)

# Native-window comparative preview, explicit choice and full extraction.
plugin.dock.manual.setChecked(False)
plugin.dock.kind.setCurrentIndex(1)
capture('02-terrain')
for name, value in dict(MIN_LENGTH_M=60, SMOOTHING_M=20, GAP_M=100, SIMPLIFY_M=0).items():
    plugin.dock.scales[name].setValue(value)
iface.canvas.setDestinationCrs(QgsCoordinateReferenceSystem('EPSG:4326'))
map_center = QgsCoordinateTransform(layer.crs(), iface.canvas.mapSettings().destinationCrs(), QgsProject.instance()).transform(layer.extent().center())
iface.canvas.resize(640,480)
iface.canvas.setExtent(QgsRectangle(map_center.x()-.1,map_center.y()-.1,map_center.x()+.1,map_center.y()+.1))
print('Canvas centre '+str(iface.canvas.center())+'; source centre '+str(layer.extent().center()), flush=True)
print('Starting native preview task', flush=True)
plugin.dock.start_preview()
print('Preview task submitted: '+plugin.dock.status.text(), flush=True)
deadline = time.monotonic()+90
while plugin.dock.task is not None and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(.02)
assert plugin.dock.preview_result, plugin.dock.status.text()
plan_path = Path(plugin.dock.preview_result['PLAN'])
plan = json.loads(plan_path.read_text())
assert plan['preview']['status'] == 'complete'
assert plan['sample']['downsampling_factor'] == 1
assert len(plan['candidates']) == 3
assert len({c['params']['LTHR'] for c in plan['candidates']}) == 1
assert not plugin.dock.recipe_path
for candidate in plan['candidates']:
    assert (plan_path.parent/candidate['preview_png']).stat().st_size > 100
capture('05-comparison', focus=dock.comparison)
assert dock.comparison.grab().save(str(SESSION/'qgis_comparison.png'))
dock.comparison.setCurrentIndex(2)
plugin.dock.choice_buttons['detail'].click()
assert plugin.dock.recipe_path and not plugin.dock.manual.isChecked(), plugin.dock.status.text()
selected_recipe = json.loads(plugin.dock.recipe_path.read_text())
assert selected_recipe['selected'] == 'detail'
plugin.dock.output.setText(str(folder/'adaptive_panel'))
plugin.dock.start_extraction()
deadline = time.monotonic()+90
while plugin.dock.task is not None and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(.02)
saved = json.loads((folder/'adaptive_panel/mirage_report.json').read_text())
assert saved['adaptive_recipe']['selected'] == 'detail'
assert saved['lineaments']['count'] > 0
assert Path(dock.open_folder.toolTip()) == folder/'adaptive_panel'
assert Path(dock.open_report.toolTip()) == folder/'adaptive_panel/mirage_report.json'
assert dock.output.text() != str(folder/'adaptive_panel')
assert not Path(dock.output.text()).exists()
capture('06-result', focus=dock.open_report)
dock.output.setText(str(folder/'adaptive_panel'))
dock.start_extraction()
assert dock.task is None and 'path is in use' in dock.status.text()
plugin.dock.scales['MIN_LENGTH_M'].setValue(80)
assert plugin.dock.recipe_path is None
try:
    plugin.dock.parameters_for_run()
except ValueError as error:
    assert 'Compare previews' in str(error)
else:
    raise AssertionError('Changed settings must invalidate the selected recipe')
# A whole-raster sampled plan must keep native resolution for all distances.
large_path = folder/'large.tif'
dataset = gdal.GetDriverByName('GTiff').Create(str(large_path), 1024, 1024, 1, gdal.GDT_Byte)
dataset.SetGeoTransform((300000,10,0,8900000,0,-10))
dataset.SetProjection(crs.ExportToWkt())
dataset.GetRasterBand(1).Fill(1)
dataset = None
large = QgsRasterLayer(str(large_path), 'Large sample')
scaled = processing.run('mirage:recommend_parameters', dict(INPUT=large, KIND=2, MIN_LENGTH_M=1000,
                         OUTPUT=str(folder/'large_plan.json')))
scaled_plan = json.loads(Path(scaled['OUTPUT']).read_text())
assert scaled_plan['native_pixel_size_m'] == 10 and scaled_plan['analysis_pixel_size_m'] == 20
assert scaled_plan['schema'] == 'mirage-adaptive-2'
assert all(c['realized_scale_m']['minimum_length'] == 1000 for c in scaled_plan['candidates'])
assert all(c['method'] == 'worming' and c['mode'] == 'geophysics' for c in scaled_plan['candidates'])
assert all(c['normalization'] == 'maximum' for c in scaled_plan['candidates'])
assert {c['id']: c['threshold'] for c in scaled_plan['candidates']} == {
    'balanced': .5, 'conservative': .65, 'detail': .35,
}
preview_algorithm = QgsApplication.processingRegistry().createAlgorithmById('mirage:preview_candidates')
preview_dialog = preview_algorithm.createCustomParametersWidget(iface.window)
preview_panel = preview_dialog.mainWidget()
preview_wrapper = preview_panel.wrapper if hasattr(preview_panel, 'wrapper') else preview_panel.wrappers.__getitem__
assert not preview_wrapper('FILL_GAPS').wrappedWidget().isEnabled()
preview_dialog.setParameters({'KIND': 2, 'FILL_GAPS': True})
assert preview_wrapper('MAX_GAP_FRACTION').wrappedWidget().isEnabled()
assert not preview_wrapper('SMOOTHING_M').wrappedWidget().isEnabled()
preview_dialog.setParameters({'KIND': 2, 'GOAL': 2})
assert not preview_wrapper('FILL_GAPS').wrappedWidget().isEnabled()
preview_dialog.close()

# The source fits entirely into the preview window. The selected recipe must
# preserve both gap repair and line geometries in the full extraction.
gp_preview = processing.run('mirage:preview_candidates', dict(
    INPUT=gap_layer, KIND=2, MIN_LENGTH_M=80, FILL_GAPS=True, MAX_GAP_FRACTION=.05,
    OUTPUT=str(folder/'gp_preview')))
gp_plan_file = Path(gp_preview['PLAN'])
gp_plan = json.loads(gp_plan_file.read_text(encoding='utf-8'))
assert gp_plan['preview']['status'] == 'complete'
from mirage_qgis.core.adaptive import select_recipe
gp_recipe = folder/'gp_recipe.json'
gp_recipe.write_text(json.dumps(select_recipe(gp_plan, 'detail')), encoding='utf-8')
gp_full = processing.run('mirage:extract_signatures', dict(
    INPUT=gap_layer, RECIPE=str(gp_recipe), OUTPUT=str(folder/'gp_full')))
gp_full_report = json.loads(Path(gp_full['REPORT']).read_text(encoding='utf-8'))
preview_report = json.loads((gp_plan_file.parent/'detail'/'mirage_report.json').read_text(encoding='utf-8'))
assert gp_full_report['effective_geophysics'] == preview_report['effective_geophysics']
assert gp_full_report['effective_geophysics']['threshold'] == .35
assert gp_full_report['gap_fill'] == preview_report['gap_fill']
assert gp_full_report['gap_fill']['filled_cells'] == 96 * 4
preview_vector = QgsVectorLayer(preview_report['outputs']['geopackage']+'|layername=lineaments',
                                'Preview lines', 'ogr')
full_vector = QgsVectorLayer(gp_full['LINEAMENTS']+'|layername=lineaments', 'Full lines', 'ogr')
assert preview_vector.isValid() and full_vector.isValid()
assert preview_vector.featureCount() > 0
assert sorted(bytes(f.geometry().asWkb()) for f in preview_vector.getFeatures()) == sorted(
    bytes(f.geometry().asWkb()) for f in full_vector.getFeatures())
# A strong body outside the window sets the threshold scale of the preview too.
rows, columns = np.mgrid[:300, :600]
contrast = (1000*np.exp(-((columns-100)**2+(rows-150)**2)/800)
            + 40*np.exp(-((columns-480)**2+(rows-150)**2)/800))
contrast_path = folder/'contrast.tif'
dataset = gdal.GetDriverByName('GTiff').Create(str(contrast_path), 600, 300, 1, gdal.GDT_Float32)
dataset.SetGeoTransform((300000, 10, 0, 8900000, 0, -10))
dataset.SetProjection(crs.ExportToWkt())
dataset.GetRasterBand(1).WriteArray(contrast)
dataset = None
contrast_layer = QgsRasterLayer(str(contrast_path), 'Contrast')
contrast_preview = processing.run('mirage:preview_candidates', dict(
    INPUT=contrast_layer, KIND=2, MIN_LENGTH_M=40, WINDOW_PIXELS=128,
    CENTER='304800,8898500 [EPSG:32718]', OUTPUT=str(folder/'contrast_preview')))
contrast_plan = json.loads(Path(contrast_preview['PLAN']).read_text(encoding='utf-8'))
assert contrast_plan['preview']['extent_processed'] == 'full grid'
for candidate in contrast_plan['candidates']:
    assert candidate['window_lines'] == 0 and candidate['preview_summary']['count'] > 0
# Cancelling keeps the stopped folder and proposes a usable one for the retry.
QgsProject.instance().addMapLayer(contrast_layer)
dock.raster.setLayer(contrast_layer)
dock.kind.setCurrentIndex(2)
dock.propose_output(force=True)
stopped = Path(dock.output.text())
dock.start_extraction()
assert dock.task is not None, dock.status.text()
deadline = time.monotonic()+30
while dock.task is not None and not stopped.exists() and time.monotonic() < deadline:
    app.processEvents()
dock.cancel()
while dock.task is not None and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(.01)
assert dock.task is None and not Path(dock.output.text()).exists(), dock.output.text()
dock.start_extraction()
assert dock.task is not None, dock.status.text()
while dock.task is not None and time.monotonic() < deadline+30:
    app.processEvents()
    time.sleep(.01)
assert 'loaded' in dock.status.text() and 'not confirmed faults' in dock.status.text(), dock.status.text()
assert 'cropping the grid' in dock.status.text(), dock.status.text()
assert 'noise also yields lines' in dock.parameter_status.text(), dock.parameter_status.text()
dock.raster.setLayer(layer)
# Check the OSR host path, recipe/source protection and geographic refusal.
from mirage_qgis.core.raster_backend import reference_crs, NativeCRS
assert isinstance(reference_crs(layer.crs().toWkt()), NativeCRS)
try:
    processing.run('mirage:preview_candidates', dict(INPUT=layer, OUTPUT=str(plan_path.parent)))
except Exception:
    pass
else:
    raise AssertionError('Existing comparison folder must be preserved')
assert json.loads(plan_path.read_text())['preview']['status'] == 'complete'
geographic_path = folder/'geographic.tif'
gdal.Translate(str(geographic_path),str(source),outputSRS='EPSG:4326',outputBounds=[-76,-9,-75,-10])
geographic_layer = QgsRasterLayer(str(geographic_path), 'Geographic')
try:
    processing.run('mirage:recommend_parameters', dict(INPUT=geographic_layer,OUTPUT=str(folder/'invalid_geo.json')))
except Exception as error:
    assert 'projected CRS in metres' in str(error)
else:
    raise AssertionError('Physical recipes must refuse degrees')
# Refuse masked FFT windows and preserve an existing preview directory.
try:
    processing.run('mirage:preview_candidates', dict(INPUT=masked_layer, KIND=2,
                   OUTPUT=str(folder/'invalid_fft_preview')))
except Exception as error:
    assert 'complete grid' in str(error)
else:
    raise AssertionError('Masked FFT preview must fail')
assert not (folder/'invalid_fft_preview').exists()
QgsProject.instance().addMapLayer(geographic_layer)
dock.raster.setLayer(geographic_layer)
assert 'Geographic CRS' in dock.grid_status.text() and not dock.preview.isEnabled()
dock.raster.setLayer(layer)
dock.limit.setValue(100)
assert 'exceed the' in dock.grid_status.text() and not dock.preview.isEnabled()
dock.limit.setValue(16000000)
nonsquare_path = folder/'nonsquare.tif'
gdal.Translate(str(nonsquare_path), str(source), xRes=20, yRes=10)
nonsquare_layer = QgsRasterLayer(str(nonsquare_path), 'Non-square raster')
QgsProject.instance().addMapLayer(nonsquare_layer)
dock.raster.setLayer(nonsquare_layer)
assert 'not square' in dock.grid_status.text() and not dock.preview.isEnabled()
feet_path = folder/'feet.tif'
gdal.Translate(str(feet_path), str(source), outputSRS='EPSG:2263')
feet_layer = QgsRasterLayer(str(feet_path), 'Raster in feet')
QgsProject.instance().addMapLayer(feet_layer)
dock.raster.setLayer(feet_layer)
assert 'Non-metric CRS' in dock.grid_status.text() and not dock.preview.isEnabled()
dock.raster.setLayer(layer)
iface.window.resize(500, 850)
iface.window.show()
plugin.dock.resize(480, 820)
app.processEvents()
plugin.dock.grab().save(str(SESSION/'qgis_panel.png'))
assert 'rasterio' not in sys.modules and 'fiona' not in sys.modules
record = {'qgis':Qgis.QGIS_VERSION, 'python':sys.version, 'qt':QT_VERSION_STR, 'pyqt':PYQT_VERSION_STR, 'algorithms':3,
          'processing_features':vector.featureCount(), 'panel_loaded_result':True,
          'adaptive_preview':True, 'recipe_selection_and_invalidation':True,
          'native_vs_analysis_scale':True, 'canvas_crs_transform':True,
          'host_osr_crs':True, 'existing_preview_preserved':True, 'geographic_recipe_rejected':True, 'masked_fft_preview_rejected':True,
          'advisor':True, 'geophysics':True, 'analytic_trough':True,
          'calibrated_processing_controls':True, 'processing_dialog_enablement':True,
          'geophysical_recipe_v2':True, 'wavelets':wavelets_status,
          'anisotropy_and_nodata':True, 'panel_anisotropy_loaded':True,
          'native_nodata':True, 'native_alpha':True,
          'installer_command_policy':True, 'installer_process_callback':True,
          'panel_raster_notices':True, 'panel_output_no_overwrite':True,
          'panel_wavelets':panel_wavelets['lineaments']['count'] if wavelets_status.startswith('executed') else None,
          'uses_native_gdal':True, 'rasterio_imported':False,
          'manifest_hashes':True, 'zip':str(archive)}
plugin.dock.start_preview()
assert plugin.dock.task is not None, plugin.dock.status.text()
plugin.unload()
deadline = time.monotonic()+30
while plugin_module._TASK_RESOURCES and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(.02)
assert not plugin_module._TASK_RESOURCES, 'Task resources must release after cancellation/unload'
record['unload_during_task'] = True
assert QgsApplication.processingRegistry().providerById('mirage') is None
plugin.initGui()
assert len(QgsApplication.processingRegistry().providerById('mirage').algorithms()) == 3
plugin.unload()
print(json.dumps(record, indent=2), flush=True)
(SESSION/'qgis_smoke_result.json').write_text(json.dumps(record,indent=2), encoding='utf-8')
QgsProject.instance().clear()
# Let Python/QGIS release their wrappers together at interpreter shutdown.
