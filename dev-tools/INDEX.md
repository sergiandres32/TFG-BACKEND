# Índice de pruebas de desarrollo

- `test_sofia_result_version.py`: verifica versión, hash, resumen, errores de compilación y privacidad de resultados históricos. Requiere dependencias de API, `httpx<0.28` y GCC; se ejecuta con `python3 dev-tools/test_sofia_result_version.py` y usa SQLite temporal.
- `test_worker_docker_sandbox.py`: comprueba C, ZIP, límite de memoria y limpieza de contenedores mediante Docker; consulta las instrucciones del script antes de ejecutarlo.