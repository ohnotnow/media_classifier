#!/usr/bin/env python3
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

# ---- Tweakables ------------------------------------------------------------

MAX_BATCH_FILES = 60  # keep prompts small-ish
MODEL = os.getenv("OPENAI_MODEL", "gpt-5.2")

CATEGORIES = [
    "TV/Drama",
    "TV/Crime",
    "TV/SciFi",
    "TV/Comedy",
    "TV/Arts",
    "TV/History",
    "TV/Documentary",
    "TV/Food & Travel",
    "Radio/Drama",
    "Radio/Comedy",
    "Radio/Documentary",
    "Film",
    "Music/Archive",
    "Trashcan/Incomplete",
    "Trashcan/Replaceable",
    "Unknown",
]

MEDIA_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".flv", ".m4a", ".mp3", ".opus", ".wav", ".aac"}

# ---- Helpers ---------------------------------------------------------------

EP_PATTERNS = [
    # S01E02, s1e2, etc
    re.compile(r"\bS(\d{1,2})E(\d{1,2})\b", re.IGNORECASE),
    # "Episode 2"
    re.compile(r"\bEpisode[\s._-]*(\d{1,3})\b", re.IGNORECASE),
    # "Series 2" sometimes matters for grouping
    re.compile(r"\bSeries[\s._-]*(\d{1,2})\b", re.IGNORECASE),
]

def is_media_file(p: str) -> bool:
    return Path(p).suffix.lower() in MEDIA_EXTS

def show_key(path_str: str) -> str:
    """
    A 'somewhat logical' grouping key:
    - Prefer folder name immediately under "TV Shows/"
    - Else, use the first directory
    - Else, use filename with episode tokens removed
    """
    s = path_str.replace("\\", "/").strip()
    m = re.search(r"(?:^|/)TV Shows/([^/]+)/", s, flags=re.IGNORECASE)
    if m:
        return m.group(1).strip()

    parts = [x for x in s.split("/") if x]
    if len(parts) >= 2:
        return parts[0].strip()

    stem = Path(s).stem
    # strip common episode-like tokens from filename stem
    stem = re.sub(r"\bS\d{1,2}E\d{1,2}\b", "", stem, flags=re.IGNORECASE)
    stem = re.sub(r"\bEpisode[\s._-]*\d{1,3}\b", "", stem, flags=re.IGNORECASE)
    stem = re.sub(r"[\s._-]+", " ", stem).strip()
    return stem or "Unknown"

def detect_episodeish(name: str) -> bool:
    return any(p.search(name) for p in EP_PATTERNS)

def batch_groups(grouped_files, max_files=MAX_BATCH_FILES):
    """
    Yield batches of filenames, keeping each show_key together where possible.
    """
    batch = []
    for key in sorted(grouped_files.keys(), key=str.lower):
        files = grouped_files[key]
        # If adding this group would exceed, flush current batch
        if batch and (len(batch) + len(files) > max_files):
            yield batch
            batch = []
        batch.extend(files)

        # If batch is getting big, flush
        if len(batch) >= max_files:
            yield batch
            batch = []
    if batch:
        yield batch

# ---- LLM -------------------------------------------------------------------

def classify_batch(files):
    from openai import OpenAI
    client = OpenAI()

    schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "filename": {"type": "string"},
                        "category": {"type": "string", "enum": CATEGORIES},
                        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                        "reasoning": {"type": "string"},
                    },
                    "required": ["filename", "category", "confidence", "reasoning"],
                },
            }
        },
        "required": ["items"],
    }

    prompt = f"""
You are categorising media files into ONE category each.

Allowed categories:
{", ".join(CATEGORIES)}

Guidance:
- Trashcan/Incomplete: looks like only episode 1-2 exist, or partial/unfinished.
- Trashcan/Replaceable: easily re-obtainable on streaming; playful reason OK.
- Use Radio/* for mostly audio (m4a/mp3/opus).
- Use Film for single film rips.
- Always include "reasoning".  If the category is not Trashcan/*, set "reasoning" to "".
- Return one item per input filename, matching filenames exactly.

Input filenames:
{json.dumps(files, ensure_ascii=False)}
""".strip()

    resp = client.responses.create(
        model=MODEL,
        input=[{"role": "user", "content": prompt}],
        text={
            "format": {
                "type": "json_schema",
                "name": "media_classification",
                "schema": schema,
                "strict": True,
            }
        },
    )

    data = json.loads(resp.output_text)
    return data["items"]

# ---- Main ------------------------------------------------------------------

def main():
    if not os.getenv("OPENAI_API_KEY"):
        print("ERROR: set OPENAI_API_KEY", file=sys.stderr)
        return 2

    lines = [line.rstrip("\n") for line in sys.stdin if line.strip()]
    media = [p for p in lines if is_media_file(p)]

    # Group by show-ish key, so we don't split “some_show_ep[1..]”
    grouped = defaultdict(list)
    for p in media:
        grouped[show_key(p)].append(p)

    # Stable ordering inside each group
    for k in grouped:
        grouped[k].sort()

    # Process batches
    for batch in batch_groups(grouped, MAX_BATCH_FILES):
        items = classify_batch(batch)
        # Emit JSON Lines (one per file) for easy piping/grepping
        for it in items:
            # Optional: only include reason if it's trash-related
            if it.get("category", "").startswith("Trashcan/"):
                if "reason" not in it or not it["reason"].strip():
                    it["reason"] = "Replaceable/incomplete — your future self will thank you."
            else:
                it.pop("reason", None)

            print(json.dumps(it, ensure_ascii=False))

    return 0

if __name__ == "__main__":
    raise SystemExit(main())


