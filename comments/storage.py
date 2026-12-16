"""Presigned URLs for attachments; rules are in docs/architecture.md#file-storage-phase-2."""

from django.core.files.storage import default_storage
from django.utils.http import content_disposition_header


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
