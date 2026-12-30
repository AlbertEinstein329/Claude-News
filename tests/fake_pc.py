"""Builds a made-up computer in a temporary folder, for the tests and for live_run.py.

Three projects: a shop with problems planted in it, a Unity game and a clean
Python tool. The words in SECRETS must never show up in anything the plugin
prints or sends, and PRIVATE_NAMES must never show up in a web search.
"""

import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugin" / "scripts"
FEEDS = ROOT / "tests" / "feeds"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

NOW = "2026-12-30T12:00:00"
SECRETS = ("CANARY-key-5b1f", "CANARY-token-77aa", "canary@example.invalid", "CANARY-env-model")
PRIVATE_NAMES = ("zanahoria-launch", "acme-internal-billing", "corp-ledger")


def write(path, text, days_old=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        file.write(text)
    if days_old is not None:
        age(path, days_old)
    return path


def age(path, days_old):
    stamp = (dt.datetime.fromisoformat(NOW).replace(tzinfo=dt.timezone.utc) - dt.timedelta(days=days_old)).timestamp()
    os.utime(path, (stamp, stamp))


def git(folder, *arguments, date="2026-10-02T10:00:00+00:00"):
    names = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false",
             "-c", "init.defaultBranch=main", "-c", "core.autocrlf=false"]
    subprocess.run(["git", "-C", str(folder), *names, *arguments], check=True, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, env=dict(os.environ, GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date))


def skill(folder, name, description="Does one thing.", body="Do the thing.\n", extra="", days_old=100):
    file = write(Path(folder) / name / "SKILL.md",
                 f"---\nname: {name}\ndescription: {description}\n{extra}---\n\n{body}", days_old)
    age(file.parent, days_old)
    return file


def session(home, project, model, days_old=1):
    """A saved Claude Code session, with only the fields that matter here and a secret that must stay put."""
    lines = [
        {"type": "mode", "mode": "default"},
        {"type": "user", "cwd": str(project), "version": "2.1.358", "message": {"role": "user", "content": SECRETS[0]}},
        {"type": "assistant", "cwd": str(project), "message": {"role": "assistant", "model": model, "content": []}},
    ]
    slug = "".join(c if c.isalnum() else "-" for c in str(project))
    return write(home / ".claude" / "projects" / slug / "session.jsonl",
                 "".join(json.dumps(line, separators=(",", ":")) + "\n" for line in lines), days_old)


def build(home):
    """Fills `home` and returns its folders by short name."""
    home = Path(home).resolve()
    shop, game, clean = home / "work" / PRIVATE_NAMES[0], home / "games" / "orbit", home / "work" / "tidy"
    days = lambda n: int((dt.datetime.fromisoformat(NOW).replace(tzinfo=dt.timezone.utc) - dt.timedelta(days=n)).timestamp() * 1000)

    write(home / ".claude.json", json.dumps({
        "projects": {str(shop): {"mcpServers": {"billing": {"env": {"TOKEN": SECRETS[1]}}}}, str(home): {},
                     str(home / "deleted-long-ago"): {}, str(clean): {}},
        "skillUsage": {"commit-notes": {"usageCount": 41, "lastUsedAt": days(1)},
                       "page-design": {"usageCount": 7, "lastUsedAt": days(6)}},
        "pluginUsage": {},
        "mcpServers": {"github": {"headers": {"Authorization": SECRETS[1]}}},
        "oauthAccount": {"emailAddress": SECRETS[2]},
        "primaryApiKey": SECRETS[0],
    }))
    config = home / ".claude"
    write(config / "settings.json", json.dumps({"env": {"ANTHROPIC_API_KEY": SECRETS[0]}, "hooks": {
        "Stop": [{"hooks": [{"type": "command", "command": f"notify --token {SECRETS[1]}"}]}], "PreToolUse": []}}))
    write(config / "CLAUDE.md", "Answer in Spanish.\n")

    # Skills of the user: one in daily use, one copied from GitHub, one never used.
    skill(config / "skills", "commit-notes", "Writes commit messages.",
          "Take a deep breath and think step by step before you write anything.\n\n"
          "CRITICAL: you MUST ALWAYS read EVERY file of the repository first. NEVER skip one.\n\n"
          "Write the message in Spanish, in the imperative, 72 characters at most.\n\n"
          "When you finish, check your work three times and print the three checks.\n")
    skill(config / "skills", "page-design", "Designs web pages.", "Old advice.\n")
    skill(config / "skills", "old-converter", "Converts files.", days_old=200)
    write(home / ".agents" / ".skill-lock.json", json.dumps({"version": 3, "skills": {"page-design": {
        "source": "example/skills", "sourceType": "github", "sourceUrl": "https://github.com/example/skills",
        "skillPath": "skills/page-design/SKILL.md", "skillFolderHash": "", "updatedAt": "2026-09-01T00:00:00.000Z"}}}))

    # A shop: retired model in the code, CLAUDE.md that points at a deleted file, secrets around.
    write(shop / "package.json", json.dumps({"dependencies": {
        "react": "19", "next": "16", "@anthropic-ai/sdk": "1.0", PRIVATE_NAMES[2]: "1.0"}}))
    write(shop / "src" / "lib" / "ai.ts",
          "import Anthropic from '@anthropic-ai/sdk'\n\nexport const MODEL = 'claude-sonnet-4-20250514'\n")
    write(shop / "src" / "lib" / "cloud.ts", "export const B = 'anthropic.claude-sonnet-4-20250514-v1:0'\n")
    write(shop / "src" / "utils" / "format.ts", "export const money = 1\n")
    write(shop / "src" / "app" / "page.tsx", "export default 1\n")
    write(shop / "CLAUDE.md",
          "# Shop\n\n- Pages live in `src/app/page.tsx`.\n- Prices go through `src/utils/format.ts`.\n"
          "- New screens follow `path/to/example.tsx`.\n")
    write(shop / ".mcp.json", json.dumps({"mcpServers": {PRIVATE_NAMES[1]: {"env": {"KEY": SECRETS[0]}}}}))
    write(shop / ".gitignore", ".env\n")
    git(shop, "init")
    git(shop, "add", "-A")
    git(shop, "commit", "-m", "start", date="2026-08-01T10:00:00+00:00")
    (shop / "src" / "utils" / "format.ts").unlink()
    git(shop, "add", "-A")
    git(shop, "commit", "-m", "move prices out")
    write(shop / ".env", f"ANTHROPIC_API_KEY={SECRETS[0]}\nMODEL=claude-3-opus-20240229 # {SECRETS[3]}\n")

    # A Unity game with nothing wrong.
    write(game / "ProjectSettings" / "ProjectVersion.txt", "m_EditorVersion: 6000.3.1f1\n")
    for name in ("Ship", "Laser", "Score", "Menu", "Audio"):
        write(game / "Assets" / "Scripts" / f"{name}.cs", "class X {}\n")
    write(game / "Library" / "cache.json", '{"m": "claude-3-opus-20240229"}')
    write(game / "CLAUDE.md", "Scripts live in `Assets/Scripts/Ship.cs`.\n")

    # A clean Python tool.
    write(clean / "pyproject.toml", '[project]\nname = "tidy"\ndependencies = ["fastapi"]\n')
    write(clean / "CLAUDE.md", "Run `python main.py`.\n")
    write(clean / "main.py", "print(1)\n")

    session(home, shop, "claude-opus-5-6", 1)
    session(home, game, "claude-sonnet-5-6", 3)
    session(home, clean, "claude-opus-5-6", 9)

    write(home / "claude-plugin-list.json", json.dumps({
        "installed": [{"id": "db-helper@example-market", "version": "1.2.0", "scope": "user", "enabled": True},
                      {"id": "fresh@example-market", "version": "3.0.0", "scope": "user", "enabled": True}],
        "available": [
            {"pluginId": "db-helper@example-market", "name": "db-helper", "version": "1.10.0", "marketplaceName": "example-market",
             "description": "Helps with databases.", "source": {"source": "url", "url": "https://github.com/example/db-helper.git"}},
            {"pluginId": "fresh@example-market", "name": "fresh", "version": "3.0.0", "marketplaceName": "example-market",
             "description": "Up to date.", "source": "./fresh"},
            {"pluginId": "unity-tests@example-market", "name": "unity-tests", "version": "0.4.0", "marketplaceName": "example-market",
             "description": "Writes and runs Unity play mode tests.",
             "source": {"source": "url", "url": "https://github.com/example/unity-tests.git"}},
            {"pluginId": "salesforce-kit@example-market", "name": "salesforce-kit", "version": "2.0.0", "marketplaceName": "example-market",
             "description": "Salesforce reports.", "source": {"source": "url", "url": "https://github.com/example/salesforce-kit.git"}},
        ]}))
    return {"home": home, "shop": shop, "game": game, "clean": clean, "config": config}


class FakePcCase(unittest.TestCase):
    """Each test gets its own made-up computer and reads the saved sources, never the internet."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        base = Path(folder.name).resolve()
        self.data = base / "plugin-data"
        self.pc = build(base / "home")
        self.home = self.pc["home"]
        self.settings = {"EVAL_RADAR_HOME": str(self.home), "EVAL_RADAR_NOW": NOW, "EVAL_RADAR_FEEDS": str(FEEDS)}
        change = mock.patch.dict(os.environ, self.settings)
        change.start()
        self.addCleanup(change.stop)

    def at(self, moment):
        os.environ["EVAL_RADAR_NOW"] = moment
