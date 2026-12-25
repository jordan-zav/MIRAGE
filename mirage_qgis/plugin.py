"""Native QGIS dock, processing tasks and result handling."""

import json
from pathlib import Path
import uuid

from qgis.PyQt.QtCore import QEvent, QObject, QProcess, QProcessEnvironment, QUrl, Qt
from qgis.PyQt.QtGui import QDesktopServices, QIcon
from qgis.PyQt.QtWidgets import (
    QAction, QApplication, QDockWidget, QDoubleSpinBox, QFileDialog, QScrollArea, QSpinBox,
)
from qgis.core import (
    QgsApplication, QgsCoordinateTransform, QgsLineSymbol, QgsProcessingAlgRunnerTask,
    QgsProcessingContext, QgsProcessingFeedback, QgsProject, QgsReferencedPointXY,
    QgsSingleSymbolRenderer,
)

from .dependencies import installation_command, missing_libraries, temporary_root
from .panel_raster import check_output, default_scales, gap_fraction, grid_notices, suggest_output
from .panel_widgets import PanelWidgets
from .processing_provider import MirageProvider


# QGIS tasks borrow their processing context. Keep it alive through C++ task
# destruction, including when the dock/plugin is closed during processing.
_TASK_RESOURCES = {}


MAXIMUM_NOTE = ('Maximum follows the strongest anomaly: cropping the grid can change the lines. '
                'Percentile keeps weaker contacts and adds more false lines.')
PERCENTILE_NOTE = 'Percentile keeps weaker contacts and adds more false lines. Check each line against the grid.'


class _ScrollSafeFilter(QObject):
    """Forward wheel events to the enclosing QScrollArea unless a spinbox is focused."""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Wheel:
            if isinstance(obj, (QDoubleSpinBox, QSpinBox)) and obj.hasFocus():
                return False
            parent = obj.parentWidget()
            while parent is not None:
                if isinstance(parent, QScrollArea):
                    QApplication.sendEvent(parent.viewport(), event)
                    return True
                parent = parent.parentWidget()
        return super().eventFilter(obj, event)


class MirageFeedback(QgsProcessingFeedback):
    def __init__(self):
        super().__init__()
        self.errors = []

    def reportError(self, error, fatalError=False):
        self.errors.append(str(error))
        super().reportError(error, fatalError)


class MiragePlugin:
    def __init__(self, iface):
        self.iface = iface
        self.provider = None
        self.dock = None

    def initGui(self):
        self.provider = MirageProvider()
        QgsApplication.processingRegistry().addProvider(self.provider)
        self.action = QAction(QIcon(str(Path(__file__).with_name('icon.png'))), 'MIRAGE', self.iface.mainWindow())
        self.action.triggered.connect(self.show_panel)
        self.iface.addPluginToRasterMenu('MIRAGE', self.action)
        self.iface.addToolBarIcon(self.action)

    def unload(self):
        if self.dock:
            self.dock.closing = True
            self.dock.cancel()
            self.iface.removeDockWidget(self.dock)
            self.dock.deleteLater()
            self.dock = None
        self.iface.removePluginRasterMenu('MIRAGE', self.action)
        self.iface.removeToolBarIcon(self.action)
        if self.provider:
            QgsApplication.processingRegistry().removeProvider(self.provider)

    def show_panel(self):
        if self.dock is None:
            self.dock = MirageDock(self.iface)
            self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
        self.dock.show()
        self.dock.raise_()


class MirageDock(QDockWidget, PanelWidgets):
    def __init__(self, iface):
        super().__init__('MIRAGE', iface.mainWindow())
        self.iface = iface
        self.setObjectName('MirageDock')
        self.task = None
        self.process = None
        self.closing = False
        self.feedback = None
        self.recipe_path = None
        self.applying_recipe = False
        self.preview_result = None
        self.comparison = None
        self.preview_snapshot = None
        self.suggested_output = ''
        self.result_paths = {}
        self.gap_notice = ''
        self.edited_scales = set()
        self.build_panel()

        self._scroll_filter = _ScrollSafeFilter(self)
        for control in self.field_labels:
            control.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            control.installEventFilter(self._scroll_filter)
        self.raster.layerChanged.connect(self.update_raster)
        self.kind.currentIndexChanged.connect(self.update_goal)
        self.scale_goal.currentIndexChanged.connect(self.update_goal)
        self.manual.toggled.connect(self.invalidate_recipe)
        self.limit.valueChanged.connect(self.invalidate_recipe)
        self.gp_method.currentIndexChanged.connect(self.update_method)
        self.gp_normalization.currentIndexChanged.connect(self.invalidate_recipe)
        self.gp_threshold.valueChanged.connect(self.invalidate_recipe)
        self.fill_gaps.toggled.connect(self.invalidate_recipe)
        self.max_gap_fraction.valueChanged.connect(self.invalidate_recipe)
        for key, spin in self.scales.items():
            spin.valueChanged.connect(lambda _value, name=key: self.edit_scale(name))
        self.profile.activated.connect(self.apply_profile)
        self.install.clicked.connect(self.install_libraries)
        self.preview.clicked.connect(self.start_preview)
        self.run.clicked.connect(self.start_extraction)
        self.stop.clicked.connect(self.cancel)
        self.open_folder.clicked.connect(lambda: self.open_result('OUTPUT'))
        self.open_report.clicked.connect(lambda: self.open_result('REPORT'))
        self.output.textChanged.connect(self.update_output)
        self.refresh_runtime()
        self.update_raster()

    def extraction_mode(self):
        if self.scale_goal.currentIndex() == 2:
            return 1
        return 2 if self.kind.currentIndex() in (2, 3) else 0

    def calibrated(self):
        return self.extraction_mode() == 2 and not self.manual.isChecked()

    def can_compare(self):
        return not self.manual.isChecked() and (
            not self.calibrated()
            or (self.gp_method.currentText() == 'worming' and self.gp_normalization.currentText() == 'maximum'))

    def needs_choice(self):
        return not self.manual.isChecked() and not self.calibrated()

    def update_mode(self):
        layer = self.raster.currentLayer()
        manual = self.manual.isChecked()
        calibrated = self.calibrated()
        traces = calibrated and self.gp_method.currentText() != 'anisotropy'
        legacy_geophysics = manual and self.extraction_mode() == 2
        self.show_control(self.profile, manual)
        self.show_control(self.filter, legacy_geophysics)
        self.show_control(self.feature, legacy_geophysics)
        for key, spin in self.parameters.items():
            self.show_control(spin, manual and (key != 'FTHR' or layer is None or not layer.crs().isGeographic()))
        show_parameters = layer is not None and not manual
        self.gp_fields.setVisible(show_parameters and calibrated)
        self.scale_fields.setVisible(show_parameters and (not calibrated or traces))
        self.gap_fields.setVisible(show_parameters and calibrated and self.fill_gaps.isChecked())
        for key, spin in self.scales.items():
            self.show_control(spin, layer is not None and not manual and (
                not calibrated or (traces and key == 'MIN_LENGTH_M')))
        for control, visible in (
            (self.gp_method, calibrated),
            (self.gp_threshold, traces),
            (self.gp_normalization, traces),
            (self.fill_gaps, calibrated),
            (self.max_gap_fraction, calibrated and self.fill_gaps.isChecked()),
        ):
            self.show_control(control, layer is not None and visible)
        if layer is None:
            parameter_status = 'Choose a raster to set extraction parameters.'
        elif manual:
            parameter_status = 'Legacy numeric settings are active.'
        elif calibrated:
            parameter_status = 'Calibrated geophysics'
            if traces:
                parameter_status += ('\nThresholds are relative to this grid, so noise also yields lines. '
                                     + (MAXIMUM_NOTE if self.maximum_normalization() else PERCENTILE_NOTE))
            if self.fill_gaps.isChecked():
                parameter_status += '\nFilling can introduce edges next to gaps.'
        else:
            parameter_status = 'Physical scales for the three preview candidates.'
        self.parameter_status.setText(parameter_status)
        self.preview.setVisible(self.can_compare())
        if self.recipe_path is None and self.comparison is None:
            if manual:
                message = 'Legacy settings apply directly.'
            elif self.needs_choice():
                message = 'Compare the same map window and select a candidate.'
            elif self.can_compare():
                message = 'Optional. Compare three worming thresholds.'
            else:
                message = 'Threshold comparisons use worming with maximum normalization.'
            self.comparison_status.setText(message)
        self.refresh_grid()
        self.refresh_actions()

    def edit_scale(self, key):
        self.edited_scales.add(key)
        self.invalidate_recipe()

    def apply_default_scales(self):
        # Values the user typed stay; the rest follow the cell size of the raster.
        for key, value in default_scales(self.raster.currentLayer(), calibrated=self.calibrated()).items():
            if key not in self.edited_scales:
                spin = self.scales[key]
                spin.blockSignals(True)
                spin.setValue(value)
                spin.blockSignals(False)

    def update_goal(self, _index):
        self.apply_default_scales()
        if self.calibrated():
            self.gp_threshold.setValue(.35 if self.scale_goal.currentIndex() == 1 else .50)
        self.invalidate_recipe()

    def update_method(self, *_):
        self.invalidate_recipe()
        self.refresh_runtime()

    def apply_profile(self, index):
        from .core.config import PRESETS
        preset = PRESETS[self.profile.itemText(index)]
        for key, spin in self.parameters.items():
            spin.setValue(preset[key])

    def update_raster(self, *_):
        self.gap_notice = ''
        layer = self.raster.currentLayer()
        self.raster.setToolTip(f'{layer.name()}\n{layer.source()}' if layer else 'Select a local file raster.')
        self.propose_output()
        self.apply_default_scales()
        self.invalidate_recipe()

    def refresh_grid(self):
        try:
            notices, self.grid_blocked = grid_notices(
                self.raster.currentLayer(), self.limit.value(),
                geophysics=self.extraction_mode() == 2, adaptive=self.needs_choice(), calibrated=self.calibrated())
        except Exception as error:
            notices = [f'Cannot inspect the raster. Reload it or choose another file. {error}']
            self.grid_blocked = True
        self.set_grid_status(notices)

    def set_grid_status(self, notices):
        self.grid_messages = notices
        message = '\n'.join(filter(None, [*notices, self.gap_notice]))
        self.grid_status.setText(message)
        self.grid_status.setVisible(bool(message))

    def inspect_gaps(self):
        fraction = gap_fraction(self.raster.currentLayer())
        self.gap_notice = f'Raster gaps: {fraction:.2%} of cells.' if fraction else ''
        self.set_grid_status(self.grid_messages)
        if not fraction:
            return
        if fraction == 1:
            raise ValueError('Every cell is missing. Choose a raster with valid pixels.')
        if self.extraction_mode() != 2:
            return
        if not self.calibrated():
            raise ValueError('Legacy geophysics requires a complete grid. Crop to valid data or use calibrated gap filling.')
        if not self.fill_gaps.isChecked():
            raise ValueError(f'Raster gaps cover {fraction:.2%}. Enable Fill bounded gaps or crop to valid data.')
        limit = self.max_gap_fraction.value()
        if fraction > limit:
            raise ValueError(f'Raster gaps cover {fraction:.2%}, above the {limit:.2%} limit. Crop or adjust the limit.')

    def refresh_runtime(self):
        self.missing = missing_libraries(wavelets=self.calibrated() and self.gp_method.currentText() == 'wavelets')
        self.install.setVisible(bool(self.missing))
        message = ''
        if 'pywt' in self.missing:
            message = 'Wavelets requires PyWavelets. Install the missing library or select another method.'
        elif self.missing:
            message = 'Required libraries missing: ' + ', '.join(self.missing)
        self.runtime_status.setText(message)
        self.runtime_status.setVisible(bool(message))
        self.refresh_actions()

    def refresh_actions(self, *_):
        if not hasattr(self, 'grid_blocked'):
            return
        installing = self.process is not None and self.process.state() != QProcess.ProcessState.NotRunning
        idle = self.task is None and not installing
        ready = idle and self.raster.currentLayer() is not None and not self.grid_blocked
        chosen = self.recipe_path is not None or not self.needs_choice()
        self.run.setEnabled(ready and chosen and not self.missing and bool(self.output.text().strip()))
        self.preview.setEnabled(ready and not self.missing and self.can_compare())
        self.stop.setVisible(self.task is not None)
        self.install.setEnabled(idle)
        if self.comparison is not None:
            self.comparison.setEnabled(idle)

    def update_output(self, text):
        self.output.setToolTip(text or 'New or empty output folder.')
        self.refresh_actions()

    def propose_output(self, *, force=False):
        if force or self.output.text() in ('', self.suggested_output):
            self.suggested_output = suggest_output(self.raster.currentLayer())
            self.output.setText(self.suggested_output)

    def choose_output(self):
        path = QFileDialog.getExistingDirectory(self, 'Select an output folder or its parent',
                                                str(Path(self.output.text()).parent))
        if path:
            candidate = Path(path)
            if any(candidate.iterdir()):
                # A non-empty directory can still serve as a base for a new run.
                stem = Path(self.suggested_output).name or 'mirage_output'
                destination = candidate / stem
                suffix = 2
                while destination.exists() or destination.is_symlink():
                    destination = candidate / f'{stem}_{suffix}'
                    suffix += 1
                candidate = destination
            self.output.setText(str(candidate))

    def install_libraries(self):
        try:
            command = installation_command(wavelets=self.calibrated() and self.gp_method.currentText() == 'wavelets')
            if command is None:
                self.refresh_runtime()
                return
            temporary = temporary_root() / uuid.uuid4().hex
            temporary.mkdir(parents=True)
            environment = QProcessEnvironment.systemEnvironment()
            environment.insert('TEMP', str(temporary))
            environment.insert('TMP', str(temporary))
            self.process = QProcess(self)
            self.process.setProcessEnvironment(environment)
            self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
            self.process.readyReadStandardOutput.connect(self.install_output)
            self.process.finished.connect(self.install_finished)
            self.process.errorOccurred.connect(self.install_error)
            self.log.clear()
            self.log.show()
            self.runtime_status.setText('Installing missing libraries…')
            self.runtime_status.show()
            self.process.start(*command)
            self.refresh_actions()
        except Exception as error:
            self.runtime_status.setText(str(error))
            self.runtime_status.show()

    def install_output(self):
        self.log.append(bytes(self.process.readAllStandardOutput()).decode('utf-8', errors='replace'))

    def install_error(self, _):
        if not self.closing:
            self.refresh_actions()
            self.runtime_status.setText(f'Installer could not start: {self.process.errorString()}')
            self.runtime_status.show()

    def install_finished(self, code, _):
        if self.closing:
            return
        self.refresh_runtime()
        if code:
            self.runtime_status.setText('Installation failed. Check the installer log and retry.')
            self.runtime_status.show()

    def parameters_for_run(self):
        layer = self.raster.currentLayer()
        if layer is None:
            raise ValueError('Choose a raster layer first.')
        if self.needs_choice() and not self.recipe_path:
            raise ValueError('Compare previews and choose a candidate before extraction.')
        parameters = dict(
            INPUT=layer, MODE=self.extraction_mode(), OUTPUT=check_output(self.output.text().strip()),
            MAX_PIXELS=self.limit.value(),
        )
        if self.recipe_path:
            parameters['RECIPE'] = str(self.recipe_path)
        elif self.calibrated():
            parameters.update(
                GP_METHOD=self.gp_method.currentIndex(), GP_THRESHOLD=self.gp_threshold.value(),
                GP_NORMALIZATION=self.gp_normalization.currentIndex(), FILL_GAPS=self.fill_gaps.isChecked(),
                MAX_GAP_FRACTION=self.max_gap_fraction.value(),
            )
            if self.gp_method.currentText() != 'anisotropy':
                parameters['GP_MIN_LENGTH_M'] = self.scales['MIN_LENGTH_M'].value()
        else:
            parameters.update({key: spin.value() for key, spin in self.parameters.items()})
            if layer.crs().isGeographic():
                parameters['FTHR'] = 0.
            if self.extraction_mode() == 2:
                parameters.update(GEOPHYSICS_PROFILE=1, FILTER=self.filter.currentIndex(),
                                  FEATURE=self.feature.currentIndex())
        return parameters

    def launch_task(self, algorithm_id, parameters, callback, message):
        algorithm = QgsApplication.processingRegistry().createAlgorithmById(algorithm_id)
        if algorithm is None:
            raise RuntimeError('MIRAGE Processing is unavailable. Reload the plugin and retry.')
        context = QgsProcessingContext()
        context.setProject(QgsProject.instance())
        self.feedback = MirageFeedback()
        self.feedback.progressChanged.connect(self.update_progress)
        self.task = QgsProcessingAlgRunnerTask(algorithm, parameters, context, self.feedback)
        token = id(self.task)
        _TASK_RESOURCES[token] = (algorithm, context, self.feedback, self.task)
        self.task.destroyed.connect(lambda *_, key=token: _TASK_RESOURCES.pop(key, None))
        self.task.executed.connect(callback)
        self.progress.setValue(0)
        self.progress.show()
        self.status.setText(message)
        self.refresh_actions()
        QgsApplication.taskManager().addTask(self.task)

    def start_extraction(self):
        if self.task is not None:
            return
        try:
            parameters = self.parameters_for_run()
            self.refresh_grid()
            if self.grid_blocked:
                raise ValueError('Resolve the raster checks in Input before extraction.')
            self.inspect_gaps()
            self.launch_task('mirage:extract_signatures', parameters, self.finished, 'Extracting signatures…')
        except Exception as error:
            self.status.setText(f'Cannot extract. {error}')

    def task_finished(self):
        self.task = None
        if self.closing:
            return False
        self.progress.hide()
        self.refresh_actions()
        return True

    def task_error(self, action, fallback):
        if self.feedback.isCanceled():
            return f'{action} cancelled.'
        detail = '\n'.join(dict.fromkeys(self.feedback.errors))
        return f'{action} failed. {detail or fallback}'

    def finished(self, succeeded, result):
        if not self.task_finished():
            return
        if not succeeded or not result.get('LINEAMENTS'):
            self.status.setText(self.task_error('Extraction', 'Review the Processing log and retry.'))
            # The stopped run keeps its folder, so a retry needs another one.
            self.propose_output()
            return
        self.result_paths = result
        self.open_folder.show()
        self.open_report.show()
        self.open_folder.setToolTip(result['OUTPUT'])
        self.open_report.setToolTip(result['REPORT'])
        if result.get('ANISOTROPY'):
            layer = self.iface.addRasterLayer(result['ANISOTROPY'], 'MIRAGE azimuth and coherence', 'gdal')
            message = ('Azimuth and coherence raster loaded.' if layer and layer.isValid()
                       else 'Raster saved. Open the output folder to load it manually.')
        else:
            layer = self.iface.addVectorLayer(result['LINEAMENTS'] + '|layername=lineaments', 'MIRAGE lines', 'ogr')
            if layer and layer.isValid():
                symbol = QgsLineSymbol.createSimple({'line_color': '0,188,212,255', 'line_width': '0.55'})
                layer.setRenderer(QgsSingleSymbolRenderer(symbol))
                layer.triggerRepaint()
                if hasattr(self.iface, 'layerTreeView'):
                    self.iface.layerTreeView().refreshLayerSymbology(layer.id())
                count = layer.featureCount()
                unit = 'line' if count == 1 else 'lines'
                message = f'{count} {unit} loaded.' if count else self.empty_message()
                if count and self.calibrated():
                    message += ('\nLines mark strong gradients, not confirmed faults or contacts. '
                                + (MAXIMUM_NOTE if self.maximum_normalization() else PERCENTILE_NOTE))
            else:
                message = 'Lines saved. Open the output folder to load the GeoPackage manually.'
        self.clear_comparison()
        self.status.setText(message)
        self.propose_output(force=True)
        self.scroll.ensureWidgetVisible(self.status, 0, 25)

    def maximum_normalization(self):
        return (self.calibrated() and self.gp_method.currentText() != 'anisotropy'
                and self.gp_normalization.currentText() == 'maximum')

    def empty_message(self):
        if self.calibrated():
            return ('No lines found. Lower the threshold or minimum length, '
                    'or use percentile normalization if one anomaly dominates.')
        return 'No lines found. Reduce the minimum length or compare the Detail candidate.'

    def open_result(self, key):
        path = self.result_paths.get(key)
        if not path or not Path(path).exists():
            self.status.setText('The result path has moved or is unavailable. Check the output folder.')
        elif not QDesktopServices.openUrl(QUrl.fromLocalFile(path)):
            self.status.setText(f'Could not open {path}. Open it from the file manager.')

    def update_progress(self, value):
        if not self.closing:
            self.progress.setValue(int(value))

    def cancel(self):
        if self.task is not None and self.feedback:
            self.feedback.cancel()
            self.status.setText('Cancelling after the current processing stage…')

    def clear_comparison(self):
        if self.comparison is not None:
            self.comparison_area.removeWidget(self.comparison)
            self.comparison.hide()
            self.comparison.deleteLater()
            self.comparison = None

    def invalidate_recipe(self, *_):
        if not self.applying_recipe:
            self.recipe_path = None
            self.clear_comparison()
            self.update_mode()

    def scale_options(self):
        layer = self.raster.currentLayer()
        if layer is None:
            raise ValueError('Choose a raster layer first.')
        return {
            'INPUT': layer, 'KIND': self.kind.currentIndex(), 'GOAL': self.scale_goal.currentIndex(),
            **{key: spin.value() for key, spin in self.scales.items()},
        }

    def scale_snapshot(self):
        options = self.scale_options()
        options['INPUT'] = (options['INPUT'].id(), options['INPUT'].source())
        options['MODE'] = (self.manual.isChecked(), self.gp_method.currentIndex(),
                           self.gp_normalization.currentIndex(), self.gp_threshold.value())
        if self.calibrated():
            options.update(FILL_GAPS=self.fill_gaps.isChecked(), MAX_GAP_FRACTION=self.max_gap_fraction.value())
        return options

    def start_preview(self):
        if self.task is not None:
            return
        try:
            if not self.can_compare():
                raise ValueError('Select a compatible workflow to compare candidates.')
            parameters = self.scale_options()
            self.refresh_grid()
            if self.grid_blocked:
                raise ValueError('Resolve the raster checks in Input before comparing.')
            self.inspect_gaps()
            self.invalidate_recipe()
            self.preview_result = None
            self.preview_snapshot = self.scale_snapshot()
            if hasattr(self.iface, 'mapCanvas'):
                canvas = self.iface.mapCanvas()
                transform = QgsCoordinateTransform(canvas.mapSettings().destinationCrs(),
                                                   parameters['INPUT'].crs(), QgsProject.instance())
                parameters['CENTER'] = QgsReferencedPointXY(transform.transform(canvas.center()),
                                                            parameters['INPUT'].crs())
            output = temporary_root() / ('preview_' + uuid.uuid4().hex)
            parameters.update(OUTPUT=str(output), WINDOW_PIXELS=256, MAX_PIXELS=self.limit.value())
            if self.calibrated():
                parameters.update(FILL_GAPS=self.fill_gaps.isChecked(), MAX_GAP_FRACTION=self.max_gap_fraction.value())
            self.launch_task('mirage:preview_candidates', parameters, self.preview_finished, 'Comparing the map window…')
        except Exception as error:
            self.comparison_status.setText(f'Cannot compare. {error}')

    def preview_finished(self, succeeded, result):
        if not self.task_finished():
            return
        self.status.clear()
        if not succeeded or not result.get('PLAN'):
            self.comparison_status.setText(self.task_error('Comparison', 'Pan over valid raster cells and retry.'))
            return
        if not self.raster.currentLayer() or self.scale_snapshot() != self.preview_snapshot:
            self.comparison_status.setText('Input settings changed. Compare again before choosing.')
            return
        try:
            path = result['PLAN']
            plan = json.loads(Path(path).read_text(encoding='utf-8'))
            self.preview_result = result
            self.comparison = self.comparison_tabs(plan, path)
            self.comparison_area.addWidget(self.comparison)
            self.comparison_status.setText('Review each overlay on the same native-resolution window.')
            self.scroll.ensureWidgetVisible(self.comparison_status, 0, 20)
        except Exception as error:
            self.comparison_status.setText(f'Could not read the comparison. Compare again. {error}')

    def choose_candidate(self, path, candidate_id):
        try:
            from .core.adaptive import select_recipe, validate_recipe
            if self.scale_snapshot() != self.preview_snapshot:
                raise ValueError('Input settings changed. Compare again before choosing.')
            plan = json.loads(Path(path).read_text(encoding='utf-8'))
            recipe = select_recipe(plan, candidate_id)
            candidate = validate_recipe(recipe, self.raster.currentLayer().source())
            selected_path = Path(path).parent / ('selected_' + uuid.uuid4().hex + '.json')
            with selected_path.open('x', encoding='utf-8') as handle:
                json.dump(recipe, handle, indent=2)
            self.applying_recipe = True
            try:
                if 'method' in candidate:
                    self.gp_threshold.setValue(candidate['threshold'])
                    self.preview_snapshot = self.scale_snapshot()
                self.recipe_path = selected_path
                self.comparison_status.setText(f'{candidate_id.capitalize()} selected for full extraction.')
                self.refresh_actions()
            finally:
                self.applying_recipe = False
        except Exception as error:
            self.comparison_status.setText(f'Could not use this candidate. {error}')
