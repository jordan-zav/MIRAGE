"""Native widgets for the four steps of the MIRAGE panel."""

from pathlib import Path

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QPalette, QPixmap
from qgis.PyQt.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QFrame, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton, QScrollArea,
    QSizePolicy, QSpinBox, QStyle, QStyleOptionFrame, QStylePainter, QTabWidget, QTextEdit, QToolButton, QVBoxLayout, QWidget,
)
from qgis.core import Qgis
from qgis.gui import QgsMapLayerComboBox

from .core._profiles import GEOPHYSICS_METHODS, NORMALIZATIONS


def note(text=''):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setMinimumWidth(0)
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    return label


def combo(items, tip):
    widget = QComboBox()
    widget.addItems(items)
    widget.setToolTip(tip)
    widget.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
    return widget


def number(value, low, high, decimals, tip):
    widget = QDoubleSpinBox()
    widget.setDecimals(decimals)
    widget.setRange(low, high)
    widget.setValue(value)
    widget.setToolTip(tip)
    return widget


def form_layout(group=None):
    form = QFormLayout(group) if group is not None else QFormLayout()
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    return form


class OutputPathEdit(QLineEdit):
    def paintEvent(self, event):
        # Keep the folder name visible at rest and expose the full path for editing.
        if self.hasFocus() or not self.text():
            super().paintEvent(event)
            return
        option = QStyleOptionFrame()
        self.initStyleOption(option)
        painter = QStylePainter(self)
        painter.drawPrimitive(QStyle.PrimitiveElement.PE_PanelLineEdit, option)
        rect = self.style().subElementRect(QStyle.SubElement.SE_LineEditContents, option, self)
        rect.adjust(3, 0, -3, 0)
        text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideLeft, rect.width())
        painter.drawItemText(rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                             option.palette, self.isEnabled(), text, QPalette.ColorRole.Text)


class AdvancedSection(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.toggle = QToolButton()
        self.toggle.setCheckable(True)
        self.toggle.setText('Advanced')
        self.toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        layout.addWidget(self.toggle, alignment=Qt.AlignmentFlag.AlignLeft)
        self.body = QGroupBox()
        layout.addWidget(self.body)
        self.form = form_layout(self.body)
        self.toggle.toggled.connect(self.update_expansion)
        self.update_expansion(False)

    def update_expansion(self, expanded):
        self.body.setVisible(expanded)
        self.toggle.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)

    def isCollapsed(self):
        return not self.toggle.isChecked()

    def setCollapsed(self, collapsed):
        self.toggle.setChecked(not collapsed)


class PanelWidgets:
    """Build and show controls while the dock owns processing state."""

    def build_panel(self):
        content = QWidget()
        stack = QVBoxLayout(content)
        stack.setContentsMargins(8, 8, 8, 8)
        self.field_labels = {}

        def section(title):
            group = QGroupBox(title)
            layout = QVBoxLayout(group)
            stack.addWidget(group)
            return layout

        data = section('1  Input')
        form = form_layout()
        self.raster = QgsMapLayerComboBox()
        self.raster.setFilters(Qgis.LayerFilter.RasterLayer)
        self.raster.setAllowEmptyLayer(True, 'Choose a raster')
        self.raster.setPlaceholderText('Choose a raster')
        self.raster.setCurrentIndex(-1)
        self.raster.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.raster.setToolTip('Local single-band, RGB or RGBA raster from the QGIS project.')
        self.raster.setMinimumWidth(0)
        self.raster.setMinimumContentsLength(8)
        self.raster.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.kind = combo(['Unknown / generic edges', 'Terrain / hillshade', 'Magnetic field',
                           'Gravity field', 'Optical imagery'], 'Input type declared by the operator.')
        self.scale_goal = combo(['Structural continuity', 'More detail', 'Preserve geometry'],
                                'Controls candidate selection. Preserve geometry uses the geometry workflow.')
        self.field(form, 'Raster', self.raster)
        self.field(form, 'Declared type', self.kind)
        self.field(form, 'Objective', self.scale_goal)
        data.addLayout(form)
        self.grid_status = note()
        data.addWidget(self.grid_status)

        params = section('2  Parameters')
        self.parameter_status = note()
        params.addWidget(self.parameter_status)
        self.gp_fields = QWidget()
        form = form_layout(self.gp_fields)
        form.setContentsMargins(0, 0, 0, 0)
        params.addWidget(self.gp_fields)
        self.gp_method = combo(list(GEOPHYSICS_METHODS), 'Method for the declared potential-field raster.')
        self.gp_threshold = number(.50, 0, 1, 4, 'Minimum ridge response, unitless. Range: 0–1.')
        self.gp_threshold.setSingleStep(.05)
        self.gp_normalization = combo(list(NORMALIZATIONS),
            'Maximum uses min–max scaling. It returns fewer lines and changes most when the grid is cropped.\n'
            'Percentile scales by the 99.5th percentile. It suits regional grids with a few intense anomalies\n'
            'and returns more false lines.')
        self.field(form, 'Method', self.gp_method)
        self.field(form, 'Threshold', self.gp_threshold)
        self.field(form, 'Normalization', self.gp_normalization)
        self.scale_fields = QWidget()
        form = form_layout(self.scale_fields)
        form.setContentsMargins(0, 0, 0, 0)
        params.addWidget(self.scale_fields)
        self.scales = {}
        for key, label, default, minimum, tip in (
            ('MIN_LENGTH_M', 'Minimum length (m)', 280, .001, 'Discard final lines shorter than this length in metres.'),
            ('SMOOTHING_M', 'Smoothing (m)', 30, 0, 'Target smoothing radius in metres.'),
            ('GAP_M', 'Linking gap (m)', 120, 0, 'Maximum gap to link, in metres.'),
            ('SIMPLIFY_M', 'Simplification (m)', 4, 0, 'Simplification tolerance in metres.'),
        ):
            spin = number(default, minimum, 100000000, 3, tip)
            self.scales[key] = spin
            self.field(form, label, spin)
        self.fill_gaps = QCheckBox('Fill bounded gaps')
        self.fill_gaps.setToolTip('Fill by nearest valid cell for processing. Gaps remain excluded from output.')
        params.addWidget(self.fill_gaps)
        self.gap_fields = QWidget()
        form = form_layout(self.gap_fields)
        form.setContentsMargins(0, 0, 0, 0)
        self.max_gap_fraction = number(.10, 0, 1, 4, 'Maximum fraction of all cells that may be filled (0.10 = 10%).')
        self.max_gap_fraction.setSingleStep(.01)
        self.field(form, 'Gap fraction limit', self.max_gap_fraction)
        params.addWidget(self.gap_fields)

        self.advanced = AdvancedSection()
        form = self.advanced.form
        self.limit = QSpinBox()
        self.limit.setRange(9, 1000000000)
        self.limit.setValue(16000000)
        self.limit.setToolTip('Maximum number of input cells (width × height).')
        self.field(form, 'Pixel limit', self.limit)
        self.manual = QCheckBox('Use legacy numeric settings')
        self.manual.setToolTip('Apply the legacy controls directly to the full raster.')
        form.addRow(self.manual)
        self.profile = combo(['Structural continuity', 'Geo-arch balance', 'Anthropogenic detail',
                              'Magnetometry', 'Gravimetry'], 'Loads values into the legacy controls below.')
        self.field(form, 'Load preset', self.profile)
        self.parameters = {}
        for key, label, default, low, high, decimals, tip in (
            ('RADI', 'Smoothing (px)', 3, 0, 100, 0, 'Smoothing radius in native pixels.'),
            ('GTHR', 'Edge threshold', 66, 0, 100, 0, 'Legacy edge threshold. Range: 0–100.'),
            ('LTHR', 'Minimum length (px)', 28, 2, 100000, 0, 'Minimum length in native pixels.'),
            ('FTHR', 'Simplification', 4, 0, 100000, 2, 'Tolerance in source CRS map units.'),
            ('ATHR', 'Linking angle (°)', 16, 0, 180, 2, 'Maximum linking angle in degrees.'),
            ('DTHR', 'Linking gap (px)', 12, 0, 100000, 2, 'Maximum linking distance in native pixels.'),
        ):
            spin = number(default, low, high, decimals, tip)
            self.parameters[key] = spin
            self.field(form, label, spin)
        self.filter = combo(['TDR', 'AS', 'VDR1', 'VDR2', 'THDR', 'NONE'], 'Filter for legacy geophysics.')
        self.feature = combo(['trough', 'ridge'], 'Extract troughs or ridges of the selected legacy filter.')
        self.field(form, 'Filter', self.filter)
        self.field(form, 'Feature', self.feature)
        params.addWidget(self.advanced)
        self.install = QPushButton('Install missing libraries')
        params.addWidget(self.install)
        self.runtime_status = note()
        params.addWidget(self.runtime_status)
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(110)
        self.log.hide()
        params.addWidget(self.log)

        compare = section('3  Compare and choose')
        self.comparison_status = note()
        compare.addWidget(self.comparison_status)
        self.preview = QPushButton('Compare 3 previews')
        self.preview.setToolTip('Show the same window of up to 256 native pixels per side.\n'
                                'Calibrated geophysics processes the full grid to match the extraction.')
        compare.addWidget(self.preview)
        self.comparison_area = QVBoxLayout()
        compare.addLayout(self.comparison_area)

        output = section('4  Output')
        row = QHBoxLayout()
        self.output = OutputPathEdit()
        self.output.setPlaceholderText('New or empty folder')
        self.output.setToolTip('Use a new or empty folder. Previous results are preserved.')
        self.output.setMinimumWidth(0)
        browse = QPushButton('Browse…')
        browse.clicked.connect(self.choose_output)
        row.addWidget(self.output, 1)
        row.addWidget(browse)
        output.addLayout(row)
        row = QHBoxLayout()
        self.run = QPushButton('Extract')
        self.stop = QPushButton('Cancel')
        self.stop.hide()
        row.addWidget(self.run, 1)
        row.addWidget(self.stop)
        output.addLayout(row)
        self.progress = QProgressBar()
        self.progress.hide()
        output.addWidget(self.progress)
        self.status = note()
        output.addWidget(self.status)
        row = QHBoxLayout()
        self.open_folder = QPushButton('Open folder')
        self.open_report = QPushButton('Open report')
        row.addWidget(self.open_folder)
        row.addWidget(self.open_report)
        output.addLayout(row)
        self.open_folder.hide()
        self.open_report.hide()
        stack.addStretch()
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidget(content)
        self.setWidget(self.scroll)

    def field(self, form, text, control):
        label = QLabel(text)
        label.setBuddy(control)
        label.setToolTip(control.toolTip())
        form.addRow(label, control)
        self.field_labels[control] = label

    def show_control(self, control, visible):
        control.setVisible(visible)
        control.setEnabled(visible)
        label = self.field_labels.get(control)
        if label is not None:
            label.setVisible(visible)

    def comparison_tabs(self, plan, path):
        tabs = QTabWidget()
        tabs.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.choice_buttons = {}
        for candidate in plan['candidates']:
            name = candidate['id']
            page = QWidget()
            layout = QVBoxLayout(page)
            layout.setContentsMargins(4, 6, 4, 4)
            image = QLabel()
            image.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            image.setPixmap(QPixmap(str(Path(path).parent / candidate['preview_png'])).scaled(
                205, 205, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            layout.addWidget(image)
            count = candidate['preview_summary']['count']
            if 'method' in candidate:
                settings = (f"{candidate['method']} · {candidate['normalization']} · "
                            f"threshold {candidate['threshold']:g} · "
                            f"minimum {candidate['realized_scale_m']['minimum_length']:g} m")
            else:
                p = candidate['params']
                settings = (f"Smoothing {p['RADI']:g} px · threshold {p['GTHR']:g} · "
                            f"minimum {p['LTHR']:g} px · simplification {p['FTHR']:g} m · "
                            f"linking {p['DTHR']:g} px / {p['ATHR']:g}°")
            units = 'line' if count == 1 else 'lines'
            summary = f'{count} {units}'
            if 'window_lines' in candidate:
                summary = f"{candidate['window_lines']} in this window · {count} in the full grid"
            layout.addWidget(note(f'{summary}\n{settings}'))
            button = QPushButton(f'Use {name}')
            button.clicked.connect(lambda checked=False, candidate_id=name: self.choose_candidate(path, candidate_id))
            layout.addWidget(button)
            self.choice_buttons[name] = button
            tabs.addTab(page, name.capitalize())
        return tabs
