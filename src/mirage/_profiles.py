"""Named scientific profiles, separate from historical display presets."""
import json
from pathlib import Path

GEOPHYSICS_METHODS = ('worming', 'thdr', 'wavelets', 'anisotropy')
NORMALIZATIONS = ('maximum', 'percentile')


def resolve_geophysics_options(method=None, threshold=None, normalization=None):
    config = profiles()['geophysics']
    method = config['method'] if method is None else method
    threshold = config['threshold'] if threshold is None else threshold
    normalization = 'maximum' if normalization is None else normalization
    if method not in GEOPHYSICS_METHODS:
        raise ValueError('Geophysics method must be worming, thdr, wavelets or anisotropy.')
    if not isinstance(threshold, (int, float)) or not 0 <= threshold <= 1:
        raise ValueError('Geophysics threshold must be in [0, 1].')
    if normalization not in NORMALIZATIONS:
        raise ValueError('Geophysics normalization must be maximum or percentile.')
    return dict(config, method=method, threshold=threshold, normalization=normalization)


def profiles():
    calibrated = json.loads(Path(__file__).with_name('geophysics_calibration.json').read_text(encoding='utf-8'))
    return {'geophysics': calibrated,
            'legacy-array': {'method': 'thdr', 'threshold': .2, 'scales_cells': [1, 2, 4], 'heights_cells': [0, 2, 4],
                             'description': 'Previous 1.3 development array defaults; not v1.2 file parity'},
            'legacy-v120': {'description': 'Unchanged v1.2 numerical file pipeline; file API/CLI/QGIS only'}}


def settings(profile, pixel_size):
    if profile == 'legacy-v120':
        raise ValueError('legacy-v120 requires the file pipeline; use legacy-array for previous array defaults.')
    config = profiles().get(profile)
    if config is None:
        raise ValueError('Unknown MIRAGE scientific profile: ' + str(profile))
    return dict(method=config['method'], threshold=config['threshold'],
                scales=tuple(pixel_size * value for value in config['scales_cells']),
                heights=tuple(pixel_size * value for value in config['heights_cells']))
