"""Run with: python -m unittest"""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from text_filter import decode_text, filter_text, main


def run(text, *phrases, **options):
    return filter_text(text, list(phrases), **options).text


class FilterTests(unittest.TestCase):
    def test_sentence(self):
        self.assertEqual(run("I like tea. I hate spam! Bye.", "SPAM"), "I like tea. Bye.")
        self.assertEqual(run("Good. Bad spam.\n", "spam"), "Good.\n")

    def test_paragraph(self):
        self.assertEqual(run("One.\n\nTwo spam. More.\n\nThree.\n", "spam", unit="paragraph"), "One.\n\nThree.\n")
        self.assertEqual(run("Spam.\n\nTwo.\n\nSpam.", "spam", unit="paragraph"), "Two.")

    def test_fully_removed_paragraph_leaves_no_gap(self):
        self.assertEqual(run("One.\n\nSpam.\n\nThree.", "spam"), "One.\n\nThree.")

    def test_whole_words_unless_partial(self):
        self.assertEqual(run("A category. A cat.", "cat"), "A category.")
        self.assertEqual(run("A category. A cat.", "cat", partial=True), "")

    def test_match_case(self):
        self.assertEqual(run("An Apple. An apple.", "Apple", match_case=True), "An apple.")

    def test_phrase_across_line_wrap_and_curly_quotes(self):
        self.assertEqual(run("Start a free\ntrial now. Keep.", "free trial"), "Keep.")
        self.assertEqual(run("I don’t care. Keep.", "don't care"), "Keep.")

    def test_symbols(self):
        self.assertEqual(run("Sponsored #ad here. I use C++ daily. Keep.", "#ad", "c++"), "Keep.")

    def test_abbreviations_do_not_split(self):
        self.assertEqual(run("Dr. Lee sells spam. Keep.", "spam"), "Keep.")
        self.assertEqual(run("J. K. Lee paid $3.50 for spam, e.g. Two tins. Keep.", "spam"), "Keep.")

    def test_quoted_sentence(self):
        self.assertEqual(run('"Buy spam!" Then he left.', "spam"), "Then he left.")

    def test_lists_and_headings(self):
        self.assertEqual(run("# Title\nIntro\n- eggs\n- spam\n- milk", "spam"), "# Title\nIntro\n- eggs\n- milk")
        self.assertEqual(run("1. Eggs\n2. Spam\n3. Milk", "spam"), "1. Eggs\n3. Milk")
        self.assertEqual(run("Hi. Spam.\n- eggs", "spam"), "Hi.\n- eggs")
        self.assertEqual(run("# Title\nSpam here", "spam"), "# Title")

    def test_line_paragraphs(self):
        self.assertEqual(run("One.\nSpam. X.\nTwo.", "spam", unit="paragraph", line_paragraphs=True), "One.\nTwo.")

    def test_just_the_word(self):
        for text, expected in [
            ("I hate spam a lot.", "I hate a lot."),
            ("I hate spam.", "I hate."),
            ("Spam is bad.", "is bad."),
            ("Eggs, spam, ham.", "Eggs, ham."),
            ("Eggs, spam.", "Eggs."),
            ("Spam, eggs.", "eggs."),
            ("Eggs. Spam! Ham.", "Eggs. Ham."),
            ("Hate spam\nand ham", "Hate\nand ham"),
            ("Hi\nspam and ham", "Hi\nand ham"),
            ("- eggs\n- spam\n- milk", "- eggs\n- milk"),
            ("spam spam eggs", "eggs"),
            ("One.\n\nSpam!\n\nTwo.\n", "One.\n\nTwo.\n"),
            ("Spam", ""),
            ('He said "spam" twice.', 'He said "" twice.'),
        ]:
            with self.subTest(text):
                self.assertEqual(run(text, "spam", unit="word"), expected)
        self.assertEqual(run("A free\ntrial today.", "free trial", unit="word"), "A today.")
        self.assertEqual(run("A category.", "cat", unit="word", partial=True), "A egory.")

    def test_just_the_word_overlapping_phrases(self):
        result = filter_text("Get a free trial now.", ["free trial", "trial now"], unit="word")
        self.assertEqual(result.text, "Get a.")
        self.assertEqual([(r.text, r.phrases) for r in result.removed], [("free trial now", ["free trial", "trial now"])])

    def test_no_match_or_no_phrases_changes_nothing(self):
        text = "  A.  B.\n\n\n C. \n\n"
        self.assertEqual(run(text, "spam"), text)
        self.assertEqual(run(text, " "), text)

    def test_removed_positions(self):
        text = "Ok.\n\nHi. Big spam. Bye."
        removed = filter_text(text, ["spam"]).removed
        self.assertEqual([(text[r.start:r.end], r.phrases) for r in removed], [("Big spam.", ["spam"])])

    def test_encodings(self):
        for encoding in ("utf-8", "utf-8-sig", "utf-16", "cp1252"):
            self.assertEqual(decode_text("café".encode(encoding)), "café")


class CliTests(unittest.TestCase):
    def cli(self, *args):
        with contextlib.redirect_stderr(io.StringIO()):
            return main([str(a) for a in args])

    def test_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, words, out = (Path(tmp, n) for n in ("in.txt", "words.txt", "out.txt"))
            src.write_bytes(b"Keep.\r\n\r\nSpam. Ham. Keep too.\r\n")
            words.write_text("ham\n\n")
            self.assertEqual(self.cli(src, "-w", "spam", "-f", words, "-o", out), 0)
            self.assertEqual(out.read_bytes(), b"Keep.\r\n\r\nKeep too.\r\n")
            self.assertEqual(self.cli(src, "-w", "spam", "-o", src), 1)
            self.assertEqual(self.cli(src), 1)
            self.assertEqual(self.cli(src, "-w", "spam", "-j", "-o", out), 0)
            self.assertEqual(out.read_bytes(), b"Keep.\r\n\r\nHam. Keep too.\r\n")


if __name__ == "__main__":
    unittest.main()
