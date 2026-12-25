# MIRAGE for QGIS 1.5.1

**English** · [Español](README.es.md)

MIRAGE extracts raster lineaments for review alongside reference layers.

## Installation

1. **Plugins → Manage and Install Plugins → Install from ZIP** installs the complete plugin archive.
2. **Raster → MIRAGE** opens the panel.
3. The panel offers to install missing image libraries. Installation requires internet access and the QGIS Python environment's pip. The target is a Python-version-specific directory under the active QGIS profile, or the directory named by MIRAGE_QGIS_DEPENDENCIES.

The plugin declares QGIS 3.40–4.99. It uses GDAL, NumPy, SciPy, Shapely and pyproj supplied by QGIS. The installer requests scikit-image ≥0.25 and <0.27. Wavelets alone requires PyWavelets ≥1.6 and <2.

## Panel workflow

1. **Input**. A local GDAL raster, its declared type and the objective determine the available workflow. Magnetic and gravity data with a continuity or detail objective use calibrated geophysics. The geometry objective uses the geometry workflow.
2. **Parameters**. Calibrated extraction offers worming, THDR, wavelets and anisotropy. Worming with threshold 0.50 and maximum normalization is the starting configuration. Thresholds are relative to each grid, so noise also yields lines, and with maximum normalization cropping the grid can change them. Percentile keeps weaker contacts and adds more false lines. The starting minimum line length is four raster cells, shown in metres. Anisotropy uses no line length, ridge threshold or response normalization. Gap filling is optional and accepts at most 10% missing cells by default. The advanced controls include the full-raster pixel limit and access to legacy numerical settings.
3. **Compare and choose**. The map centre sets the review window, up to 256 native pixels per side. The panel shows the three candidates in tabs. Terrain and other physical-scale candidates require a selection before extraction. Calibrated worming with maximum normalization can compare thresholds 0.50 (balanced), 0.65 (conservative) and 0.35 (detail) on the same native window. Selecting a candidate applies its settings to full extraction. Other calibrated settings and legacy numerical settings can run directly. Calibrated previews process the full grid and match the extraction; other previews process the crop, whose boundaries can affect them.
4. **Output**. The panel proposes an unused folder beside a local source raster or the saved project. It accepts a new or empty folder and preserves previous results. After extraction it loads the lines and offers to open the folder or report. Anisotropy loads the azimuth and coherence raster and writes empty line layers.

Adaptive previews require square, orthogonal pixels and a projected metre CRS. Geophysics also requires a north-up grid. The input checks flag grid, gap and size issues before extraction. Gap filling uses the nearest valid cells and can change nearby responses. Line geometry excludes the original gaps and the anisotropy bands retain NoData there.

### Processing

The Processing toolbox offers **Extract raster signatures** (mirage:extract_signatures), **mirage:recommend_parameters** and **mirage:preview_candidates**. A preview accepts CENTER in the source CRS and a window side of 32–512 native pixels (WINDOW_PIXELS, default 256). Direct calibrated line extraction in Processing offers GP_MIN_LENGTH_M. It is unset by default; the panel starts at four raster cells. A saved selection can be run with RECIPE in Processing or --recipe in the CLI. The recipe records the raster path, size and modification time. Geophysical recipes saved as mirage-adaptive-1 still run through legacy-v120. New geophysical plans use mirage-adaptive-2.

## Source and licence

The development ZIP includes the shared core and its build manifest. The new settings have software checks. Jordan Zavaleta, [GisGeo Dev](https://gisgeo.dev). [Source repository](https://github.com/jordan-zav/MIRAGE) · [GPL-3.0-or-later](https://github.com/jordan-zav/MIRAGE/blob/main/LICENSE.txt).
