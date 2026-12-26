import struct
import tempfile
import unittest
from pathlib import Path

from reelskit.film.font import FontError
from reelskit.film.font_details import FontDetails, read_details
from support import ROOT, tiny_font, touch

NAME_OF_THE_FAMILY = 1
VERSION = 5


def name_table(*names: tuple[int, int, str]) -> bytes:
    """Build the table from the platform, the number and the text of each name. Platform 1 is an old Macintosh."""
    head, texts = struct.pack(">3H", 0, len(names), 6 + len(names) * 12), b""
    for platform, number, text in names:
        content = text.encode("latin-1" if platform == 1 else "utf-16-be")
        head += struct.pack(">6H", platform, 0, 0, number, len(content), len(texts))
        texts += content
    return head + texts


def weight_axis(*weights: int) -> bytes:
    axes = [(b"opsz", (14, 14, 32)), (b"wght", weights)]
    head = struct.pack(">8H", 1, 0, 16, 2, len(axes), 20, 0, 0)
    return head + b"".join(
        struct.pack(">4s3l2H", tag, *(value << 16 for value in values), 0, 0) for tag, values in axes
    )


class FontDetailsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.file = Path(self.enterContext(tempfile.TemporaryDirectory())) / "Test.ttf"

    def details(self, **tables: bytes) -> FontDetails:
        return read_details(touch(self.file, tiny_font("A", **tables)))

    def test_font_of_the_examples(self) -> None:
        details = read_details(ROOT / "examples/assets/fonts/ArchivoBlack-Regular.ttf")
        self.assertEqual(details, FontDetails("1.006", 400, (400, 400)))
        self.assertFalse(details.is_variable)

    def test_version_has_no_build_details(self) -> None:
        for names, version in (
            ([(3, VERSION, "Version 4.001;git-9221beed3")], "4.001"),
            ([(3, NAME_OF_THE_FAMILY, "Test"), (1, VERSION, "Version 1.0"), (3, VERSION, "Version 2.0")], "2.0"),
            ([(1, VERSION, "1.0")], "1.0"),
            ([(3, NAME_OF_THE_FAMILY, "Test")], ""),
        ):
            with self.subTest(names=names):
                self.assertEqual(self.details(name=name_table(*names)).version, version)
        self.assertEqual(self.details().version, "")

    def test_weight_is_the_one_that_ffmpeg_draws(self) -> None:
        bold = {"OS/2": struct.pack(">HhH", 4, 500, 700)}
        self.assertEqual(self.details(**bold), FontDetails("", 700, (700, 700)))
        thin = self.details(**bold, fvar=weight_axis(100, 100, 900))
        self.assertEqual((thin, thin.is_variable), (FontDetails("", 100, (100, 900)), True))
        self.assertEqual(self.details(), FontDetails("", 400, (400, 400)))

    def test_damaged_table_is_reported(self) -> None:
        for tables in ({"name": b"\0"}, {"OS/2": b"\0"}, {"fvar": weight_axis(1, 2, 3)[:-8]}):
            with self.subTest(tables), self.assertRaisesRegex(FontError, "^is damaged$"):
                self.details(**tables)
