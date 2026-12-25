# MIRAGE 1.5.1

[English](README.md) · [Panel de QGIS](mirage_qgis/README.es.md) · [API](docs/API.md) · [Validación](docs/VALIDATION_1_3_0.md)

MIRAGE extrae lineamientos de rásteres para su revisión en QGIS. La distribución mirage-geo proporciona el paquete Python y el CLI mirage.

## Instalación

La última versión publicada es 1.4.1. La [versión en GitHub](https://github.com/jordan-zav/MIRAGE/releases/tag/v1.4.1) ofrece el ZIP de QGIS y [PyPI](https://pypi.org/project/mirage-geo/1.4.1/) aloja la distribución de Python. QGIS instala MIRAGE_QGIS_1.4.1.zip mediante **Complementos → Administrar e instalar complementos → Instalar a partir de ZIP**. La [guía del complemento](mirage_qgis/README.es.md) describe el panel y su instalador de dependencias.

Un entorno aislado de Python puede instalar la distribución publicada y los componentes opcionales mediante:

~~~shell
python -m pip install "mirage-geo[io,wavelets,nn]==1.4.1"
~~~

El extra **io** permite leer y escribir datos ráster y vectoriales fuera de QGIS, **wavelets** añade PyWavelets y **nn** añade ONNX Runtime para CPU. **gui** incorpora las dependencias de la interfaz Tk. El código actual requiere Python 3.11 o posterior. Los ejemplos siguientes usan **el código fuente de 1.5.1**. Un entorno aislado de desarrollo puede instalarlo desde la raíz del repositorio:

~~~shell
python -m pip install -e ".[dev,io,wavelets,nn]"
python scripts/package_qgis.py --output MIRAGE_QGIS_1.5.1.zip
~~~

## Ejemplo de Python

El perfil predeterminado para matrices extrae crestas del gradiente horizontal por worming multinivel con umbral 0,50 y alturas de continuación de 0, 2 y 4 celdas. El ejemplo crea un GeoPackage nuevo. La malla debe tener valores finitos, orientación norte arriba y celdas cuadradas, con coordenadas y tamaño de celda en metros.

~~~python
import numpy as np
import mirage

image = np.tile(np.tanh((np.arange(64) - 31) / 3), (64, 1))
result = mirage.extract(image, pixel_size=25)
result.write("new_lineaments.gpkg", "EPSG:32750")
print(mirage.profiles(), mirage.provenance())
~~~

El perfil legacy-array selecciona THDR con umbral 0,20. El perfil legacy-v120 reproduce el flujo de archivos de la versión 1.2. Véanse los [perfiles científicos](docs/SCIENTIFIC_PROFILES.md).

## Extracción de archivos por CLI

Los ejemplos usan un GeoTIFF orientado al norte con píxeles cuadrados y un CRS proyectado en metros. Cada ejecución requiere una carpeta de salida nueva o vacía. El primer ejemplo aplica worming calibrado, el segundo usa THDR con normalización por percentil y relleno acotado de huecos, y el tercero usa el perfil histórico de archivos. El mismo comando está disponible mediante python -m mirage.

~~~shell
mirage --help
mirage -i input.tif -o new_output --feature-mode "Geophysics Potential Fields"
mirage -i input.tif -o thdr_output --feature-mode "Geophysics Potential Fields" --gp-method thdr --gp-threshold 0.4 --gp-normalization percentile --fill-gaps --max-gap-fraction 0.1
mirage -i input.tif -o legacy_output --feature-mode "Geophysics Potential Fields" --geophysics-profile legacy-v120
~~~

Los métodos calibrados de archivos son worming, THDR, wavelets y anisotropía. Los tres primeros aceptan un umbral normalizado y normalización maximum o percentile. Maximum conserva la normalización histórica por mínimo y máximo. Percentile divide por el percentil 99,5 antes de detectar crestas y recorta solo las intensidades de salida a [0, 1]. Anisotropía genera bandas de azimut y coherencia y capas de líneas vacías. Los umbrales son relativos a cada malla: el ruido también produce líneas y, con maximum, recortar la malla puede cambiarlas. Percentile conserva contactos más débiles y añade más líneas falsas. La [evaluación de 1.5.1](docs/VALIDATION_1_5_1.md) recoge las cifras. Véanse los [parámetros](docs/parameters.md) y el [flujo de trabajo](docs/workflow.md).

## Ejemplo experimental con ONNX

La API de matrices admite un modelo ONNX externo con entrada float32 NCHW y una salida espacial. El manifiesto registra la ruta del modelo, el SHA-256, los permisos separados para el código y los pesos, y el preprocesamiento. La ruta relativa al modelo se resuelve junto al manifiesto. El ejemplo requiere un modelo real, su hash exacto y las licencias aplicables. MIRAGE no distribuye pesos de modelos ni los descarga durante la inferencia.

~~~json
{
  "path": "my-model.onnx",
  "sha256": "SUSTITUIR_POR_EL_SHA256_DE_64_CARACTERES",
  "code_license": "MIT",
  "weights_license": "MIT",
  "multiple": 8,
  "input_scale": 255.0,
  "mean": [103.939, 116.779, 123.68],
  "logits": false
}
~~~

El ejemplo reutiliza la matriz anterior. La [referencia de la API](docs/API.md) detalla el contrato del modelo y las licencias admitidas.

~~~python
result = mirage.extract(image, route="neural", method="onnx",
                        model="my-model.json", pixel_size=25, threshold=0.5)
result.write("new_neural_lineaments.gpkg", "EPSG:32750")
~~~

## Evidencia y cita

Las geometrías predeterminadas coinciden con 1.4.1. Las incorporaciones de 1.5.0 tienen comprobaciones de software. La [validación histórica](docs/VALIDATION_1_3_0.md) informa sobre la localización sintética y la concordancia con estructuras cartografiadas para configuraciones fijas. La ruta neuronal sigue siendo experimental.

Jordan Zavaleta, *MIRAGE: reproducible raster lineament extraction*. La cita puede identificar la [versión publicada 1.4.1](https://doi.org/10.5281/zenodo.24620838) o el [DOI de concepto](https://doi.org/10.5281/zenodo.24269845). [Metadatos de cita](CITATION.cff) · [Cambios](CHANGELOG.md) · [GPL-3.0-or-later](LICENSE.txt).
