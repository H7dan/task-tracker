"""Presigned URLs for attachments; rules are in docs/architecture.md#file-storage-phase-2."""

from django.core.files.storage import default_storage
from django.utils.http import content_disposition_header
from storages.backends.s3 import S3Storage


class PublicUrlS3Storage(S3Storage):
    """S3 storage whose presigned URLs point at public_url, the address browsers reach.

    Inside Docker the application reaches storage by a name browsers do not know, and the
    address is part of the signature, so URLs are signed for public_url when it is set.
    """

    def __init__(self, public_url="", **options):
        super().__init__(**options)
        # Signing needs no request, so this second storage never connects to public_url.
        self._signer = S3Storage(**{**options, "endpoint_url": public_url}) if public_url else None

    def url(self, name, *args, **kwargs):
        if self._signer is None:
            return super().url(name, *args, **kwargs)
        return self._signer.url(name, *args, **kwargs)


def attachment_url(attachment):
    """A presigned URL that expires after S3_QUERYSTRING_EXPIRE seconds.

    Not a permission check: the view checks membership and removal first. The response
    type is the type confirmed on upload; images and PDF open in the browser, other files
    download under their original name.
    """
    mime_type = attachment.mime_type
    inline = mime_type.startswith("image/") or mime_type == "application/pdf"
    disposition = content_disposition_header(not inline, attachment.original_filename)
    return default_storage.url(
        attachment.storage_key,
        parameters={"ResponseContentType": mime_type, "ResponseContentDisposition": disposition},
    )
