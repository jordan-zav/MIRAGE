# Scientific profiles

The geophysics profile uses worming at threshold 0.50 with continuation heights of 0, 2 and 4 native cells. The threshold was selected on the expanded synthetic validation partition. mirage.profiles() returns the configuration, validation score and frozen protocol. The bank digest is listed in the [expected hashes](research/expected_hashes.json). Default array and file lines preserve the 1.4.1 geometry.

The legacy-array profile selects THDR at 0.20. The separate array legacy method uses the TDR/ridge skeleton. The file API, CLI and QGIS support legacy-v120 for the historical v1.2 file pipeline. Existing geophysical file calls with explicit historical filters select legacy-v120 when the profile is omitted. Geophysical recipes saved with mirage-adaptive-1 also select legacy-v120.

## Response scaling

For each continuation level or wavelet scale, maximum scales a response r using (r − min) / (max − min + 0.000001). Percentile divides the unshifted response by its 99.5th percentile. A nonpositive reference yields zero response. Ridge detection uses the uncapped ratio so that sharp maxima above the percentile keep their curvature. The strength raster and sampled line strengths use the response clipped to [0, 1]. Anisotropy returns structure-tensor azimuth and coherence.

Wavelet processing reflects a full filter support and subtracts the input mean on the padded grid before transforming. It crops to the source extent before normalization. Ridge suppression uses negative Hessian curvature. The [diagnosis](research/DIAGNOSTICO_WAVELETS_20261115.md) records the edge-padding issue. Continuation height and wavelet scale describe filter settings and carry units of metres.

## Adaptive candidates

New geophysical plans compare worming at thresholds 0.50, 0.65 and 0.35 with maximum normalization. The plan records the native cell size and minimum output length. Worming uses its own internal linking settings. The [parameter reference](parameters.md) describes the effect of optional gap filling.

## Evidence

The historical campaign used 3,000 independent 128 × 128 Harmonica scenes, three TEED seeds and validation-only parameter selection. Its real-data assessment measured concordance with mapped structures, detection density and axial orientation. The three Australian regions share the Geoscience Australia compilation. See the [historical validation](VALIDATION_1_3_0.md) and [frozen protocol](research/PROTOCOLO_BANCOS_MEJORA_20261115.md). The [1.5.1 evaluation](VALIDATION_1_5_1.md) measures false positives, stability and mapped-fault concordance for worming, THDR and wavelets with both normalizations. Gap filling and anisotropy have software checks. The neural route remains experimental.
