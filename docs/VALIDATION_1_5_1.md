# Evaluation record — 1.5.1

## Scope

This evaluation covers worming, THDR and wavelets at threshold 0.50 with maximum and percentile normalization. The protocol, criteria and regions were fixed before any result was seen. An automated evaluator that received only the source code and the protocol ran it, and the main worming figures were then recomputed with separate code. Geological and archaeological modes, anisotropy and the neural route were not evaluated.

No configuration passes all three tests.

| Configuration | False positives | Stability | Mapped faults |
| --- | --- | --- | --- |
| Worming, maximum (default) | Fail | Fail | Fail |
| Worming, percentile | Fail | Pass | Pass |
| THDR, maximum | Fail | Fail | Fail |
| THDR, percentile | Fail | Fail | Pass |
| Wavelets, maximum | Fail | Fail | Fail |
| Wavelets, percentile | Fail | Fail | Pass |

## False positives

Unstructured 256 × 256 grids (white noise, three power-law fields and a noisy plane, 30 seeds each) were compared with scenes of one to four known contacts and dykes. The criterion required a line density on every unstructured class of at most 10% of the density on the scenes at signal-to-noise ratio 10, and a median precision of at least 0.80. All configurations fail the density criterion. Densities are line length per cell.

| Configuration | White noise density | Known-scene density limit | Precision, SNR 10 | Recall, SNR 10 |
| --- | ---: | ---: | ---: | ---: |
| Worming, maximum | 0.0406 | 0.0015 | 0.997 | 0.645 |
| Worming, percentile | 0.2924 | 0.0021 | 0.885 | 0.852 |

A threshold relative to the grid always has a reference response, even in pure noise, so this criterion is demanding by construction. THDR with maximum returns a median of zero lines on white noise and fails on the power-law fields.

## Stability

The test used the central 512 × 512 cells of eight regions. The score is a length-based F1 between the original and perturbed lines, within two cells and 15 degrees. Values are medians.

| Perturbation | Required | Worming, maximum | Worming, percentile |
| --- | ---: | ---: | ---: |
| Rotation by 90 degrees | 0.95 | 0.992 | 0.984 |
| Noise, 1% of standard deviation | 0.80 | 0.998 | 0.988 |
| Corrugation, 2% | 0.80 | 0.998 | 0.986 |
| Crop to the central half | 0.80 | 0.431 | 0.807 |
| Noise, 5% | 0.60 | 0.990 | 0.947 |
| Rotation by 30 degrees | 0.60 | 0.873 | 0.876 |
| Doubled cell size | 0.60 | 0.802 | 0.805 |
| Corrugation, 5% | 0.60 | 0.993 | 0.966 |

Corrugation assumes east–west flight lines because the compilation does not record their direction.

## Concordance with mapped faults

Eight one-degree Australian regions absent from the 1.3.0 validation were used: Kalgoorlie, Arunta, Musgrave, Capricorn, Halls Creek, Georgetown, Lachlan and Tennant Creek. Tennant Creek, the first listed reserve, replaced Gawler, which has no mapped faults in the source. The data are the Magmap2019 reduced-to-pole compilation and the 1:1,000,000 surface geology faults of Geoscience Australia. The statistic is the share of detected length within 500 m of a fault, against 999 toroidal shifts of at least 5 km, with Holm correction over six configurations.

| Configuration | Observed % | Chance % | Excess pp | Holm p | Positive regions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Worming, maximum | 9.67 | 9.46 | 0.21 | 1.000 | 3/8 |
| Worming, percentile | 16.45 | 9.45 | 7.00 | 0.006 | 7/8 |
| THDR, maximum | 5.43 | 9.46 | -4.04 | 1.000 | 2/8 |
| THDR, percentile | 16.48 | 9.45 | 7.03 | 0.006 | 7/8 |
| Wavelets, maximum | 7.16 | 9.50 | -2.34 | 1.000 | 1/8 |
| Wavelets, percentile | 16.58 | 9.45 | 7.13 | 0.006 | 7/8 |

Limits on the percentile result, from an exploratory check added after the results were known:

- Shifting the worming lines by 3 km still leaves a concordance of 13.3%, against 16.0% unshifted in the same recomputation. More than half of the excess therefore reflects lines and faults being abundant in the same districts.
- Lachlan contributes 23.3 points. Without it the mean excess is 4.7 points, below the required 5.
- About 84% of the detected length lies more than 500 m from a mapped fault.
- The source does not state whether magnetic data contributed to the fault mapping, which could make the comparison partly circular.

## Default

The rule fixed in advance allowed percentile to replace maximum only if it lost at most 0.05 of precision on the known scenes. It lost 0.112, so maximum remains the default.
