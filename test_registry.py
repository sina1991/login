from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("registry.py")


class CatalogTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "projects.sqlite3"

    def invoke(self, *args, expected=0):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--db", str(self.db), *args],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, expected, result.stderr)
        return result.stdout

    def test_concurrent_initialization_and_registration(self):
        def install(_):
            self.invoke("init")
            self.invoke("register", "hybrid", "داشبورد", "https://hybrid.example.com")

        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(install, range(16)))
        self.assertEqual(len(json.loads(self.invoke("list"))), 1)

    def test_conflict_and_removal_preserve_other_projects(self):
        self.invoke("init")
        self.invoke("register", "hybrid", "Hybrid", "https://hybrid.example.com")
        self.invoke("register", "hpr", "HPR", "https://hpr.example.com")
        self.invoke("register", "hpr", "HPR", "https://other.example.com", expected=1)
        self.assertEqual(json.loads(self.invoke("list"))[0]["url"], "https://hpr.example.com")
        self.invoke("remove", "hpr")
        self.invoke("remove", "hpr")
        self.assertEqual([p["project_id"] for p in json.loads(self.invoke("list"))], ["hybrid"])

    def test_missing_and_incompatible_state(self):
        self.invoke("list", expected=1)
        self.assertFalse(self.db.exists())
        with sqlite3.connect(self.db) as connection:
            connection.execute("PRAGMA user_version = 99")
        before = self.db.read_bytes()
        self.invoke("init", expected=1)
        self.assertEqual(self.db.read_bytes(), before)
