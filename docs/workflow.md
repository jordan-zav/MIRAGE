# MIRAGE extraction workflow

## Input

The workflow starts with a local raster. A single-band grid, RGB or RGBA with an explicitly marked alpha band is supported. File extraction requires a CRS and a grid of at least 3 × 3 pixels. Calibrated extraction requires at least 8 × 8 cells. The CLI accepts GeoTIFF. In QGIS, the panel uses the raster's declaration and the selected objective.

Magnetic and gravity inputs use calibrated geophysics for the continuity or detail objective. The geometry objective uses the existing geometry detector. Other inputs use the tonal detector for continuity or detail. Adaptive preview requires square orthogonal pixels and a projected CRS in metres. Geophysical extraction also requires north-up alignment. A separate reprojection or warp prepares an incompatible grid.

## Settings and comparison

The panel exposes the applicable settings under **Parameters**. Starting lengths in the panel follow the raster cell size: four cells for the minimum length of calibrated lines, and 28, 3, 12 and 0.4 cells for minimum length, smoothing, linking gap and simplification in the other modes. Values typed by the user are kept when the raster changes. In direct Processing runs the length is optional and initially unset. The [QGIS guide](../mirage_qgis/README.md) describes the four panel sections. For direct geophysical extraction, the default is worming at threshold 0.50 with maximum normalization. THDR and wavelets trace ridges, while anisotropy estimates tangent azimuth and coherence. The advanced settings expose the original numerical controls and the full-grid pixel limit.

Adaptive comparison uses a common native-resolution window around the map centre. The panel requires a candidate selection for the adaptive tonal and geometry runs. A calibrated comparison uses worming and three thresholds at maximum normalization. The overlay, trace count and settings describe each candidate. The calibrated comparison processes the full grid for each threshold and shows the lines that cross the window, so they match the full extraction. It takes about as long as three extractions. Tonal and geometry previews process only the window, whose boundaries can alter the responses. The selected recipe carries the settings into full extraction.

Maximum normalization measures every response against the strongest anomaly of the grid. When a few intense bodies dominate, weaker contacts stay below the threshold. Percentile normalization brings them back.

## Reading the lines

- **Noise yields lines.** Thresholds are relative to each grid, so a grid without structure still returns lines. Compare the result with the grid and look for coherent, continuous trends.
- **The extent matters.** With maximum normalization, cropping the grid can change the lines because the reference anomaly changes. Fix the study extent before comparing thresholds or areas. Percentile is less sensitive to this.
- **Choosing a normalization.** Maximum is the default and returns fewer lines with higher precision. Percentile suits regional grids where a few intense anomalies hide the rest, provided every line is checked.
- **Lines are gradients.** A line marks a strong lateral change in the field. Calling it a fault or a contact requires geological evidence.

The [1.5.1 evaluation](VALIDATION_1_5_1.md) gives the measurements behind these points.

In Processing, mirage:recommend_parameters writes a plan, mirage:preview_candidates writes native-window previews, and mirage:extract_signatures accepts the selected recipe through RECIPE. The CLI accepts the same selection through --recipe. A recipe is linked to the source path, size and modification time.

## Output and review

File jobs write a Shapefile, a GeoPackage, mirage_report.json, mirage_report.md and a mirage_run.json status record. Successful line extraction loads the GeoPackage lines into QGIS. Anisotropy writes anisotropy.tif with tangent azimuth, in degrees clockwise from north modulo 180, and coherence in [0, 1]. Its line layers are empty.

Reports record the input SHA-256, CRS, effective geophysical settings and any gap filling. Filled areas remain excluded from final geometry and retain NoData in anisotropy. Responses next to a filled area can change. The output folder and report are accessible from the panel after completion.

[Parameter reference](parameters.md) · [API](API.md) · [1.5.1 evaluation](VALIDATION_1_5_1.md) · [Historical validation](VALIDATION_1_3_0.md)
