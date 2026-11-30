# Jutge Runtime Release for Professor

## Ports

The normal development stack keeps the ngrok-compatible host ports `8000`, `8501`, `8502` and `8503`. The professor release uses `.env.professor` to publish the same services on `18000`, `18501`, `18502` and `18503` without editing the Compose file. PostgreSQL stays on the internal Compose network; the sample maps it to a random loopback-only port for optional local administration, avoiding conflicts with existing host databases.

## Start the release

1. Copy `release/professor.env.example` to `.env.professor`.
2. Set `YOUR_HOST` to a hostname reachable from Atenea and configure LTI consumer credentials through the deployment environment.
3. Build and start the stack with `make stack-up-professor`.
4. Check the API at `http://YOUR_HOST:18000/docs`; the teacher and student panels use ports `18501` and `18502`.

Do not place production LTI secrets in the example file or commit the local `.env.professor`.

## Submission isolation

The API persists a job and the worker launches a separate, disposable Docker container for that job. The execution container has a read-only root filesystem, a bounded executable `/tmp`, no network, dropped Linux capabilities, no-new-privileges, a PID limit, and configurable memory/CPU quotas. Submission contents are sent to the runner through a length-framed stdin payload; the execution container receives no host bind mounts or Docker socket. A Docker launch failure fails the job instead of falling back to local execution.

Default quotas are 512 MiB RAM, one CPU and 64 processes. They can be changed in `.env.professor` if the course workload requires different limits.

## Verify the sandbox

After the image is built, run the integration test inside the worker container:

```bash
docker-compose -f docker-compose-api.yml exec worker python3 dev-tools/test_worker_docker_sandbox.py
```

The test checks ordinary C execution, exercise/test arguments, a ZIP/Makefile project with a teacher fixture overriding a project file, an intentional memory-limit hit, and a successful job after that hit. It uses a temporary SQLite database and leaves the application database unchanged.

## Release packaging and synchronization

`release/build_release_dir.sh v0.6.3-demo-sandbox6` refuses to overwrite an existing release directory and copies only paths from the runtime manifest. The publisher preserves destination-only files and refuses a dirty target by default. It can update files named in the release, but it does not delete files absent from the package. Do not use `--allow-dirty` for the professor repository.