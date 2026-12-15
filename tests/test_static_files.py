import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
with patch.dict(os.environ, {"DEEPSEEK_API_KEY": ""}):
    import server


class StaticFilesTests(unittest.TestCase):
    def setUp(self):
        self.client = server.app.test_client()

    def test_frontend_entry_and_assets_remain_available(self):
        for path in ("/", "/index.html", "/js/arena.js", "/css/styles-premium.css", "/data/ai_messages.json"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                response.close()

    def test_repository_files_are_never_served(self):
        for path in ("/server.py", "/arena_protocol.py", "/requirements.txt", "/.env", "/.env.example",
                     "/.git", "/.venv/pyvenv.cfg", "/tests/test_static_files.py", "/data/battles.json",
                     "/js/../server.py", "/js/%2e%2e/server.py", "/js/%2e%2e%5cserver.py"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)


if __name__ == "__main__":
    unittest.main()
