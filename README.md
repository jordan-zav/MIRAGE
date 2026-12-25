# MIRAGE 1.5.1

[Español](README.es.md) · [QGIS panel](mirage_qgis/README.md) · [API](docs/API.md) · [Validation](docs/VALIDATION_1_3_0.md)

MIRAGE extracts lineaments from rasters for review in QGIS. The mirage-geo distribution provides the mirage Python package and CLI.

## Installation

The latest published version is 1.4.1. The [GitHub release](https://github.com/jordan-zav/MIRAGE/releases/tag/v1.4.1) provides the QGIS ZIP, and [PyPI](https://pypi.org/project/mirage-geo/1.4.1/) provides the Python distribution. QGIS installs MIRAGE_QGIS_1.4.1.zip through **Plugins → Manage and Install Plugins → Install from ZIP**. The [plugin guide](mirage_qgis/README.md) covers the panel and its dependency installer.

An isolated Python environment can install the published distribution and optional components with:

~~~shell
python -m pip install "mirage-geo[io,wavelets,nn]==1.4.1"
~~~

The **io** extra provides standalone raster and vector I/O, **wavelets** adds PyWavelets and **nn** adds ONNX Runtime CPU. **gui** adds dependencies for the Tk interface. The current source requires Python 3.11 or newer. The examples below use the **1.5.1 checkout**. An isolated development environment can install it from the repository root:

~~~shell
python -m pip install -e ".[dev,io,wavelets,nn]"
python scripts/package_qgis.py --output MIRAGE_QGIS_1.5.1.zip
~~~

## Python example

The default array profile extracts horizontal-gradient ridges with multilevel worming at threshold 0.50 and continuation heights of 0, 2 and 4 cells. The example creates a new GeoPackage. The array grid must be finite, north-up and square, with coordinates and cell sizes in metres.

~~~python
import numpy as np
import mirage

image = np.tile(np.tanh((np.arange(64) - 31) / 3), (64, 1))
result = mirage.extract(image, pixel_size=25)
result.write("new_lineaments.gpkg", "EPSG:32750")
print(mirage.profiles(), mirage.provenance())
~~~

The legacy-array profile selects THDR at 0.20. The separate legacy-v120 profile reproduces the v1.2 file pipeline. See [scientific profiles](docs/SCIENTIFIC_PROFILES.md).

## File extraction from the CLI

The examples use a north-up GeoTIFF with square pixels and a projected CRS in metres. Each run requires a new or empty output directory. The first example extracts calibrated worming, the second uses THDR with percentile normalization and bounded gap filling, and the third uses the historical file profile. The same entry point is available as python -m mirage.

~~~shell
mirage --help
mirage -i input.tif -o new_output --feature-mode "Geophysics Potential Fields"
mirage -i input.tif -o thdr_output --feature-mode "Geophysics Potential Fields" --gp-method thdr --gp-threshold 0.4 --gp-normalization percentile --fill-gaps --max-gap-fraction 0.1
mirage -i input.tif -o legacy_output --feature-mode "Geophysics Potential Fields" --geophysics-profile legacy-v120
~~~

Calibrated file methods are worming, THDR, wavelets and anisotropy. The first three accept a normalized threshold and either maximum or percentile normalization. Maximum uses historical min–max scaling. Percentile divides by the 99.5th percentile before ridge detection and clips only the output strengths to [0, 1]. Anisotropy produces azimuth and coherence bands and empty line layers. Thresholds are relative to each grid, so noise also yields lines, and with maximum normalization cropping the grid can change them. Percentile keeps weaker contacts and adds more false lines. The [1.5.1 evaluation](docs/VALIDATION_1_5_1.md) gives the figures. See [parameters](docs/parameters.md) and [workflow](docs/workflow.md).

## Experimental ONNX example

The array API can use an external ONNX model with float32 NCHW input and one spatial output. Its manifest records the model path, SHA-256, separate permissions for code and weights, and preprocessing. A relative model path resolves beside the manifest. The example requires a real model, its exact digest and applicable licenses. MIRAGE distributes no model weights and inference never downloads them.

~~~json
{
  "path": "my-model.onnx",
  "sha256": "REPLACE_WITH_THE_64_CHARACTER_SHA256",
  "code_license": "MIT",
  "weights_license": "MIT",
  "multiple": 8,
  "input_scale": 255.0,
  "mean": [103.939, 116.779, 123.68],
  "logits": false
}
~~~

The array defined earlier is reused here. See the [API reference](docs/API.md) for the model contract and supported licenses.

~~~python
result = mirage.extract(image, route="neural", method="onnx",
                        model="my-model.json", pixel_size=25, threshold=0.5)
result.write("new_neural_lineaments.gpkg", "EPSG:32750")
~~~

## Evidence and citation

The default geometries match 1.4.1. The additions in 1.5.0 have software checks. The [historical validation](docs/VALIDATION_1_3_0.md) reports synthetic localization and concordance with mapped structures for frozen configurations. The neural route remains experimental.

Jordan Zavaleta, *MIRAGE: reproducible raster lineament extraction*. Cite [published version 1.4.1](https://doi.org/10.5281/zenodo.24620838) or the [concept DOI](https://doi.org/10.5281/zenodo.24269845). [Citation metadata](CITATION.cff) · [Changelog](CHANGELOG.md) · [GPL-3.0-or-later](LICENSE.txt).
