# Changelog

## 1.5.2 — 2026-12-27

- Set the QGIS plugin author metadata to Jordan Zavaleta by removing (GisGeo Dev). No functional or numerical changes from 1.5.1.

## 1.5.1 — 2026-12-25

- Process the full grid in the QGIS comparison of calibrated thresholds. In 1.5.0 it normalized a crop by its own maximum, so the lines and the chosen threshold did not carry over to the extraction. Each tab now reports the lines in the window and in the full grid.
- Check raster gaps over the full grid before a calibrated comparison and apply the panel pixel limit to it.
- Propose a new output folder after a cancelled or failed extraction so that it can be retried.
- Warn in the panel and Processing that thresholds are relative to the grid, that noise also yields lines, that maximum normalization depends on the grid extent and that percentile adds false lines.
- Add an evaluation of false positives, stability and mapped-fault concordance ([record](docs/VALIDATION_1_5_1.md)). Maximum normalization stays the default.
- Adjust the QGIS package for the plugin portal: the licence file is named LICENSE and the build manifest lists file sizes. The calibration metadata no longer carries the bank digest.
- Model downloads accept only HTTPS, including redirects.
- Extraction results are unchanged from 1.5.0.

## 1.5.0 — 2026-12-25

- Expose calibrated geophysical methods, thresholds and normalization through the file API, CLI and QGIS. Anisotropy exports a two-band GeoTIFF and empty line layers. The default worming geometry matches 1.4.1.
- Add optional nearest-valid-cell gap fill with a maximum missing fraction. Clip output lines to valid cells, restore NoData in anisotropy rasters and report the fill.
- Compare three calibrated worming thresholds in new geophysical adaptive recipes. Saved schema-1 geophysical recipes use legacy-v120.
- Report ignored legacy CLI flags on stderr and in JSON with the calibrated profile. Make PyWavelets optional in QGIS and declare compatibility with QGIS 3.40–4.99.
- Reorganize the QGIS panel into four steps that show only the controls in effect, check the raster before running and start physical lengths from its cell size.
- Software verification covers the new controls. The geological, archaeological and legacy-v120 extraction paths keep their prior behavior.

## 1.4.1 — 2026-11-28

- Improve FFT, binning and derivative-stencil performance while preserving extraction results.
- Run QGIS recommendations asynchronously, restrict geophysics profiles to geophysical mode, clean up closed dialogs and ignore wheel events on unfocused numeric controls.
- Resolve the optional Windows smoke-test font from the environment.
- Builds record SOURCE_DIRTY from tracked changes only, so the untracked staging tree of a build no longer marks clean sources as dirty.

## 1.4.0 — 2026-11-21

- A GeoPackage write rejected before it starts (invalid CRS, missing io extra) no longer leaves a reservation that blocks the corrected retry; a write that fails midway is recorded as failed instead of writing.
- The Markdown run report of the calibrated geophysics profile lists the method, threshold and continuation heights actually applied, and states that the numeric legacy controls were not used.
- ONNX manifests accept an uppercase SHA-256, as printed by PowerShell Get-FileHash.
- The CLI needs Rasterio only for --auto; a missing raster backend names the io extra. The QGIS build manifest takes its version from metadata.txt.
- The lazy-import test runs from a source checkout without an installed distribution.
- Wheels built from a source distribution, as python -m build does, now record their source commit: the sdist carries it, and the release inspection rejects a wheel without one. Wheels of 1.3.0 report no commit.
- The mirage console command ends expected failures with a single error line and exit status 1 instead of a traceback; mirage.cli.main still raises for in-process callers.
- Host GDAL 3.11 or later uses the MEM vector driver instead of the deprecated Memory driver.
- Tests: an end-to-end run of the neural route against a small generated ONNX model (onnx joins the dev extra), agreement of every declared version number, and the console error path. CI also runs on Linux and Python 3.13.

- The public-region evaluation reports a chance level and a rigid-placement null. At 500 m, concordance with the 1:1M mapped faults does not exceed chance in Mount Isa or Broken Hill for worming or route B; Pilbara shows a nominal excess that does not survive Holm correction. The validation record states this and that the calibrated threshold, relative to the scene maximum, returns few lines on large regional grids.

## 1.3.0 — 2026-11-15

- Installable mirage-geo distribution, lazy mirage API, CLI and optional io, wavelets, nn and gui extras; historical source import adapters retained.
- Geophysics only: route A adds THDR, multilevel worming, continuous wavelets and tensor anisotropy. Route B supports explicit, hash-verified external ONNX models on CPU; no weights or automatic downloads.
- Calibrated geophysics defaults to worming at 0.50, selected on validation only. Explicit legacy-v120 preserves the historical file pipeline; legacy-array preserves THDR at 0.20. Existing source-bound recipes retain their execution contract.
- Wavelet boundary reflection, datum removal and concave ridge checks correct edge artifacts. Regression tests are separate from scientific effectiveness.
- Expanded bank: 3,000 synthetic scenes and three Australian public-map regions. B fails joint superiority criteria; greater cartographic coverage accompanies greater unmatched density and worse synthetic localization.
- Geological and archaeological modes preserve v1.2.0 behavior and were not reevaluated. No route identifies geological origin.
- Portable QGIS dependency placement, explicit training input paths, bilingual documentation, research index, citation metadata and tag-only OIDC publication workflow prepared.

## 1.2.0

- Declared input kind and physical-scale recipes on projected metre grids.
- Three sensitivities on the same native QGIS preview window, human recipe selection and source identity validation.
- Native resolution retained separately from recommendation samples; GDAL/OSR host CRS handling and successive-task/unload checks.
- Historical origin heuristics disabled; circular morphology does not establish archaeology.

## 1.1.0

- Primary QGIS dock and Processing provider with one shared numerical core; standalone Tk interface retained.
- Native GDAL/OGR I/O, raster/NoData/alpha controls, protected output directories and execution provenance.
- English and Spanish documentation and reproducible allowlisted plugin ZIP.

## 1.0.0

- Initial standalone raster signature extraction, Tk GUI and command-line workflow.
- Historical geological, archaeological and geophysical presets, line linking, curvature/chord controls and vector exports.
- Standalone Windows build and GPL licensing documentation.

History basis: initial implementation 771e8c1; QGIS 02a3add; physical recipes 032bb05 (v1.2.0 main 06b5d86); packaging f7124ae; expanded protocol 9574866; wavelet correction e3dda4d; calibrated defaults 2b4468a; public concordance 126ba1b. Research findings are summarized in [validation](docs/VALIDATION_1_3_0.md).
