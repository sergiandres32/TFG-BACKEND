# Cambios de desarrollo

## Propuesta de integración SOFIA

- El worker conserva la versión y un inventario mínimo de tests por evaluación para que una reimportación no altere los resultados históricos devueltos por la API.
- Los runs sin metadatos históricos devuelven versión y totales desconocidos como `null` y no muestran detalles si no se conoce la visibilidad del test.
- Ejecutar `python3 dev-tools/test_sofia_result_version.py` con las dependencias de API, `httpx<0.28` y GCC. La prueba usa SQLite temporal y ejecución local de prueba.
- Con PostgreSQL temporal se han comprobado una importación concurrente durante la lectura y reintentos simultáneos de entrega idénticos o conflictivos. Los conflictos devuelven `409`.
- En PostgreSQL temporal se ha comprobado el uso único concurrente de nonce y códigos LTI. En Docker, un programa de prueba no pudo abrir la memoria ni la salida del proceso juez a través de `/proc/1`.
- Quedan pendientes la integración con SOFIA real, los paneles y HTTPS, además de ampliar las pruebas de carga y seguridad.