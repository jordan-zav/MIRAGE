"""Use host GIS libraries; missing image libraries live outside the QGIS install."""

import importlib
import os
from pathlib import Path
import sys

PACKAGES = {
    'skimage': 'scikit-image>=0.25,<0.27',
    'imageio': 'imageio>=2.33,<3',
    'tifffile': 'tifffile>=2024.2,<2027',
    'lazy_loader': 'lazy-loader>=0.4,<1',
    'networkx': 'networkx>=3,<4',
    'PIL': 'pillow>=10,<14',
    'packaging': 'packaging>=23',
}
OPTIONAL_PACKAGES = {'pywt': 'PyWavelets>=1.6,<2'}


def dependency_directory():
    override = os.environ.get('MIRAGE_QGIS_DEPENDENCIES')
    if override:
        return Path(override)
    version = f'py{sys.version_info.major}{sys.version_info.minor}'
    from qgis.core import QgsApplication
    return Path(QgsApplication.qgisSettingsDirPath())/'python'/'mirage_dependencies'/version


def activate():
    path = dependency_directory()
    # Keep QGIS' NumPy/GDAL and other already available packages first.
    if path.is_dir() and str(path) not in sys.path:
        sys.path.append(str(path))
    importlib.invalidate_caches()


def temporary_root():
    import tempfile
    result = Path(tempfile.gettempdir())/'MIRAGE_QGIS'
    result.mkdir(parents=True, exist_ok=True)
    return result


def missing_libraries(*, wavelets=False):
    activate()
    missing = {}
    optional = OPTIONAL_PACKAGES if wavelets else {}
    for module in ('numpy', 'scipy', 'shapely', 'pyproj', 'osgeo.gdal', *PACKAGES, *optional):
        try:
            importlib.import_module(module)
        except Exception as error:
            missing[module] = str(error)
    return missing


def installation_command(*, wavelets=False):
    missing = missing_libraries(wavelets=True) if wavelets else missing_libraries()
    available = {**PACKAGES, **OPTIONAL_PACKAGES}
    host_missing = set(missing)-set(available)
    if host_missing:
        raise RuntimeError('Required QGIS libraries unavailable: '+', '.join(sorted(host_missing)))
    executable = Path(sys.prefix)/('python.exe' if os.name == 'nt' else 'bin/python3')
    if not executable.is_file():
        raise RuntimeError('Cannot find the Python interpreter of this QGIS installation.')
    packages = [available[module] for module in missing]
    if not packages:
        return None
    directory = dependency_directory()
    directory.mkdir(parents=True, exist_ok=True)
    cache = directory.parent/'wheel-cache'
    arguments = ['-m', 'pip', 'install', '--disable-pip-version-check', '--no-deps', '--upgrade',
                 '--no-compile', '--only-binary=:all:', '--cache-dir', str(cache),
                 '--target', str(directory), *packages]
    return str(executable), arguments


def require_runtime(*, wavelets=False):
    missing = missing_libraries(wavelets=True) if wavelets else missing_libraries()
    if 'pywt' in missing:
        raise RuntimeError('Wavelets requires PyWavelets. Open the MIRAGE panel, choose wavelets and install missing libraries.')
    if missing:
        raise RuntimeError('Open MIRAGE and install its missing libraries: '+', '.join(missing))
