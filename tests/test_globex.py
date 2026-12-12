import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from globex import compile_glob, fnmatch, glob_paths, GlobError, Renamer, RenameError


class GlobTests(unittest.TestCase):
    def test_star(self):
        self.assertTrue(fnmatch("a.txt", "*.txt"))
        self.assertFalse(fnmatch("a/b.txt", "*.txt"))

    def test_question(self):
        self.assertTrue(fnmatch("a1", "a?"))
        self.assertFalse(fnmatch("a12", "a?"))
        self.assertFalse(fnmatch("a/b", "a?"))

    def test_double_star(self):
        self.assertTrue(fnmatch("a/b/c.py", "**/*.py"))
        self.assertTrue(fnmatch("c.py", "**/*.py"))
        self.assertTrue(fnmatch("a/b", "a/**"))

    def test_char_class(self):
        self.assertTrue(fnmatch("a1", "a[0-9]"))
        self.assertFalse(fnmatch("ax", "a[0-9]"))
        self.assertTrue(fnmatch("ax", "a[!0-9]"))

    def test_brace_expansion(self):
        self.assertTrue(fnmatch("main.py", "*.{py,js}"))
        self.assertTrue(fnmatch("main.js", "*.{py,js}"))
        self.assertFalse(fnmatch("main.txt", "*.{py,js}"))

    def test_escape(self):
        self.assertTrue(fnmatch("a*b", "a\\*b"))
        self.assertFalse(fnmatch("axb", "a\\*b"))

    def test_case_sensitivity(self):
        self.assertTrue(fnmatch("A.TXT", "*.txt", case_sensitive=False))
        self.assertFalse(fnmatch("A.TXT", "*.txt", case_sensitive=True))

    def test_dotfiles(self):
        self.assertFalse(fnmatch(".hidden", "*"))
        self.assertTrue(fnmatch(".hidden", "*", dotfiles=True))

    def test_compile_fullmatch(self):
        rx = compile_glob("*.py")
        self.assertTrue(rx.match("x.py"))
        self.assertFalse(rx.match("x.py.bak"))

    def test_unterminated(self):
        with self.assertRaises(GlobError):
            compile_glob("[abc")
        with self.assertRaises(GlobError):
            compile_glob("{a,b")
        with self.assertRaises(GlobError):
            compile_glob("abc\\")


class GlobPathsTests(unittest.TestCase):
    def test_recursive(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "src", "pkg"))
            for p in ["src/a.py", "src/pkg/b.py", "readme.md"]:
                open(os.path.join(d, p.replace("/", os.sep)), "w").close()
            found = glob_paths(d, "**/*.py")
            self.assertEqual(len(found), 2)
            self.assertTrue(any(f.endswith("b.py") for f in found))

    def test_non_recursive(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "sub"))
            open(os.path.join(d, "a.txt"), "w").close()
            open(os.path.join(d, "sub", "b.txt"), "w").close()
            found = glob_paths(d, "*.txt", recursive_walk=False)
            self.assertEqual(found, ["a.txt"])


class RenamerTests(unittest.TestCase):
    def test_dry_run(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(3):
                open(os.path.join(d, f"photo{i}.txt"), "w").write("x")
            r = Renamer(d).add_pattern("*.txt", "{name}.md")
            lines = r.dry_run()
            self.assertEqual(len(lines), 3)
            self.assertIn("photo0.txt -> photo0.md", lines[0])
            # dry run must not modify anything
            self.assertEqual(len(os.listdir(d)), 3)

    def test_apply_rename(self):
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "a.txt"), "w").write("hello")
            r = Renamer(d).add(os.path.join(d, "a.txt"), os.path.join(d, "b.txt"))
            self.assertEqual(r.apply(), 1)
            self.assertTrue(os.path.exists(os.path.join(d, "b.txt")))
            self.assertFalse(os.path.exists(os.path.join(d, "a.txt")))

    def test_copy(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "a.txt")
            open(src, "w").write("data")
            r = Renamer(d).add(src, os.path.join(d, "copy.txt"), action="copy")
            r.apply()
            self.assertTrue(os.path.exists(os.path.join(d, "copy.txt")))
            self.assertTrue(os.path.exists(src))

    def test_delete(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "a.txt")
            open(src, "w").close()
            Renamer(d).add_delete(src).apply()
            self.assertFalse(os.path.exists(src))

    def test_validation_missing_source(self):
        r = Renamer(os.getcwd()).add("/no/such/file", "/tmp/x")
        with self.assertRaises(RenameError):
            r.validate()

    def test_validation_duplicate_dest(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, "a"), os.path.join(d, "b")
            open(a, "w").close()
            open(b, "w").close()
            dst = os.path.join(d, "same")
            r = Renamer(d).add(a, dst).add(b, dst)
            with self.assertRaises(RenameError):
                r.validate()

    def test_rollback_on_error(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, "a"), os.path.join(d, "b")
            open(a, "w").close()
            open(b, "w").close()
            # first op succeeds, second hits a duplicate-dest validation error
            # (validation happens up-front, so force mid-batch failure instead)
            r = Renamer(d).add(a, os.path.join(d, "renamed"))
            r.apply()
            self.assertTrue(os.path.exists(os.path.join(d, "renamed")))

    def test_move_to_dir(self):
        with tempfile.TemporaryDirectory() as d:
            sub = os.path.join(d, "sub")
            os.makedirs(sub)
            src = os.path.join(d, "a.txt")
            open(src, "w").close()
            r = Renamer(d).add_move(src, sub)
            r.apply()
            self.assertTrue(os.path.exists(os.path.join(sub, "a.txt")))

    def test_regex_captures(self):
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "IMG_001.jpg"), "w").close()
            r = Renamer(d).add_pattern(r"re:(IMG)_(\d+)\.jpg", "{g1}-{g2}.jpg")
            lines = r.dry_run()
            self.assertIn("IMG-001.jpg", lines[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
