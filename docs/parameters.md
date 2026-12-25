# MIRAGE extraction parameters

## Calibrated geophysics

In the CLI, the mode is **Geophysics Potential Fields** and the calibrated profile is **geophysics**. The following options apply to that profile.

| CLI option | File API keyword | Processing parameter | Values and effect |
| --- | --- | --- | --- |
| --gp-method | geophysics_method | GP_METHOD | worming (default), thdr, wavelets or anisotropy. Worming traces horizontal-gradient ridges at continuation heights of 0, 2 and 4 cells. THDR uses the source level. Wavelets uses separable Gaussian first derivatives at scales of 1, 2 and 4 cells and requires PyWavelets. Anisotropy writes structure-tensor azimuth and coherence. |
| --gp-threshold | geophysics_threshold | GP_THRESHOLD | Ridge threshold from 0 to 1, default 0.50. A ridge must exceed the threshold. Anisotropy uses no ridge threshold. |
| --gp-normalization | geophysics_normalization | GP_NORMALIZATION | maximum (default) or percentile, applied separately by continuation level or wavelet scale. Only the strength delivered by percentile is clipped to [0, 1]; ridge detection uses the uncapped ratio to the 99.5th percentile. Anisotropy returns coherence. |
| — | minimum_length_m | GP_MIN_LENGTH_M | Optional positive length in metres for direct calibrated line extraction. Processing leaves it unset by default. The panel starts at four cells. A selected recipe supplies its own length. |
| --fill-gaps | fill_gaps | FILL_GAPS | Opt in to nearest-valid-cell filling. The default requires a complete grid. |
| --max-gap-fraction | max_gap_fraction | MAX_GAP_FRACTION | Maximum portion of missing cells among all cells, in [0, 1]. The default is 0.10. |

The file workflow uses the mean of RGB in calibrated geophysics. Bounds and examples for other inputs appear in the [workflow](workflow.md). A grid above the 16,000,000-pixel default limit requires a crop or an explicit larger limit in the file API or QGIS. Processing reads the complete grid into memory.

## Historical controls

The defaults below are the file API and Processing starting values. The CLI default preset, **Structural continuity**, uses the same six numeric values. Other named presets supply their own values.

| CLI option | Control | Default | Units and effect |
| --- | --- | ---: | --- |
| --radi | RADI | 3 | Smoothing radius in native pixels. Tonal Canny detection uses a minimum sigma of 1.2 pixels. Legacy geophysics skips Gaussian smoothing at zero. |
| --gthr | GTHR | 66 | Detection strictness, dimensionless. Tonal Canny uses its own thresholds. Legacy geophysics divides the value by 1,000 for curvature detection. |
| --lthr | LTHR | 28 | Minimum path length for legacy detection, in pixels. |
| --fthr | FTHR | 4 | Polyline simplification tolerance in source CRS units. A geographic input requires zero. |
| --athr | ATHR | 16 | Angle tolerance for linking, in degrees. The legacy detector can adjust its linking rules by mode. |
| --dthr | DTHR | 12 | Endpoint distance for linking, in pixels. The legacy detector can adjust its linking rules by mode. |

Legacy geophysics also reads the filter list (--gp-filters), structure type (--gp-type, default trough) and local curvature stride (--gp-stride, default 1 cell). The CLI supplies TDR,AS when the legacy-v120 profile is selected and no list is supplied, while the QGIS legacy filter starts at TDR. Supplying a filter list without an explicit profile selects legacy-v120. Some tonal inputs use the binary-mask path and skip Canny smoothing and thresholding.

If calibrated geophysics is active, explicit --radi, --gthr, --lthr, --fthr, --athr, --dthr, --gp-type and --gp-stride settings appear in ignored_options and in a stderr message. Standard output remains JSON.

## Adaptive physical scales

Processing parameters MIN_LENGTH_M, SMOOTHING_M, GAP_M and SIMPLIFY_M default to 280, 30, 120 and 4 metres. Smoothing, gap linking and simplification apply to tonal and geometry candidates. A calibrated geophysical plan uses worming and maximum normalization with thresholds 0.50, 0.65 and 0.35. Its minimum length is a filter on the final line geometry. The plan records native resolution separately from the resolution of any sampled analysis grid.

## Command-line controls

| Option | Effect |
| --- | --- |
| -i, --input | One or more input GeoTIFF paths or glob patterns. |
| -o, --output | New or empty destination. Multiple inputs write separate folders named for the input file stems and return a JSON list. |
| --feature-mode | Geological signature (default), Archaeological signature or Geophysics Potential Fields. |
| --profile | Starting legacy preset. Structural continuity is the default. |
| --auto | Requests the existing heuristic settings recommender. It requires Rasterio and may replace the starting preset and mode. |
| --input-kind | unknown (default), terrain, magnetic, gravity or optical. This declaration supplies context for --auto. |
| --compute | auto (default), cpu or gpu preference for --auto. |
| --recipe | Runs a selected, source-bound recipe from JSON. It is an alternative to --auto. |
| --geophysics-profile | geophysics or legacy-v120. An existing recipe can select its profile. |
| --rgb-conversion | auto (default), average, gli, vari or luma for the legacy file workflow. Auto uses gli in geometry mode and average in other modes. |

[Workflow](workflow.md) · [Profile reference](SCIENTIFIC_PROFILES.md)
