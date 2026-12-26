import unittest

from reelskit.motion.page_code import read_code


class ScriptTests(unittest.TestCase):
    def script(self, code: str) -> str:
        view = read_code(code, ".js").script
        self.assertEqual((len(view), view.count("\n")), (len(code), code.count("\n")))
        return " ".join(view.split())

    def test_comments_and_texts_are_left_out(self) -> None:
        for code, expected in (
            ("a(); // b()\nc();", "a(); c();"),
            ("a(); /* b()\nb() */ c();", "a(); c();"),
            ("a('b()', \"it's b()\", 'don\\'t b()');", "a(' ', \" \", ' ');"),
            ("a('// b()'); c();", "a(' '); c();"),
            ("a(`b()\n b() ${c(`b() ${d({ e: 1 })} b()`)} b()`); f();", "a(` ${c(` ${d({ e: 1 })} `)} `); f();"),
            ("a(`\\` b() \\${b()} $ b()`); c();", "a(` `); c();"),
            ("{ a(); } c();", "{ a(); } c();"),
        ):
            with self.subTest(code):
                self.assertEqual(self.script(code), expected)

    def test_slash_is_a_pattern_or_a_division(self) -> None:
        for code, expected in (
            ("a = /[/'\"]b()*/g; c();", "a = / /g; c();"),
            ("if (/'/.test(a)) c();", "if (/ /.test(a)) c();"),
            ("return /b()'/;", "return / /;"),
            ("a = b / c; d = e / f; g('h');", "a = b / c; d = e / f; g(' ');"),
            ("a = (b) / c; // d / e", "a = (b) / c;"),
        ):
            with self.subTest(code):
                self.assertEqual(self.script(code), expected)

    def test_unfinished_code_is_read_to_its_end(self) -> None:
        for code in ("a(`b ${c", "a(`b", "a('b", "/* a", "a = /b", "a(`b\\", "}", ""):
            with self.subTest(code):
                self.script(code)


class PageTests(unittest.TestCase):
    PAGE = """<!-- <script>old()</script> -->
<script type="importmap">{ "imports": { "motion": "/@reelskit/motion.js" } }</script>
<style>.a { color: red; } /* old */</style>
<script type="module">start('x'); // later()</script>
<script type="application/json">{ "timer": "setTimeout()" }</script>
<p style="color: blue">Text</p>
"""

    def test_every_part_has_its_own_view(self) -> None:
        code = read_code(self.PAGE, "")
        self.assertEqual({len(view) for view in code[:4]}, {len(self.PAGE)})
        self.assertEqual(code.script.split(), ["start('", "');"])
        self.assertEqual(" ".join(code.style.split()), ".a { color: red; } color: blue")
        self.assertIn('"/@reelskit/motion.js"', code.imports)
        self.assertEqual(code.script.count("\n", 0, code.script.index("start")), 3)
        for hidden in ("old", "later", "setTimeout"):
            self.assertNotIn(hidden, code.text)
        self.assertIn("<p style=", code.text)

    def test_style_sheet_has_only_a_style(self) -> None:
        code = read_code(".a { /* old */ top: 0; }", ".css")
        self.assertEqual((code.style.split(), code.script.strip()), ([".a", "{", "top:", "0;", "}"], ""))


class AllowedLineTests(unittest.TestCase):
    def test_comment_allows_its_line_or_the_next_one_with_code(self) -> None:
        for code, kind, expected in (
            ("a();\nb(); // reels-ok: only at the start\nc();", ".js", {2}),
            ("a();\n// reels-ok\n\n// more\nb();\nc();", ".js", {5}),
            (".a { top: 0; } /* reels-ok */\n.b {}", ".css", {1}),
            ("<p>a</p>\n<!-- reels-ok: a\nreason -->\n<p>b</p>", "", {4}),
            ("a('reels-ok');", ".js", set()),
            ("a();\n// reels-ok", ".js", set()),
        ):
            with self.subTest(code):
                self.assertEqual(read_code(code, kind).allowed, expected)
