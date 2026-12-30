#!/usr/bin/env python3
"""ai-setup-radar: the part of the work that needs no model.

  collect   read this computer, download the news and print both as JSON
  find      say where the projects and the settings use a word: file and line, never the content
  posts     check posts on X: author, date and existence
  commit    remember what the report is about to tell
  reject    never tell these again
  backup    copy files before changing them

Needs Python 3.9 or later and nothing else.
"""

import argparse
import datetime as dt
import json
import os
import platform
import re
import shutil
import sys
from pathlib import Path

from radar_lib import checks
from radar_lib.common import PLUGIN_ROOT, Pc, load_data, now
from radar_lib.inventory import Inventory, find_words
from radar_lib.news import News
from radar_lib.posts import brief, check
from radar_lib.state import State
from radar_lib.web import Web

LIST_GETS_OLD_DAYS = 90
MAX_OUTPUT = 26_000  # Claude Code cuts the output of a command at 30,000 characters


def summary(inventory):
    skills = sorted((s for s in inventory.skills if s["where"] != "claude.ai"), key=lambda s: -s["uses"])
    listed = [{"name": s["name"], "file": s["file"], "uses": s["uses"], "edited": s["edited"], "lines": s["lines"],
               "about": s["about"][:100]} for s in skills[:40]]
    return {
        "projects": [{key: p[key] for key in ("path", "tags", "last_used")} for p in inventory.projects[:40]],
        "skills": listed, "skills_total": len(skills),
        "skills_from_claude_ai": sorted({s["name"] for s in inventory.skills if s["where"] == "claude.ai"}),
        "instruction_files": [item["file"] for item in inventory.instructions[:30]],
        "plugins": [f"{p['id']} {p['version']}" for p in inventory.plugins], "mcp": sorted(inventory.mcp),
        "hooks": sorted(inventory.hooks),
        "models_used": inventory.models_used,
    }


def fit(report):
    """Shorten the longest lists from the end, where the least important is, until the output fits. Says what it left out."""
    lists = [("findings", report["findings"], 15), *((name, items, 6) for name, items in report["news"].items()),
             *((name, report["setup"][name], 10) for name in ("skills", "projects", "instruction_files", "plugins", "skills_from_claude_ai"))]
    cut = {}
    while len(json.dumps(report, ensure_ascii=False)) > MAX_OUTPUT:
        name, longest, _ = max((entry for entry in lists if len(entry[1]) > entry[2]), default=("", None, 0),
                               key=lambda entry: len(json.dumps(entry[1])))
        if longest is None:
            break
        longest.pop()
        cut[name] = cut.get(name, 0) + 1
    if cut:
        report["notes"].append("Left out to keep this short: " + ", ".join(f"{count} of {name}" for name, count in cut.items()))
    return report


def collect(options):
    state = State(options.data, again=options.again)
    since = state.since()
    inventory = Inventory(Pc()).take()
    web = Web()
    news = News(web, inventory, state, since, platform.system())
    items, coverage = news.gather()
    findings, more = checks.run(inventory, news, web, state)
    for group in items.values():
        for item in group:
            del item["score"]

    notes = list(inventory.notes)
    checked = load_data("people.json")["checked_on"]
    age = (now().date() - dt.date.fromisoformat(checked)).days
    if age > LIST_GETS_OLD_DAYS:
        notes.append(f"The list of people and sources was checked {age} days ago. Update the plugin, or some may have moved on.")

    titles = {**dict.fromkeys(news.unlisted, ""), **{item["id"]: item["title"] for group in items.values() for item in group}}
    state.save_pending(titles, {item["id"]: item["what"] for item in findings},
                       news.versions[0]["version"] if news.versions else None, news.stars, news.catalog)
    report = fit({
        "scan": {"today": now().date().isoformat(), "news_since": since, "first_scan": state.first, "system": platform.system(),
                 "home": str(Pc().home)},
        "findings": findings, "news": items, "setup": summary(inventory),
        "scout_brief": brief(since), "coverage": coverage + more, "notes": notes})
    return report


def find(options):
    words = [word for word in dict.fromkeys(options.word) if re.fullmatch(r"[\w .:/@-]{3,60}", word)]
    return find_words(Pc(), words[:10]) if words else {"error": "use words of 3 to 60 letters, digits, spaces or . : / @ - _"}


def posts(options):
    state = State.of_this_scan(options.data)
    result = check(options.address, Web(), state, state.since())
    state.add_pending({post["id"]: f"{post['who']}: {post['text'][:80]}" for post in result["posts"]})
    return result


def commit(options):
    unknown = State.of_this_scan(options.data).commit(options.id)
    if unknown is None:
        return {"error": "there is no scan to remember: run collect first"}
    return {"remembered": len(options.id) - len(unknown), **({"unknown_ids": unknown} if unknown else {})}


def reject(options):
    return {"never_again": State(options.data).reject(options.id)}


def backup(options):
    pc = Pc()
    folder = pc.config / "ai-setup-radar-backups" / now().strftime("%Y-%m-%d-%H%M%S")
    done = []
    for name in options.file:
        source = Path(name).expanduser().resolve()
        if not source.is_file():
            return {"error": f"{name} isn't a file", "copied": done}
        try:
            inside = source.relative_to(pc.home)
        except ValueError:
            inside = Path(*source.parts[1:])
        target = folder / inside
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        done.append({"file": str(source), "copy": str(target)})
    return {"copied": done}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, work in (("collect", collect), ("find", find), ("posts", posts), ("commit", commit), ("reject", reject), ("backup", backup)):
        command = commands.add_parser(name)
        command.set_defaults(work=work)
        if name not in ("backup", "find"):
            command.add_argument("--data", required=True, help="folder where the plugin keeps its memory")
        if name == "collect":
            command.add_argument("--again", action="store_true", help="repeat the last report")
        elif name == "find":
            command.add_argument("word", nargs="+")
        elif name == "posts":
            command.add_argument("address", nargs="+", help="https://x.com/HANDLE/status/NUMBER or HANDLE/NUMBER")
        elif name in ("commit", "reject"):
            command.add_argument("id", nargs="*" if name == "commit" else "+")
        elif name == "backup":
            command.add_argument("file", nargs="+")
    options = parser.parse_args()
    if getattr(options, "data", None):
        options.data = os.path.abspath(os.environ.get("EVAL_RADAR_DATA") or os.path.expanduser(options.data))
    if getattr(options, "file", None):
        options.file = [os.path.abspath(os.path.expanduser(name)) for name in options.file]
    # Windows looks for programs in the current folder first. Leave it, so that a
    # project with its own git.exe or claude.exe can't get them started from here.
    os.chdir(PLUGIN_ROOT)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a file name can hold bytes that aren't text
    json.dump(options.work(options), sys.stdout, ensure_ascii=False)
    print()


if __name__ == "__main__":
    if sys.version_info < (3, 9):
        sys.exit("ai-setup-radar needs Python 3.9 or later")
    main()
