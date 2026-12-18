from unittest.mock import Mock

import pytest

from comments.models import CommentAttachment
from comments.storage import PublicUrlS3Storage, attachment_url


@pytest.fixture
def storage(monkeypatch):
    """InMemoryStorage cannot presign; the S3 storage call is checked instead."""
    mock = Mock(url=Mock(return_value="https://s3.test/signed"))
    monkeypatch.setattr("comments.storage.default_storage", mock)
    return mock


def attachment(name, mime_type):
    return CommentAttachment(
        storage_key="projects/1/tasks/2/key", original_filename=name, mime_type=mime_type
    )


@pytest.mark.parametrize(
    ("name", "mime_type"), [("scan.pdf", "application/pdf"), ("a.png", "image/png")]
)
def test_images_and_pdf_open_in_the_browser(storage, name, mime_type):
    assert attachment_url(attachment(name, mime_type)) == "https://s3.test/signed"

    storage.url.assert_called_once_with(
        "projects/1/tasks/2/key",
        parameters={
            "ResponseContentType": mime_type,
            "ResponseContentDisposition": f'inline; filename="{name}"',
        },
    )


def test_other_files_download_under_their_original_name(storage):
    attachment_url(attachment("Отчёт.docx", "application/msword"))

    parameters = storage.url.call_args.kwargs["parameters"]
    assert parameters["ResponseContentType"] == "application/msword"
    assert parameters["ResponseContentDisposition"] == (
        "attachment; filename*=utf-8''%D0%9E%D1%82%D1%87%D1%91%D1%82.docx"
    )


S3_OPTIONS = {
    "endpoint_url": "http://storage:9000",
    "access_key": "key",
    "secret_key": "secret",
    "bucket_name": "bucket",
    "addressing_style": "path",
    "signature_version": "s3v4",
    "region_name": "us-east-1",
}


def test_urls_are_signed_for_the_public_url_when_it_is_set():
    # Signing is local, so no S3 server is needed.
    storage = PublicUrlS3Storage(public_url="http://localhost:9000", **S3_OPTIONS)

    assert storage.url("a/key").startswith("http://localhost:9000/bucket/a/key?")
    assert storage.endpoint_url == "http://storage:9000"


def test_urls_are_signed_for_the_endpoint_when_the_public_url_is_empty():
    storage = PublicUrlS3Storage(public_url="", **S3_OPTIONS)

    assert storage.url("a/key").startswith("http://storage:9000/bucket/a/key?")
