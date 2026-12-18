# Phase 5: Docker image

Phase 5 adds no models, permissions, services, or pages, so its low-level documentation is this one file. It is implemented, so it keeps only a map; the details live in the code and its comments. Tool choices are in [Docker image](../../architecture.md#docker-image-phase-5); the phase scope is in [Implementation phases](../../phases.md#phase-5-docker-image); how to run it is in the "Run in Docker" section of the [README](../../../README.md#run-in-docker).

| Part | Where |
|---|---|
| Image: `python:3.13-slim`, `collectstatic` at build with placeholder settings, a user without root rights | [Dockerfile](../../../Dockerfile) |
| Start command: `migrate` in the foreground, the outbox loop every 5 minutes in the background, then `exec gunicorn` | [Dockerfile](../../../Dockerfile) (`CMD`) |
| What stays out of the image: `.env`, `.venv`, `.git`, local Claude Code files, caches, `docs` | [.dockerignore](../../../.dockerignore) |
| The `app` service under the profile `app`: service addresses, `DEBUG=false`, port `127.0.0.1:8000` | [compose.yaml](../../../compose.yaml) |
| WhiteNoise middleware and `STATIC_ROOT` | [config/settings.py](../../../config/settings.py) |
| Presigned URLs signed for `S3_PUBLIC_URL` | `PublicUrlS3Storage` in [comments/storage.py](../../../comments/storage.py), tests in [comments/tests/test_storage.py](../../../comments/tests/test_storage.py) |

The image, the start command, and WhiteNoise are checked by hand in the running containers: in step 5.1, and from a clean clone in the acceptance step 5.2 ([learning note](../../learning/en/steps/5.2-phase-5-acceptance.md)).
