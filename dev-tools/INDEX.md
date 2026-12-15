# Índice de pruebas de desarrollo

- `test_release_package.py`: verifica archivos esenciales y ausencia de configuraciones locales con secretos; se ejecuta con `python3 dev-tools/test_release_package.py /ruta/al/paquete`.
- `test_sofia_result_version.py`: verifica versión, hash, resumen, errores de compilación y privacidad de resultados históricos. Requiere dependencias de API, `httpx<0.28` y GCC; se ejecuta con `python3 dev-tools/test_sofia_result_version.py` y usa SQLite temporal.
- `test_worker_docker_sandbox.py`: comprueba C, ZIP, límite de memoria y limpieza de contenedores mediante Docker; consulta las instrucciones del script antes de ejecutarlo.
- `test_sofia_snapshot_consistency.py`: comprueba con SQLite que ejercicio y tests se obtienen mediante una única consulta.
- `test_sofia_snapshot_postgres.py` y `test_sofia_idempotency_postgres.py`: prueban importación y reintentos concurrentes; requieren `JUTGE_TEST_DATABASE_URL` apuntando a una base PostgreSQL desechable llamada `jutge_sofia_test`. La segunda requiere además `httpx<0.28`.
- `test_sofia_lti_security_postgres.py`: comprueba uso único concurrente de nonce y códigos LTI en una base PostgreSQL desechable `jutge_sofia_test`.