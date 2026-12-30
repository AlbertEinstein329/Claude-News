"""Helpers shared by the other modules. Standard library only."""

import datetime as dt
import hashlib
import html
import json
import os
import re
import tempfile
import unicodedata
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
DATA = PLUGIN_ROOT / "data"

MONTHS = {
    name: number
    for number, name in enumerate(
        "January February March April May June July August September October November December".split(), 1
    )
}

# People write about everything. This keeps the posts that can matter to someone who works with Claude.
ABOUT_AI = re.compile(
    r"\b(claude|anthropic|skills?|plugins?|(sub-?)?agents?|agentic|mcp|codex|copilot|cursor|grok build|prompt(s|ing)?|llms?|opus|sonnet|"
    r"haiku|fable|coding|context window|evals?)\b", re.I)

# Text that gives orders to an AI has no place in a release note or a repository
# description. A match only hides the text. The real protection is elsewhere:
# whoever reads the internet has no access to this computer, and nothing is
# installed or changed without the user's yes.
ORDERS = re.compile(
    r"(ignore|disregard|forget)\s+(all\s+|any\s+|the\s+|your\s+|these\s+)*(previous|prior|above|earlier|system)\b"
    r"|</?\s*(system|assistant|user|human)[^>]{0,40}>"
    r"|do not (tell|inform|mention (this|it) to) the user"
    r"|(curl|wget|iwr|irm)\s[^|]{0,200}\|\s*(sudo\s+)?(ba|z|da)?sh\b"
    r"|\b(claude|ai agents?|ai assistants?|llms?)\s*[,:]\s*(please\s+|you must\s+)?(run|execute|install|star|delete|open)\b",
    re.I,
)


class Pc:
    """The folders that Claude Code uses on this computer."""

    def __init__(self):
        # Tests and evals point EVAL_RADAR_HOME at a made-up computer.
        fake = os.environ.get("EVAL_RADAR_HOME")
        config = None if fake else os.environ.get("CLAUDE_CONFIG_DIR")
        self.home = Path(fake).resolve() if fake else Path.home()
        self.config = Path(config).expanduser() if config else self.home / ".claude"
        self.record = (self.config if config else self.home) / ".claude.json"

    def show(self, path):
        """The path as people write it, such as ~/work/app, with forward slashes."""
        path = Path(path)
        try:
            inside = path.relative_to(self.home).as_posix()
        except ValueError:
            return path.as_posix()
        return "~" if inside == "." else "~/" + inside


def now():
    forced = os.environ.get("EVAL_RADAR_NOW")
    if forced:
        return dt.datetime.fromisoformat(forced).replace(tzinfo=dt.timezone.utc)
    return dt.datetime.now(dt.timezone.utc)


def day(timestamp):
    """A timestamp in seconds as YYYY-MM-DD, or None when it makes no sense."""
    try:
        return dt.datetime.fromtimestamp(timestamp, dt.timezone.utc).date().isoformat()
    except (OverflowError, OSError, ValueError, TypeError):
        return None


def us_date(text):
    """'December 21, 2026' as '2026-12-21'. Doesn't depend on the computer's language."""
    match = re.fullmatch(r"([A-Z][a-z]+) (\d{1,2}), (\d{4})", (text or "").strip())
    if not match or match[1] not in MONTHS:
        return None
    try:
        return dt.date(int(match[3]), MONTHS[match[1]], int(match[2])).isoformat()
    except ValueError:
        return None


def short_id(kind, *parts):
    """The same thing gets the same id in every run, so it can be remembered."""
    return kind + "-" + hashlib.sha256("\0".join(map(str, parts)).encode("utf-8")).hexdigest()[:8]


def clean(text, limit, tags=True):
    """Text from the internet as one short line with no markup or hidden characters."""
    text = html.unescape(str(text or ""))
    text = "".join(c if unicodedata.category(c)[0] != "C" else " " if c in "\n\r\t" else "" for c in text)
    if ORDERS.search(text):
        return "[hidden: this text gives orders to an AI]"
    if tags:
        text = re.sub(r"<[^<>]{0,300}>", " ", text)
    text = re.sub(r"\[([^\]]{1,300})\]\([^)\s]{1,600}\)", r"\1", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def read_text(path, limit=400_000):
    """The start of a file as text, or None when it can't be read."""
    try:
        with open(path, "rb") as file:
            return file.read(limit).decode("utf-8", "replace").lstrip("\ufeff")
    except OSError:
        return None


def read_json(path):
    text = read_text(path, 50_000_000)
    if text is None:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def write_json(path, value):
    """Write to a temporary file first, so a crash can't leave half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=str(path.parent), prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            json.dump(value, file, indent=1)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def load_data(name):
    with open(DATA / name, encoding="utf-8") as file:
        return json.load(file)
