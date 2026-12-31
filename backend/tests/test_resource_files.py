import tempfile
import unittest
import uuid
from pathlib import Path

from sqlalchemy import inspect

from app.models import ClassroomResource
from app.services.resource_files import read_resource, store_resource


class ResourceFileTests(unittest.TestCase):
    def test_database_upload_and_syllabus_replacement(self):
        resource = ClassroomResource(id=uuid.uuid4())
        self.assertTrue(inspect(ClassroomResource).attrs.file_content.deferred)
        for data in (b"%PDF-1.4 original", b"%PDF-1.4 slice"):
            store_resource(resource, data, ".pdf")
            self.assertEqual(resource.storage_path, f"db://resources/{resource.id}.pdf")
            self.assertEqual(read_resource(resource), data)
            self.assertEqual(resource.size, len(data))

    def test_legacy_files_missing_files_and_links(self):
        resource = ClassroomResource()
        self.assertIsNone(read_resource(resource))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "lesson.txt"
            path.write_bytes(b"lecture")
            resource.storage_path = str(path)
            self.assertEqual(read_resource(resource), b"lecture")
        self.assertIsNone(read_resource(resource))
