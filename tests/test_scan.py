import os
import shutil
import subprocess
import tempfile
import unittest

from sqltk.scan import scan


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        with open(os.path.join(self.root, "schema.sql"), "w") as f:
            f.write("CREATE TABLE e (id bigserial PRIMARY KEY, payload jsonb);\n"
                    "CREATE INDEX e_gin ON e USING gin (payload jsonb_path_ops);\n")
        with open(os.path.join(self.root, "CLAUDE.md"), "w") as f:
            f.write("notes\n")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_patterns_found_with_line_numbers(self):
        found = {(h["pattern"], h["line"]) for h in scan(self.root)["db_patterns"]}
        self.assertIn(("jsonb", 1), found)
        self.assertIn(("gin", 2), found)

    def test_ai_file_signal(self):
        signals = scan(self.root)["ai_signals"]
        self.assertTrue(any(h["tool"] == "Claude Code" and h["file"] == "CLAUDE.md" for h in signals))

    def test_single_file_path(self):
        report = scan(os.path.join(self.root, "schema.sql"))
        found = {(h["pattern"], h["file"], h["line"]) for h in report["db_patterns"]}
        self.assertIn(("jsonb", "schema.sql", 1), found)
        self.assertEqual(report["ai_signals"], [])

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_commit_trailer_signal(self):
        subprocess.run(["git", "init", "-q", self.root], check=True)
        subprocess.run(["git", "-C", self.root, "add", "."], check=True)
        subprocess.run(["git", "-C", self.root, "-c", "user.name=test", "-c", "user.email=test@example.com",
                        "commit", "-q", "-m", "add schema\n\nCo-authored-by: Claude <noreply@anthropic.com>"],
                       check=True)
        signals = scan(self.root)["ai_signals"]
        self.assertTrue(any(h["kind"] == "commit" and h["tool"] == "Claude Code" for h in signals))


if __name__ == "__main__":
    unittest.main()


class RedactionTests(unittest.TestCase):
    def test_password_value_is_not_printed(self):
        from sqltk.redact import redact, contains_secret
        line = "DB_PASSWORD = hunter2-very-secret"
        self.assertNotIn("hunter2", redact(line))
        self.assertTrue(contains_secret(line))

    def test_connection_string_password_is_redacted(self):
        from sqltk.redact import redact
        self.assertNotIn("hunter2", redact("postgresql://app:hunter2@db:5432/appdb"))

    def test_scan_output_is_redacted(self):
        root = tempfile.mkdtemp()
        try:
            with open(os.path.join(root, "config.py"), "w") as f:
                f.write("DB_PASSWORD = 'hunter2'\npayload = jsonb_thing  # jsonb here\n")
            report = scan(root)
            self.assertTrue(any(h["pattern"] == "jsonb" for h in report["db_patterns"]))
            self.assertNotIn("hunter2", repr(report))
        finally:
            shutil.rmtree(root, ignore_errors=True)
