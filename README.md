# Text Input Filter

A small Python application that removes words or phrases you choose, or the entire sentences or paragraphs that contain them. It has a desktop window with a live preview, and a command line.

## Requirements

- Python 3.9 or newer
- Tkinter (included with the standard Python installers for Windows and macOS)

There is nothing else to install.

## Usage

### Desktop window

```
python text_filter.py
```

1. Paste your text on the left, or click **Open File...**
2. Type a word or phrase you don't want and press Enter. Add as many as you like.
3. Choose what to remove: **just the word or phrase**, **the sentence** or **the entire paragraph**.
4. Check the preview: text that will be removed is shown in red, and the result is on the right.
5. Click **Copy Result** or **Save Result...**

**Save List...** and **Load List...** let you reuse the same phrases later.

### Command line

```
python text_filter.py -w casino -w "free trial" -o clean.txt article.txt
```

| Option | Description |
| --- | --- |
| `input` | Text file to filter, or `-` for standard input |
| `-w`, `--word` | Word or phrase to remove (repeat for more) |
| `-f`, `--words-file` | File with one word or phrase per line |
| `-o`, `--output` | Output file (default: print the result) |
| `-p`, `--paragraphs` | Remove whole paragraphs instead of sentences |
| `-j`, `--just-word` | Remove only the word or phrase itself |
| `--match-case` | Treat upper and lower case as different |
| `--partial` | Also match inside longer words (`cat` in `category`) |
| `--line-paragraphs` | Treat every line as its own paragraph |
| `--show-removed` | List what was removed and which phrase matched |

## How it works

- Matching ignores case and only matches whole words, unless you change those options. `cat` does not match `cats`.
- Paragraphs are separated by blank lines. If your text has no blank lines between paragraphs, turn on **Every line is its own paragraph**.
- Removing just the word also tidies the spaces and commas around it, but it does not rewrite or re-capitalize the rest of the sentence.
- List items and Markdown headings count as their own sentence.
- Sentence detection is rule-based and aimed at English. It handles common cases such as `Dr. Lee` and `3.50`, but unusual abbreviations can fool it, so check the preview.
- It reads plain-text files only (`.txt`, `.md` and similar), not Word or PDF. Results are saved as UTF-8.

## Tests

```
python -m unittest
```
