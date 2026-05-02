from app.utils import config


def validate_disk_image_upload(filename: str | None, content_type: str | None) -> str | None:
    if not filename:
        return "A disk image filename is required."

    lowered = filename.lower()
    if not any(lowered.endswith(extension) for extension in config.ALLOWED_DISK_EXTENSIONS):
        return (
            "Unsupported disk image format. Supported raw image extensions are: "
            + ", ".join(sorted(config.ALLOWED_DISK_EXTENSIONS))
        )

    if content_type and content_type not in {"application/octet-stream", "application/x-raw-disk-image"}:
        return f"Unsupported content type '{content_type}'."

    return None
