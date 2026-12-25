"""Enable only the controls used by the Processing extraction dialog."""

from qgis.core import Qgis


def _standard_dialog(algorithm, parent):
    if Qgis.QGIS_VERSION_INT >= 40000:
        from processing.gui.algorithm_widget import AlgorithmWidget

        dialog = AlgorithmWidget(algorithm, parent=parent)
        wrapper = dialog.mainWidget().wrapper
    else:
        from processing.gui.AlgorithmDialog import AlgorithmDialog

        dialog = AlgorithmDialog(algorithm, parent=parent)
        wrapper = dialog.mainWidget().wrappers.__getitem__

    return dialog, wrapper


def _set_enabled(wrappers, effective):
    for name, enabled in effective.items():
        parameter = wrappers[name]
        widget = parameter.wrappedWidget()
        if widget is not None:
            widget.setEnabled(enabled)
        label = parameter.wrappedLabel()
        if label is not None:
            label.setEnabled(enabled)


def create_extraction_widget(algorithm, parent):
    dialog, wrapper = _standard_dialog(algorithm, parent)
    legacy = ('RADI', 'GTHR', 'LTHR', 'FTHR', 'ATHR', 'DTHR')
    watched = ('RECIPE', 'MODE', 'GEOPHYSICS_PROFILE', 'GP_METHOD', 'FILL_GAPS')
    managed = (*legacy, 'FILTER', 'FEATURE', 'GEOPHYSICS_PROFILE', 'GP_METHOD',
               'GP_THRESHOLD', 'GP_NORMALIZATION', 'GP_MIN_LENGTH_M', 'FILL_GAPS', 'MAX_GAP_FRACTION', 'MODE')
    wrappers = {name: wrapper(name) for name in dict.fromkeys((*watched, *managed))}

    def refresh(*_):
        recipe_value = wrappers['RECIPE'].parameterValue()
        manual = not (isinstance(recipe_value, str) and recipe_value.strip())
        geophysics = wrappers['MODE'].parameterValue() == 2
        legacy_geophysics = wrappers['GEOPHYSICS_PROFILE'].parameterValue() == 1
        calibrated = manual and geophysics and not legacy_geophysics
        trace_method = wrappers['GP_METHOD'].parameterValue() != 3
        effective = {
            **dict.fromkeys(legacy, manual and (not geophysics or legacy_geophysics)),
            'MODE': manual,
            'GEOPHYSICS_PROFILE': manual and geophysics,
            'FILTER': manual and geophysics and legacy_geophysics,
            'FEATURE': manual and geophysics and legacy_geophysics,
            'GP_METHOD': calibrated,
            'GP_THRESHOLD': calibrated and trace_method,
            'GP_NORMALIZATION': calibrated and trace_method,
            'GP_MIN_LENGTH_M': calibrated and trace_method,
            'FILL_GAPS': calibrated,
            'MAX_GAP_FRACTION': calibrated and bool(wrappers['FILL_GAPS'].parameterValue()),
        }
        _set_enabled(wrappers, effective)

    for name in watched:
        wrappers[name].widgetValueHasChanged.connect(refresh)
    refresh()
    return dialog


def create_preview_widget(algorithm, parent):
    dialog, wrapper = _standard_dialog(algorithm, parent)
    watched = ('KIND', 'GOAL', 'FILL_GAPS')
    legacy_scales = ('SMOOTHING_M', 'GAP_M', 'SIMPLIFY_M')
    wrappers = {name: wrapper(name) for name in (*watched, *legacy_scales, 'MAX_GAP_FRACTION')}

    def refresh(*_):
        geophysics = wrappers['KIND'].parameterValue() in (2, 3) and wrappers['GOAL'].parameterValue() != 2
        _set_enabled(wrappers, {
            **dict.fromkeys(legacy_scales, not geophysics),
            'FILL_GAPS': geophysics,
            'MAX_GAP_FRACTION': geophysics and bool(wrappers['FILL_GAPS'].parameterValue()),
        })

    for name in watched:
        wrappers[name].widgetValueHasChanged.connect(refresh)
    refresh()
    return dialog
