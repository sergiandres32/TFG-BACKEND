# Cambios de desarrollo

## Propuesta de integración SOFIA

- El worker conserva la versión y un inventario mínimo de tests por evaluación para que una reimportación no altere los resultados históricos devueltos por la API.
- Los runs sin metadatos históricos devuelven versión y totales desconocidos como `null` y no muestran detalles si no se conoce la visibilidad del test.
- Ejecutar `python3 dev-tools/test_sofia_result_version.py` con las dependencias de API, `httpx<0.28` y GCC. La prueba usa SQLite temporal y ejecución local de prueba.
- Quedan pendientes la validación con PostgreSQL, paneles, HTTPS, SOFIA y concurrencia entre importaciones y evaluaciones.