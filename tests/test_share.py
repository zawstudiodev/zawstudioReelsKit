import contextlib
import io
import socket
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from reelskit.cli.app import main
from reelskit.delivery import qr, share

FILM = bytes(range(256)) * 40


class QrTests(unittest.TestCase):
    def test_check_words_of_a_known_example(self) -> None:
        data = [32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17]
        self.assertEqual(qr.check_words(data, 10), [196, 35, 39, 119, 235, 215, 231, 226, 93, 23])

    def test_format_bits_of_known_masks(self) -> None:
        self.assertEqual(f"{qr.format_bits(0):015b}", "111011111000100")
        self.assertEqual(f"{qr.format_bits(4):015b}", "110011000101111")

    def test_size_grows_with_the_address_and_too_long_is_refused(self) -> None:
        self.assertEqual(len(qr.matrix("a" * 17)), 21)
        self.assertEqual(len(qr.matrix("a" * 45)), 29)
        with self.assertRaisesRegex(ValueError, "too long"):
            qr.matrix("a" * 107)

    def test_picture_has_a_quiet_margin(self) -> None:
        lines = qr.text_picture(qr.matrix("http://192.168.1.2:8000/x.mp4"), dark_on_light=True).split("\n")
        self.assertEqual(lines[0].strip(), "")
        self.assertTrue(all(line.startswith("    ") and line.endswith("    ") for line in lines))


class AddressTests(unittest.TestCase):
    def test_only_addresses_of_a_home_network_are_used(self) -> None:
        self.assertEqual(share.lan_host("192.168.1.20"), "192.168.1.20")
        for address in ("127.0.0.1", "0.0.0.0", "8.8.8.8", "169.254.1.1", "::", "example.com"):
            with self.subTest(address), self.assertRaises(ValueError):
                share.lan_host(address)

    def test_a_port_out_of_range_is_refused(self) -> None:
        for port in ("70000", "-1", "web"):
            error = io.StringIO()
            with self.subTest(port), contextlib.redirect_stderr(error), self.assertRaises(SystemExit):
                main(["share-local", "missing", "--lan", "--port", port])
            self.assertIn("from 0 to 65535", error.getvalue())

    def test_the_flag_is_needed(self) -> None:
        error = io.StringIO()
        with contextlib.redirect_stderr(error):
            self.assertEqual(main(["share-local", "missing"]), 2)
        self.assertIn("--lan", error.getvalue())


class ServerTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (folder / "old.mp4").write_bytes(b"old")
        (folder / "secret.txt").write_text("secret")
        self.film = folder / "film.mp4"
        self.film.write_bytes(FILM)
        self.played: list[str] = []
        self.server = share.FilmServer(("127.0.0.1", 0), self.film, "/token.mp4", self.played.append)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.worker = threading.Thread(target=share.serve, args=(self.server, 1.5))
        self.worker.start()
        self.addCleanup(self.worker.join)

    def get(self, path: str, part: str = "") -> tuple[int, bytes]:
        request = urllib.request.Request(self.url + path, headers={"Range": part} if part else {})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(request, timeout=5) as answer:
                return answer.status, answer.read()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, b""

    def test_serves_the_film_and_parts_of_it(self) -> None:
        self.assertEqual(self.get("/token.mp4"), (200, FILM))
        self.assertEqual(self.get("/token.mp4", "bytes=10-19"), (206, FILM[10:20]))
        self.assertEqual(self.get("/token.mp4", "bytes=-5"), (206, FILM[-5:]))
        self.assertEqual(self.get("/token.mp4", "bytes=999999-")[0], 416)
        self.assertEqual(self.played, ["127.0.0.1"])

    def test_nothing_else_is_available(self) -> None:
        for path in ("/", "/film.mp4", "/secret.txt", "/token.mp4/..%2Fsecret.txt", "/token.mp4?x=1"):
            with self.subTest(path):
                self.assertEqual(self.get(path)[0], 404)

    def test_a_path_that_leaves_the_folder_is_not_followed(self) -> None:
        port = self.server.server_address[1]
        for path in ("/../secret.txt", "/token.mp4/../secret.txt", "/%2e%2e/secret.txt", "/..\\secret.txt"):
            with self.subTest(path), socket.create_connection(("127.0.0.1", port), timeout=5) as client:
                client.sendall(f"GET {path} HTTP/1.0\r\n\r\n".encode())
                answer = b"".join(iter(lambda: client.recv(4096), b""))
                self.assertIn(b" 404 ", answer.split(b"\r\n")[0])
                self.assertNotIn(b"\r\n\r\nsecret", answer)

    def test_stops_by_itself(self) -> None:
        self.worker.join(10)
        self.assertFalse(self.worker.is_alive())
        with self.assertRaises(urllib.error.URLError):
            self.get("/token.mp4")


if __name__ == "__main__":
    unittest.main()
