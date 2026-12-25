# MIRAGE para QGIS 1.5.1

[English](README.md) · **Español**

MIRAGE extrae lineamientos de rásteres para revisarlos junto con capas de referencia.

## Instalación

1. **Complementos → Administrar e instalar complementos → Instalar a partir de ZIP** instala el archivo completo del complemento.
2. **Ráster → MIRAGE** abre el panel.
3. El panel ofrece instalar las bibliotecas de imagen que falten. La instalación requiere conexión a internet y pip en el entorno Python de QGIS. El destino es un directorio por versión de Python dentro del perfil activo de QGIS o el directorio indicado por MIRAGE_QGIS_DEPENDENCIES.

El complemento declara compatibilidad con QGIS 3.40–4.99. Usa GDAL, NumPy, SciPy, Shapely y pyproj de QGIS. El instalador solicita scikit-image ≥0.25 y <0.27. Solo el método wavelets requiere PyWavelets ≥1.6 y <2.

## Flujo del panel

1. **Input**. La selección de un ráster GDAL local, su tipo declarado y el objetivo determinan el flujo disponible. Los datos magnéticos o gravimétricos con objetivo de continuidad o detalle usan geofísica calibrada. El objetivo de preservar geometría usa el flujo geométrico.
2. **Parameters**. La extracción calibrada ofrece worming, THDR, wavelets y anisotropía. La configuración inicial es worming con umbral 0,50 y normalización maximum. Los umbrales son relativos a cada malla: el ruido también produce líneas y, con maximum, recortar la malla puede cambiarlas. Percentile conserva contactos más débiles y añade más líneas falsas. La longitud mínima inicial equivale a cuatro celdas del ráster y se muestra en metros. Anisotropía prescinde de la longitud de línea, el umbral de cresta y la normalización de respuesta. El relleno de huecos es opcional y admite hasta un 10 % de celdas vacías de forma predeterminada. Los controles avanzados incluyen el límite de píxeles del ráster completo y el acceso a los parámetros numéricos heredados.
3. **Compare and choose**. El centro del mapa define la ventana de revisión, de hasta 256 píxeles nativos por lado. El panel muestra las tres candidatas en pestañas. El terreno y las demás candidatas de escala física requieren una selección antes de extraer. Worming calibrado con normalización maximum puede comparar los umbrales 0,50 (balanced), 0,65 (conservative) y 0,35 (detail) en la misma ventana nativa. Al seleccionar una candidata, sus parámetros se aplican a la extracción completa. Los demás ajustes calibrados y los parámetros numéricos heredados se pueden ejecutar directamente. Las vistas previas calibradas procesan la malla completa y coinciden con la extracción; las demás procesan el recorte, cuyos bordes pueden afectarlas.
4. **Output**. El panel propone una carpeta sin usar junto al ráster local o al proyecto guardado. Admite una carpeta nueva o vacía y conserva los resultados previos. Al terminar, carga las líneas y ofrece abrir la carpeta o el informe. Anisotropía carga el ráster de azimut y coherencia y escribe capas de líneas vacías.

Las vistas previas adaptativas requieren píxeles cuadrados y ortogonales y un CRS proyectado en metros. La geofísica también requiere una malla orientada al norte. Las verificaciones de entrada señalan problemas de malla, huecos y tamaño antes de extraer. El relleno toma los valores de las celdas válidas más cercanas y puede cambiar las respuestas próximas. La geometría de las líneas excluye los huecos originales y las bandas de anisotropía conservan NoData en ellos.

### Procesos

La caja de herramientas de Procesos ofrece **Extract raster signatures** (mirage:extract_signatures), **mirage:recommend_parameters** y **mirage:preview_candidates**. La vista previa acepta CENTER en el CRS de origen y un lado de ventana de 32 a 512 píxeles nativos (WINDOW_PIXELS, 256 por defecto). La extracción calibrada directa de líneas en Procesos ofrece GP_MIN_LENGTH_M. Queda sin valor de forma predeterminada; el panel parte de cuatro celdas del ráster. Una selección guardada se puede ejecutar con RECIPE en Procesos o --recipe en el CLI. La receta registra la ruta, el tamaño y la fecha de modificación del ráster. Las recetas geofísicas guardadas como mirage-adaptive-1 siguen usando legacy-v120. Los nuevos planes geofísicos usan mirage-adaptive-2.

## Código y licencia

El ZIP de desarrollo incluye el núcleo compartido y su manifiesto de empaquetado. Los nuevos parámetros tienen comprobaciones de software. Jordan Zavaleta, [GisGeo Dev](https://gisgeo.dev). [Repositorio](https://github.com/jordan-zav/MIRAGE) · [GPL-3.0-or-later](https://github.com/jordan-zav/MIRAGE/blob/main/LICENSE.txt).
