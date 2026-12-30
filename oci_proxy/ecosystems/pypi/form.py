"""Reads upload forms. The only module that knows the python-multipart library."""

from dataclasses import dataclass, field

from python_multipart.multipart import Field, File, FormParser, parse_options_header

from oci_proxy.core.errors import InvalidUpload


@dataclass
class UploadForm:
    """The fields of the form, and its file."""

    fields: dict[str, str] = field(default_factory=dict)
    filename: str = ""
    content: bytes | None = None


def parse_form(content_type: str, body: bytes) -> UploadForm:
    """Parse a multipart form with one file, named "content"."""
    kind, options = parse_options_header(content_type)
    if kind != b"multipart/form-data" or b"boundary" not in options:
        raise InvalidUpload("the request body must be a multipart form")
    form = UploadForm()

    def on_field(item: Field) -> None:
        name = (item.field_name or b"").decode()
        form.fields[name] = (item.value or b"").decode()

    def on_file(item: File) -> None:
        if item.field_name != b"content":
            return  # Such as "gpg_signature".
        if form.content is not None:
            raise InvalidUpload("exactly one file is expected")
        form.filename = (item.file_name or b"").decode()
        item.file_object.seek(0)
        form.content = item.file_object.read()

    # The body is already in memory: never write it to disk, which may be read-only.
    config = {"MAX_MEMORY_FILE_SIZE": len(body) + 1}
    try:
        parser = FormParser(
            "multipart/form-data", on_field, on_file, boundary=options[b"boundary"], config=config
        )
        parser.write(body)
        parser.finalize()
    except ValueError as error:
        raise InvalidUpload("the request body is not a valid form") from error
    return form
