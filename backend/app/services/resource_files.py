"""Classroom files live in PostgreSQL alongside their access-controlled metadata."""
from pathlib import Path

from app.models import ClassroomResource


def store_resource(resource: ClassroomResource, data: bytes, extension: str) -> None:
    resource.storage_path = f"db://resources/{resource.id}{extension}"
    resource.file_content = data
    resource.size = len(data)


def read_resource(resource: ClassroomResource) -> bytes | None:
    location = resource.storage_path
    if not location:
        return None
    if location.startswith("db://"):
        return resource.file_content
    # Resources uploaded by earlier local and Docker installations.
    path = Path(location)
    return path.read_bytes() if path.is_file() else None
