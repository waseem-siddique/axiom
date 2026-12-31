import unittest

from sqlalchemy.engine import make_url

from app.core.config import Settings


class DatabaseURLTests(unittest.TestCase):
    def test_provider_urls_use_psycopg_3_and_keep_connection_options(self):
        rest = "user:p%40ss@db.example.test:5432/axiom?sslmode=require&channel_binding=require"
        for scheme in ("postgresql", "postgres"):
            with self.subTest(scheme=scheme):
                url = Settings(database_url=f"{scheme}://{rest}").database_url
                self.assertEqual(url, f"postgresql+psycopg://{rest}")
                self.assertEqual(make_url(url).get_driver_name(), "psycopg")

    def test_explicit_drivers_and_other_databases_are_unchanged(self):
        for url in ("postgresql+psycopg://localhost/axiom", "sqlite:///:memory:"):
            with self.subTest(url=url):
                self.assertEqual(Settings(database_url=url).database_url, url)
