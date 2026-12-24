"""Text Filter — remove chosen words, or the sentences or paragraphs with them.

Run with no arguments to open the GUI:
    python text_filter.py

Or use the command line:
    python text_filter.py -w "free trial" -w casino -o clean.txt article.txt
    (add --paragraphs to remove whole paragraphs, or --just-word to remove
    only the word or phrase itself)
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Words whose full stop does not end a sentence.
ABBREVIATIONS = {
    "mr", "mrs", "ms", "dr", "prof", "sr", "jr", "st", "vs", "e.g", "i.e",
    "cf", "approx", "fig", "gen", "sen", "rep", "gov", "capt", "lt", "col", "sgt",
}

PARAGRAPH_GAP = re.compile(r"\n(?:[ \t]*\n)+")
LINE_GAP = re.compile(r"\n(?:[ \t]*\n)*")
SENTENCE_END = re.compile(r"[.!?…]+[\"'”’)\]]*\s+")
LIST_MARKER = r"[ \t]*(?:[-*+•]|\d+[.)])"
# Headings and list items are their own sentence even without a full stop.
LINE_BREAKS = re.compile(rf"^[ \t]*#+[ \t].*\n|\n(?={LIST_MARKER}[ \t]|[ \t]*#+[ \t])", re.MULTILINE)


# ---------------------------------------------------------------- core logic

@dataclass
class Removed:
    start: int            # position in the original text
    end: int
    text: str
    phrases: list[str]    # which of the user's phrases were found


@dataclass
class Result:
    text: str
    removed: list[Removed] = field(default_factory=list)


def compile_phrase(phrase: str, match_case: bool, partial: bool) -> re.Pattern[str]:
    """Build a pattern that also matches across line wraps and curly quotes."""
    body = r"\s+".join(re.escape(word) for word in phrase.split())
    body = re.sub("['‘’]", "['‘’]", body)
    body = re.sub('["“”]', '["“”]', body)
    if not partial:
        body = rf"(?<!\w){body}(?!\w)"
    return re.compile(body, 0 if match_case else re.IGNORECASE)


def split_spans(text: str, gap: re.Pattern[str]) -> list[tuple[int, int]]:
    """Return the (start, end) of every non-blank piece between gaps."""
    spans, start = [], 0
    for m in gap.finditer(text):
        spans.append((start, m.start()))
        start = m.end()
    spans.append((start, len(text)))
    return [(s, e) for s, e in spans if text[s:e].strip()]


def ends_sentence(text: str, m: re.Match[str]) -> bool:
    """Decide whether punctuation really ends a sentence ('Dr. Lee' does not)."""
    if m.end() < len(text) and text[m.end()].islower():
        return False
    if not m.group().startswith(".") or m.group().startswith(".."):
        return True
    line = text[text.rfind("\n", 0, m.start()) + 1:m.start()]
    if re.fullmatch(r"\s*\d+", line):               # "1. First item"
        return False
    words = line.split()
    word = words[-1].lstrip("(\"'“‘[") if words else ""
    is_initial = re.fullmatch(r"(?:[A-Z]\.)*[A-Z]", word) and word != "I"
    return not is_initial and word.lower() not in ABBREVIATIONS


def split_sentences(text: str) -> list[tuple[int, int]]:
    """Return sentence spans covering all of text, each with its trailing space."""
    cuts = {m.end() for m in SENTENCE_END.finditer(text) if ends_sentence(text, m)}
    cuts |= {m.end() for m in LINE_BREAKS.finditer(text)}
    edges = sorted(cuts | {0, len(text)})
    return list(zip(edges, edges[1:]))


def cut_words(para: str, hits: list[tuple[int, int, str]]) -> tuple[str, list[tuple[int, int, list[str]]]]:
    """Cut only the matches out of para, tidying the spaces and commas around them."""
    merged: list[tuple[int, int, list[str]]] = []
    for start, end, name in sorted(hits):
        if merged and start < merged[-1][1]:         # overlapping phrases
            s, e, names = merged[-1]
            merged[-1] = (s, max(e, end), names if name in names else names + [name])
        else:
            merged.append((start, end, [name]))
    kept, pos = "", 0
    for start, end, _names in merged:
        kept += para[pos:max(start, pos)]
        pos = max(end, pos)
        line = kept[kept.rfind("\n") + 1:]
        line_empty = re.fullmatch(rf"(?:{LIST_MARKER})?[ \t]*", line) is not None
        mark = re.compile(r"[,;:.!?…]+(?=[\s\"'”’)\]]|$)").match(para, pos)
        if mark:
            before = kept.rstrip(" \t")
            if line_empty or before.endswith((".", "!", "?", "…")) or (
                    before.endswith((",", ";", ":")) and mark.group()[0] in ",;:"):
                pos = mark.end()                     # "a, X, b" -> "a, b"
            else:
                kept = before.rstrip(",;:")          # "a, X." -> "a."
        if pos == len(para) or para[pos] == "\n":
            if line_empty:                           # nothing left on this line
                kept = kept[:len(kept) - len(line)]
                pos += 1
            else:
                kept = kept.rstrip(" \t")
        elif not kept or kept[-1].isspace():
            while pos < len(para) and para[pos] in " \t":
                pos += 1
    return kept + para[pos:], merged


def filter_text(text: str, phrases: list[str], *, unit: str = "sentence",
                match_case: bool = False, partial: bool = False,
                line_paragraphs: bool = False) -> Result:
    """Remove every unit of text containing any phrase.

    unit is "sentence", "paragraph", or "word" to remove only the phrase itself.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    patterns = [(p.strip(), compile_phrase(p, match_case, partial))
                for p in dict.fromkeys(phrases) if p.strip()]
    result = Result("")
    out = ""
    kept_end = None       # where the last kept paragraph ended in the original
    spans = split_spans(text, LINE_GAP if line_paragraphs else PARAGRAPH_GAP)
    for number, (start, end) in enumerate(spans):
        para = text[start:end]
        hits = [(m.start(), m.end(), name) for name, pat in patterns for m in pat.finditer(para)]
        kept = ""
        if unit == "word":
            kept, cuts = cut_words(para, hits)
            result.removed += [Removed(start + s, start + e, para[s:e], names) for s, e, names in cuts]
            pieces = []
        else:
            pieces = [(0, len(para))] if unit == "paragraph" else split_sentences(para)
        for s, e in pieces:
            found = list(dict.fromkeys(name for hs, he, name in hits if hs < e and he > s))
            piece = para[s:e]
            if not found:
                kept += piece
                continue
            body = piece.rstrip()
            result.removed.append(Removed(start + s, start + s + len(body), body, found))
            # Keep the line break if the removed sentence was the end of a line.
            if "\n" in piece[len(body):] and kept and not kept.endswith("\n"):
                kept = kept.rstrip() + "\n"
        if not kept.strip():
            continue
        if len(kept) != len(para):
            kept = kept.rstrip()
        if kept_end is not None:
            # Reuse the original gap in front of this paragraph.
            out += text[spans[number - 1][1]:start]
        out += kept
        kept_end = end
    if out and text.endswith("\n") and not out.endswith("\n"):
        out += "\n"
    result.text = out if result.removed else text
    return result


def decode_text(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    if b"\0" in data:
        raise ValueError("not a plain-text file")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def read_text(path: str) -> str:
    try:
        return decode_text(Path(path).read_bytes())
    except ValueError as exc:
        raise ValueError(f"Cannot read '{Path(path).name}': {exc}") from exc


def write_text(path: str, text: str, crlf: bool = False) -> None:
    with open(path, "w", encoding="utf-8", newline="\r\n" if crlf else "\n") as f:
        f.write(text)


def read_phrases(path: str) -> list[str]:
    """Read a phrase list: one word or phrase per line."""
    return [line.strip() for line in read_text(path).splitlines() if line.strip()]


# ---------------------------------------------------------------- GUI

def run_gui() -> None:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from tkinter.scrolledtext import ScrolledText

    text_types = [("Text files", "*.txt *.md"), ("All files", "*.*")]

    class App(tk.Tk):
        def __init__(self) -> None:
            super().__init__()
            self.title("Text Filter")
            self.geometry("1000x640")
            self.minsize(760, 480)
            self.crlf = False
            self.pending: str | None = None
            self.unit = tk.StringVar(value="sentence")
            self.match_case = tk.BooleanVar(value=False)
            self.partial = tk.BooleanVar(value=False)
            self.line_paragraphs = tk.BooleanVar(value=False)
            self.status = tk.StringVar()
            self.build()
            self.refresh()

        def build(self) -> None:
            ttk.Label(self, textvariable=self.status, padding=(10, 4)).pack(side="bottom", fill="x")
            side = ttk.Frame(self, padding=10)
            side.pack(side="left", fill="y")
            main = ttk.Frame(self, padding=(0, 10, 10, 0))
            main.pack(side="left", fill="both", expand=True)

            ttk.Label(side, text="Words or phrases to remove").pack(anchor="w")
            row = ttk.Frame(side)
            row.pack(fill="x", pady=4)
            self.entry = ttk.Entry(row)
            self.entry.pack(side="left", fill="x", expand=True)
            self.entry.bind("<Return>", lambda _e: self.add_phrase())
            ttk.Button(row, text="Add", width=6, command=self.add_phrase).pack(side="left", padx=(4, 0))
            self.listbox = tk.Listbox(side, selectmode="extended", width=32, exportselection=False)
            self.listbox.pack(fill="both", expand=True)
            self.listbox.bind("<Delete>", lambda _e: self.remove_phrases())
            row = ttk.Frame(side)
            row.pack(fill="x", pady=4)
            for label, command in (("Remove", self.remove_phrases), ("Load List...", self.load_list),
                                   ("Save List...", self.save_list)):
                ttk.Button(row, text=label, command=command).pack(side="left", expand=True, fill="x")

            ttk.Label(side, text="What to remove").pack(anchor="w", pady=(8, 0))
            for label, value in (("Just the word or phrase", "word"), ("The sentence", "sentence"),
                                 ("The entire paragraph", "paragraph")):
                ttk.Radiobutton(side, text=label, variable=self.unit, value=value,
                                command=self.refresh).pack(anchor="w")
            ttk.Label(side, text="Options").pack(anchor="w", pady=(8, 0))
            for label, var in (("Match upper/lower case", self.match_case),
                               ("Match inside longer words", self.partial),
                               ("Every line is its own paragraph", self.line_paragraphs)):
                ttk.Checkbutton(side, text=label, variable=var, command=self.refresh).pack(anchor="w")

            main.columnconfigure((0, 1), weight=1, uniform="panes")
            main.rowconfigure(1, weight=1)
            ttk.Label(main, text="Your text (red = will be removed)").grid(row=0, column=0, sticky="w")
            ttk.Label(main, text="Result").grid(row=0, column=1, sticky="w", padx=(8, 0))
            self.source = ScrolledText(main, wrap="word", undo=True, width=1, height=1)
            self.source.grid(row=1, column=0, sticky="nsew")
            self.source.tag_configure("removed", background="#ffd6d6", foreground="#8b0000", overstrike=True)
            self.source.tag_raise("sel")
            self.source.bind("<<Modified>>", self.on_modified)
            self.output = ScrolledText(main, wrap="word", state="disabled", width=1, height=1)
            self.output.grid(row=1, column=1, sticky="nsew", padx=(8, 0))
            left = ttk.Frame(main)
            left.grid(row=2, column=0, sticky="w", pady=6)
            ttk.Button(left, text="Open File...", command=self.open_file).pack(side="left")
            ttk.Button(left, text="Clear", command=self.clear).pack(side="left", padx=4)
            right = ttk.Frame(main)
            right.grid(row=2, column=1, sticky="e", pady=6)
            ttk.Button(right, text="Copy Result", command=self.copy).pack(side="left", padx=4)
            ttk.Button(right, text="Save Result...", command=self.save).pack(side="left")
            self.entry.focus_set()

        # ---- phrases
        def add_phrases(self, phrases: list[str]) -> None:
            existing = {p.lower() for p in self.listbox.get(0, "end")}
            for phrase in phrases:
                if phrase.lower() not in existing or self.match_case.get():
                    if phrase not in self.listbox.get(0, "end"):
                        self.listbox.insert("end", phrase)
                    existing.add(phrase.lower())
            self.refresh()

        def add_phrase(self) -> None:
            phrase = self.entry.get().strip()
            self.entry.delete(0, "end")
            if phrase:
                self.add_phrases([phrase])

        def remove_phrases(self) -> None:
            for i in reversed(self.listbox.curselection()):
                self.listbox.delete(i)
            self.refresh()

        def load_list(self) -> None:
            path = filedialog.askopenfilename(title="Load phrase list", filetypes=text_types)
            if path:
                self.attempt(lambda: self.add_phrases(read_phrases(path)))

        def save_list(self) -> None:
            path = filedialog.asksaveasfilename(title="Save phrase list", defaultextension=".txt",
                                                filetypes=text_types)
            if path:
                self.attempt(lambda: write_text(path, "\n".join(self.listbox.get(0, "end")) + "\n"))

        # ---- text
        def on_modified(self, _event: object) -> None:
            if self.source.edit_modified():
                self.source.edit_modified(False)
                if self.pending:
                    self.after_cancel(self.pending)
                self.pending = self.after(200, self.refresh)

        def refresh(self) -> None:
            if self.pending:
                self.after_cancel(self.pending)
                self.pending = None
            text = self.source.get("1.0", "end-1c")
            self.result = filter_text(
                text, list(self.listbox.get(0, "end")), unit=self.unit.get(),
                match_case=self.match_case.get(), partial=self.partial.get(),
                line_paragraphs=self.line_paragraphs.get())
            self.source.tag_remove("removed", "1.0", "end")
            for r in self.result.removed:
                self.source.tag_add("removed", f"1.0+{r.start}c", f"1.0+{r.end}c")
            self.output.configure(state="normal")
            self.output.delete("1.0", "end")
            self.output.insert("1.0", self.result.text)
            self.output.configure(state="disabled")
            if not text.strip():
                self.status.set("Paste some text or open a file.")
            elif not self.listbox.size():
                self.status.set("Add a word or phrase to remove.")
            else:
                self.status.set(summary(self.result, self.unit.get()))

        def open_file(self) -> None:
            path = filedialog.askopenfilename(title="Open text file", filetypes=text_types)
            if path:
                self.attempt(lambda: self.load_text(read_text(path)))

        def load_text(self, text: str) -> None:
            self.crlf = "\r\n" in text
            self.source.delete("1.0", "end")
            self.source.insert("1.0", text.replace("\r\n", "\n").replace("\r", "\n"))
            self.refresh()

        def clear(self) -> None:
            self.load_text("")

        def copy(self) -> None:
            self.refresh()
            self.clipboard_clear()
            self.clipboard_append(self.result.text)
            self.status.set("Result copied to the clipboard.")

        def save(self) -> None:
            self.refresh()
            path = filedialog.asksaveasfilename(title="Save result", defaultextension=".txt",
                                                initialfile="filtered.txt", filetypes=text_types)
            if path and self.attempt(lambda: write_text(path, self.result.text, self.crlf)):
                self.status.set(f"Saved to {path}")

        def attempt(self, action) -> bool:
            try:
                action()
                return True
            except (OSError, ValueError) as exc:
                messagebox.showerror("Text Filter", str(exc))
                return False

    App().mainloop()


# ---------------------------------------------------------------- CLI

def summary(result: Result, unit: str) -> str:
    count = len(result.removed)
    one, many = {"word": ("match", "matches"), "sentence": ("sentence", "sentences"),
                 "paragraph": ("paragraph", "paragraphs")}[unit]
    return f"Removed {count} {one if count == 1 else many}."


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        run_gui()
        return 0
    parser = argparse.ArgumentParser(
        description="Remove chosen words or phrases, or the sentences or paragraphs that contain them.")
    parser.add_argument("input", help="text file to filter, or - to read standard input")
    parser.add_argument("-w", "--word", action="append", default=[], metavar="PHRASE",
                        help="word or phrase to remove (repeat for more)")
    parser.add_argument("-f", "--words-file", action="append", default=[], metavar="FILE",
                        help="file with one word or phrase per line")
    parser.add_argument("-o", "--output", help="output file (default: print the result)")
    units = parser.add_mutually_exclusive_group()
    units.add_argument("-p", "--paragraphs", dest="unit", action="store_const", const="paragraph",
                       default="sentence", help="remove whole paragraphs instead of sentences")
    units.add_argument("-j", "--just-word", dest="unit", action="store_const", const="word",
                       default="sentence", help="remove only the word or phrase itself")
    parser.add_argument("--match-case", action="store_true", help="treat upper and lower case as different")
    parser.add_argument("--partial", action="store_true", help='also match inside longer words ("cat" in "category")')
    parser.add_argument("--line-paragraphs", action="store_true",
                        help="treat every line as a paragraph (default: blank lines separate them)")
    parser.add_argument("--show-removed", action="store_true", help="list what was removed and why")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        phrases = args.word + [p for path in args.words_file for p in read_phrases(path)]
        if not any(p.strip() for p in phrases):
            raise ValueError("Give at least one word or phrase with -w or -f")
        if args.output and args.input != "-" and Path(args.output).resolve() == Path(args.input).resolve():
            raise ValueError("The output file must be different from the input file")
        text = decode_text(sys.stdin.buffer.read()) if args.input == "-" else read_text(args.input)
        result = filter_text(text, phrases, unit=args.unit, match_case=args.match_case,
                             partial=args.partial, line_paragraphs=args.line_paragraphs)
        if args.output:
            write_text(args.output, result.text, "\r\n" in text)
        else:
            sys.stdout.write(result.text)
            sys.stdout.flush()
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if args.show_removed:
        for r in result.removed:
            print(f"[{', '.join(r.phrases)}] {' '.join(r.text.split())}", file=sys.stderr)
    print(summary(result, args.unit), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
