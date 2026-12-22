import tempfile
import unittest
from pathlib import Path
from urllib.request import urlopen

from reelskit.motion.server import serve
from support import touch


class ServerTests(unittest.TestCase):
    def test_project_files_and_runtime_are_served(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        touch(root / "page.html", b"film")
        base = self.enterContext(serve(root))
        with urlopen(f"{base}/page.html") as page:
            self.assertEqual(page.read(), b"film")
        with urlopen(f"{base}/@reelskit/motion.js") as script:
            self.assertEqual(script.headers["Content-Type"], "text/javascript")


if __name__ == "__main__":
    unittest.main()
