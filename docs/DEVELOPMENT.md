# Cambios de desarrollo

## Release v0.6.4

- Actualizada la guía de profesora con los puertos históricos 18xxx, precauciones para conservar el volumen y la contraseña de PostgreSQL, configuración LTI/SOFIA y validaciones antes de usar CRAAX. El README advierte de que el reset de base es destructivo y de que ngrok no es obligatorio.
- El manifiesto de runtime incluye los paneles, `lti_sso.py`, ejemplos de configuración, pruebas y documentación del código fusionado. Los scripts de empaquetado se incluyen en el repositorio de distribución y no sobrescriben versiones existentes.
- El perfil de profesora utiliza la imagen local `jutge-runtime:v0.6.4`. El despliegue existente debe revisarse antes de actualizar la contraseña PostgreSQL de un volumen previo.
- Se retiran del Makefile los objetivos de publicación que dependían de un script ausente; la etiqueta se publica desde el repositorio Git de distribución.

## Propuesta de integración SOFIA

- El worker conserva la versión y un inventario mínimo de tests por evaluación para que una reimportación no altere los resultados históricos devueltos por la API.
- Los runs sin metadatos históricos devuelven versión y totales desconocidos como `null` y no muestran detalles si no se conoce la visibilidad del test.
- Ejecutar `python3 dev-tools/test_sofia_result_version.py` con las dependencias de API, `httpx<0.28` y GCC. La prueba usa SQLite temporal y ejecución local de prueba.
- Con PostgreSQL temporal se han comprobado una importación concurrente durante la lectura y reintentos simultáneos de entrega idénticos o conflictivos. Los conflictos devuelven `409`.
- En PostgreSQL temporal se ha comprobado el uso único concurrente de nonce y códigos LTI. En Docker, un programa de prueba no pudo abrir la memoria ni la salida del proceso juez a través de `/proc/1`.
- Quedan pendientes la integración con SOFIA real, los paneles y HTTPS, además de ampliar las pruebas de carga y seguridad.