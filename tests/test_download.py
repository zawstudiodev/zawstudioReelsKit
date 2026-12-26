import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelskit import download
from reelskit.download import DownloadError
from stand_in_server import Answer, stand_in


class DownloadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / "new folder"
        self.server = self.enterContext(stand_in())
        self.target = self.folder / "żółw.ttf"

    def refused(self, path: str, limit: int = 100) -> DownloadError:
        """Check that a file is refused and that nothing of it stays on the disk."""
        with self.assertRaises(DownloadError) as caught:
            download.save(f"{self.server.address}{path}", self.target, limit)
        self.assertEqual(list(self.folder.iterdir()), [])
        return caught.exception

    def test_file_is_saved_whole_and_replaces_an_older_one(self) -> None:
        content = bytes(range(256)) * 1024
        self.server.answers["/font"] = content
        for _ in range(2):
            download.save(f"{self.server.address}/font", self.target, len(content))
            self.assertEqual(self.target.read_bytes(), content)
        self.assertEqual(list(self.folder.iterdir()), [self.target])
        self.assertEqual(download.read(f"{self.server.address}/font"), content)

    def test_request_names_the_kit_and_carries_own_headers(self) -> None:
        self.server.answers["/list"] = b"{}"
        download.read(f"{self.server.address}/list", headers={"Authorization": "stand-in"})
        headers = self.server.requests[0][1]
        self.assertEqual((headers["User-Agent"], headers["Authorization"]), ("zawstudioReelsKit", "stand-in"))

    def test_token_is_not_given_to_another_host(self) -> None:
        with stand_in() as other:
            other.answers["/file"] = self.server.answers["/file"] = b"content"
            for host, expected in ((other, None), (self.server, "stand-in")):
                self.server.answers["/start"] = Answer(status=302, headers={"Location": f"{host.address}/file"})
                headers = {"Authorization": "stand-in"}
                self.assertEqual(download.read(f"{self.server.address}/start", headers=headers), b"content")
                path, received = host.requests[-1]
                self.assertEqual((path, received.get("Authorization")), ("/file", expected))
                self.assertEqual(received["User-Agent"], "zawstudioReelsKit")

    def test_address_without_https_is_refused_also_after_a_redirect(self) -> None:
        self.server.answers["/start"] = Answer(status=302, headers={"Location": "http://example.com/file"})
        for address in ("http://example.com/file", "file:///secret.txt", "ftp://example.com/file", "secret.txt"):
            with self.subTest(address), self.assertRaisesRegex(DownloadError, "refused to download .* without https"):
                download.read(address)
        self.assertIn("http://example.com", str(self.refused("/start")))

    def test_file_over_the_limit_is_refused(self) -> None:
        self.server.answers["/large"] = bytes(download.MEGABYTE + 1)
        self.assertIn("is larger than 1 MB, so it was refused", str(self.refused("/large", download.MEGABYTE)))

    def test_download_that_breaks_off_leaves_nothing(self) -> None:
        self.server.answers["/cut"] = Answer(b"half", promised=80)
        self.assertRegex(str(self.refused("/cut")), r"^the download from 127\.0\.0\.1:\d+ stopped")

    def test_older_file_survives_a_failure(self) -> None:
        self.folder.mkdir()
        self.target.write_bytes(b"old")
        self.server.answers["/cut"] = Answer(b"half", promised=80)
        with self.assertRaises(DownloadError):
            download.save(f"{self.server.address}/cut", self.target, 100)
        self.assertEqual([path.read_bytes() for path in self.folder.iterdir()], [b"old"])

    def test_answer_of_the_server_is_kept(self) -> None:
        error = self.refused("/nothing")
        self.assertEqual(error.status, 404)
        self.assertRegex(str(error), r"^127\.0\.0\.1:\d+ answered with status 404 \(Not Found\)$")

    def test_server_that_does_not_answer_is_named(self) -> None:
        with stand_in() as closed:
            address = closed.address
        short = mock.patch.object(download, "TIMEOUT_S", 0.2)
        with short, self.assertRaisesRegex(DownloadError, r"^no answer from 127\.0\.0\.1:\d+: ") as caught:
            download.read(address)
        self.assertEqual(caught.exception.status, 0)
