# Object storage, S3, and django-storages

Uploaded files are not kept in PostgreSQL or on the web server's disk. They go to an object storage server that speaks the S3 protocol. Locally this server is RustFS in Docker Compose; in production it can be any S3-compatible service. The rules are in [File storage](../../../architecture.md#file-storage-phase-2).

## Object storage in five words

- **Bucket** — a named container for files, similar to a top-level folder. The project uses one bucket, `S3_BUCKET`.
- **Key** — the full name of a file inside the bucket, such as `projects/1/tasks/3/<uuid>`. There are no real folders: slashes are just characters in the key.
- **Object** — the file's bytes plus metadata such as its content type.
- **Access key and secret key** — a login and password for programs. Every request is signed with the secret key, so the secret itself is never sent.
- **S3 protocol** — the HTTP API that Amazon S3 introduced. RustFS, MinIO, SeaweedFS, and many cloud services implement it, so one client library works with all of them.

Why not the database or the disk: files are large, PostgreSQL backups would grow with every upload, and a local disk is lost when the server is replaced. Object storage keeps files separate and scales on its own.

## Presigned URLs

The bucket is private: a plain link like `http://localhost:9000/task-tracker/<key>` returns `403 Access Denied`. To let a browser download one file, Django builds a **presigned URL**:

```
http://localhost:9000/task-tracker/<key>?X-Amz-Expires=3600&X-Amz-Signature=c1b1...
```

The signature is computed from the secret key, the file key, the expiry time, and the other query parameters. The storage server recomputes it and serves the file only if it matches and has not expired. Changing any character, such as the file name or the expiry, breaks the signature. Django never sends the file itself: the browser downloads it straight from the storage server.

Parameters such as `ResponseContentDisposition` are part of the signature too. They tell the server which headers to send, for example `attachment; filename=report.pdf` to make the browser download the file under its original name.

### The address is signed too

The host and port the URL points at are part of the signature. Inside Docker the application reaches storage at `http://storage:9000`, a name the browser does not know, and a URL signed for that host cannot simply be rewritten to `localhost:9000`: the server would reject the changed signature. So the URL is signed for the address the browser uses, `S3_PUBLIC_URL`, while uploads use the internal one ([step 5.1](../steps/5.1-docker-image.md)).

## django-storages and boto3

Django has a storage API: `default_storage.save(name, content)`, `.open()`, `.url()`, `.delete()`, `.exists()`. The class behind it is chosen in the `STORAGES` setting. Code that uses the API does not know where files actually live.

- **boto3** is Amazon's Python library for the S3 protocol.
- **django-storages** provides `storages.backends.s3.S3Storage`, a Django storage class that calls boto3.

In [config/settings.py](../../../../config/settings.py):

```python
STORAGES = {
    "default": {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "endpoint_url": os.environ.get("S3_ENDPOINT_URL"),  # where the server is
            "access_key": ...,
            "secret_key": ...,
            "bucket_name": ...,
            "querystring_expire": 3600,  # presigned URL lifetime, seconds
            "addressing_style": "path",  # http://host/<bucket>/<key>
            "signature_version": "s3v4",  # the current signing algorithm
            "region_name": "us-east-1",  # required by the signature, ignored by RustFS
        },
    },
    "staticfiles": {...},  # CSS and JS stay on the local file system
}
```

`addressing_style` matters: Amazon prefers `http://<bucket>.host/<key>`, but a local server on `localhost` cannot route such names, so path style is used.

## InMemoryStorage in tests

Tests must not need a running storage server and must not leave files behind. An autouse fixture in [conftest.py](../../../../conftest.py) replaces the default storage with Django's `InMemoryStorage`, which keeps files in a Python dictionary for the duration of a test. `settings` is the pytest-django fixture that restores the original value after each test, and Django resets `default_storage` when `STORAGES` changes.

The price: `InMemoryStorage` has no signatures, so tests cannot prove that the real server accepts our presigned URLs. That part is checked by hand against RustFS; see the [step 2.1 note](../steps/2.1-file-storage.md).
