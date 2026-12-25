# Publicación de mirage-geo

Esta referencia describe el flujo de mantenimiento en el repositorio público jordan-zav/MIRAGE. La distribución es mirage-geo y el paquete importable es mirage. El repositorio privado mirage-dev no publica paquetes mediante este flujo.

1. El responsable de publicación revisa la versión del proyecto, la metadata del complemento y los artefactos de la versión. La etiqueta pública utiliza el prefijo v seguido del número de versión.
2. La publicación usa el entorno pypi de GitHub y un Trusted Publisher de PyPI para el proyecto mirage-geo. El editor autorizado vincula la cuenta jordan-zav, el repositorio MIRAGE, el archivo publish.yml y el entorno pypi.
3. Un push de una etiqueta v* activa el workflow. La compilación exige que la etiqueta, la versión importada, pyproject.toml y la metadata de QGIS coincidan. El flujo ejecuta Ruff, pytest, la compilación, la validación estricta de Twine y la inspección de las distribuciones.
4. El job de publicación descarga los mismos wheel y sdist de la compilación y los envía a PyPI con OIDC. Solo ese job recibe id-token: write.
5. El ZIP de QGIS y sus hashes se publican como artefactos separados. El catálogo de complementos de QGIS y el archivo de Zenodo tienen sus propios trámites. La verificación posterior comprueba los artefactos efectivos y conserva la identidad de la etiqueta publicada.

El workflow actual se define en [.github/workflows/publish.yml](../.github/workflows/publish.yml). [Guía de PyPA](https://packaging.python.org/en/latest/guides/publishing-package-distribution-releases-using-github-actions-ci-cd-workflows/) · [Configuración del publicador en PyPI](https://docs.pypi.org/trusted-publishers/adding-a-publisher/).
