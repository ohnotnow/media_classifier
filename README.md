# Media Classifier

Small CLI helper that reads a list of file paths on stdin and emits JSONL
classification suggestions to stdout using OpenAI. It is built for quick
sorting of messy media collections into a small set of categories.

## Features
- Reads a plain list of paths from stdin (one per line).
- Filters to common media extensions (video/audio).
- Groups related files before batching so episodes stay together.
- Emits one JSON object per input file (JSON Lines).
- Uses OpenAI's structured output to keep results stable.

## Requirements
- Python 3.10+
- An OpenAI API key in `OPENAI_API_KEY`
- `uv` for dependency management

## Install with uv
---------------

```
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Clone the report and Install dependencies:

```
git clone https://github.com/ohnotnow/media_classifier.git
cd media_classifier
uv sync
```

## Usage
Build a file list (example):

```
find /path/to/media -type f | sort > file_list.txt
```

Run classification:

```
export OPENAI_API_KEY="your-key"
cat file_list.txt | uv run main.py > classified.jsonl
```

### Output (JSONL)
Each line is a JSON object:

```
{"filename":"...","category":"TV/Drama","confidence":0.78,"reasoning":""}
```

## Notes

You will probably want to tweak the script for your own paths, categories etc.

- Categories are fixed in `main.py` (`CATEGORIES`).
- `OPENAI_MODEL` can override the default model (see `main.py`).
- `reasoning` is always present; for non-trash categories it is usually empty.

## License
MIT

