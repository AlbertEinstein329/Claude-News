"""What is on this computer: projects, skills, instructions, plugins, MCP servers and tools in use.

Only reads, and nothing leaves the computer from here. From .claude.json it
keeps the project folders, the use counts of skills and plugins, and the names
of MCP servers. It never opens .env files, keys or credentials. From code and
settings it keeps only the Claude model names it finds, never the line.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from . import refs
from .common import day, load_data, read_json, read_text

SECONDS_PER_PROJECT = 6
SECONDS_IN_TOTAL = 45
MAX_FILES = 60_000
MAX_CODE_FILES = 4_000

SKIP = set(
    ".git .hg .svn node_modules .venv venv env __pycache__ site-packages dist build out target vendor obj .next .nuxt "
    ".svelte-kit .turbo .cache .tox .mypy_cache .pytest_cache .ruff_cache .gradle .idea .terraform coverage Pods "
    "DerivedData".split()
)
UNITY_SKIP = {"Library", "Temp", "Logs", "Builds", "UserSettings", "MemoryCaptures"}
CODE = tuple(
    ".py .ipynb .js .jsx .mjs .cjs .ts .tsx .vue .svelte .go .rs .rb .php .java .kt .scala .cs .swift .dart .ex .exs "
    ".lua .luau .gd .sh .ps1 .json .yaml .yml .toml .tf .cfg .ini".split()
)
PRIVATE = re.compile(
    r"^\.env|\.(pem|key|p12|pfx|keystore)$|credential|secret|^package-lock\.json$|-lock\.|\.lock$|\.min\.js$", re.I
)
# Names with "anthropic." or "/" before them, or "@" after, belong to a cloud or
# a gateway, which sets its own retirement dates. Those are left out.
MODEL = re.compile(r"(?<![\w./-])claude-[a-z0-9]+(?:[-.][a-z0-9]+)*(?![\w@-])")
TESTS = re.compile(r"(^|/)(tests?|__tests__|spec|specs|fixtures?|testdata|mocks?|snapshots?|examples?)(/|$)|[._]test\.|[._]spec\.|(^|/)test_", re.I)
INSTRUCTIONS = ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md")
GITHUB = re.compile(
    r"https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?(?:/(?:tree|blob)/([\w.-]+)(?:/([^\s\"'#?]+))?)?/?(?=[\s\"'#?,)]|$)"
)


# ---------------------------------------------------------------- projects

def is_code(path):
    """Code and configuration of a project, never a file that is there to hold keys."""
    name = path.rsplit("/", 1)[-1]
    return name.endswith(CODE) and not PRIVATE.search(name) and ".claude/" not in path


def _peek(log):
    """The folder and the last model of a saved session. Reads two ends of the file and keeps only that."""
    folder = model = None
    try:
        with open(log, "rb") as file:
            head = file.read(300_000).decode("utf-8", "replace")
            file.seek(max(0, os.path.getsize(log) - 300_000))
            tail = file.read().decode("utf-8", "replace")
    except OSError:
        return None, None
    match = re.search(r'"cwd":\s*("(?:[^"\\]|\\.)*")', head)
    if match:
        try:
            folder = json.loads(match[1])
        except ValueError:
            pass
    models = re.findall(r'"model":\s*"(claude-[\w.-]+)"', tail)
    if models:
        model = models[-1]
    return folder, model


def _main_folder(path):
    """A git worktree is a copy of a project: point at the project itself."""
    text = path.as_posix()
    if "/.claude/worktrees/" in text:
        return Path(text.split("/.claude/worktrees/")[0])
    if (path / ".git").is_file():
        match = re.match(r"gitdir:\s*(.+)/\.git/worktrees/", (read_text(path / ".git", 2_000) or "").replace("\\", "/"))
        if match:
            return Path(match[1])
    return path


def find_projects(pc):
    """[(folder, last use)] where Claude Code has worked, newest first, plus models used and folders gone."""
    seen, models = {}, {}
    for path in (read_json(pc.record) or {}).get("projects") or {}:
        seen[path] = 0
    logs = pc.config / "projects"
    for folder in sorted(logs.iterdir()) if logs.is_dir() else []:
        try:
            newest = max(folder.glob("*.jsonl"), key=os.path.getmtime)
            used = os.path.getmtime(newest)
        except (ValueError, OSError):
            continue
        path, model = _peek(newest)
        if path:
            seen[path] = max(seen.get(path, 0), used)
        if model:
            models[model] = max(models.get(model, 0), used)

    not_projects = {os.path.realpath(p) for p in (pc.home, pc.config, tempfile.gettempdir(), *pc.home.parents)}
    found, gone = {}, 0
    for path, used in seen.items():
        folder = _main_folder(Path(path))
        real = os.path.realpath(folder)
        if not os.path.isdir(real):
            gone += 1
        elif real not in not_projects:
            key = os.path.normcase(real)
            found[key] = (Path(real), max(used, found.get(key, (None, 0))[1]))
    projects = sorted(found.values(), key=lambda item: (-item[1], str(item[0])))

    # A project inside another is read with the outer one. But a plain folder
    # that only holds projects, such as ~/code, isn't a project itself.
    marks = (".git", ".claude", "CLAUDE.md", "AGENTS.md", "package.json", "pyproject.toml")
    paths = [folder for folder, _ in projects]
    holders = {
        folder for folder in paths
        if any(folder in other.parents for other in paths) and not any((folder / mark).exists() for mark in marks)
    }
    kept = [
        (folder, used) for folder, used in projects
        if folder not in holders and not any(outer in folder.parents for outer in paths if outer not in holders)
    ]
    return kept, {model: day(used) for model, used in models.items()}, gone


def _walk(root, deadline):
    """Relative paths of files and folders, the .claude folders, and whether it got to the end."""
    files, folders, claude_folders = [], [], []
    for folder, inside, names in os.walk(root):
        if time.monotonic() > deadline or len(files) > MAX_FILES:
            return files, folders, claude_folders, False
        here = os.path.relpath(folder, root).replace(os.sep, "/")
        here = "" if here == "." else here + "/"
        unity = "ProjectSettings" in inside and "Assets" in inside
        if ".claude" in inside:
            claude_folders.append(os.path.join(folder, ".claude"))
        inside[:] = sorted(
            name for name in inside
            if name not in SKIP and not (unity and name in UNITY_SKIP) and not (here.endswith(".claude/") and name == "worktrees")
        )
        folders += [here + name for name in inside]
        files += [here + name for name in names]
    return files, folders, claude_folders, True


# ---------------------------------------------------------------- what a project uses

def _dependencies(root, files):
    """Names of the packages in the project's manifests, lower case."""
    names = set()
    for path in files:
        base = path.rsplit("/", 1)[-1]
        if path.count("/") > 3:
            continue
        if base in ("package.json", "composer.json") or path.endswith("Packages/manifest.json"):
            data = read_json(os.path.join(root, path))
            for key in ("dependencies", "devDependencies", "peerDependencies", "require"):
                part = data.get(key) if isinstance(data, dict) else None
                names.update(part if isinstance(part, dict) else ())
        elif re.fullmatch(r"requirements.*\.txt|pyproject\.toml|Pipfile|Cargo\.toml|go\.mod|Gemfile|pubspec\.yaml|"
                          r"build\.gradle(\.kts)?|libs\.versions\.toml|mix\.exs|Package\.swift|.+\.csproj", base):
            names.update(re.findall(r"[A-Za-z@][\w.@/-]*", read_text(os.path.join(root, path), 200_000) or ""))
    return {name.lower() for name in names}


def detect_tags(root, files, tags):
    """Tags from the closed list in tags.json. Only these words can ever be used in a web search."""
    dependencies = _dependencies(root, files)
    endings = {}
    for path in files:
        ending = os.path.splitext(path)[1].lower()
        endings[ending] = endings.get(ending, 0) + 1
    found = []
    for tag, rule in tags.items():
        if any(name.lower() in dependencies for name in rule.get("packages", ())) \
                or any(path == name or path.endswith("/" + name) for name in rule.get("files", ()) for path in files) \
                or any(endings.get(ending, 0) >= least for ending, least in rule.get("endings", {}).items()):
            found.append(tag)
    return found


# ---------------------------------------------------------------- skills and instructions

def frontmatter(text):
    """(simple fields, raw block) of the part between the --- lines."""
    match = re.match(r"---\s*\n(.*?)\n---\s*(?:\n|$)", text or "", re.S)
    if not match:
        return {}, ""
    fields, key = {}, None
    for line in match[1].splitlines():
        start = re.match(r"([\w-]+):\s*(.*)$", line)
        if start:
            key, value = start[1], start[2].strip()
            fields[key] = "" if re.fullmatch(r"[|>][+-]?", value) else value.strip("\"'")
        elif key and line.startswith((" ", "\t")) and not fields[key].startswith("["):
            fields[key] = (fields[key] + " " + line.strip()).strip()
    return fields, match[1]


def find_skills(folder, depth=4):
    """Folders that hold a SKILL.md. Follows links, because installers create them."""
    try:
        entries = sorted(os.scandir(folder), key=lambda entry: entry.name)
    except OSError:
        return
    for entry in entries:
        try:
            if entry.name in SKIP or not entry.is_dir():
                continue
        except OSError:
            continue
        if os.path.isfile(os.path.join(entry.path, "SKILL.md")):
            yield entry.path
        elif depth > 1:
            yield from find_skills(entry.path, depth - 1)


def _locks(root, pc):
    """Where each skill came from, according to `npx skills`: {name: origin}."""
    if root:
        lock = root / "skills-lock.json"
    elif os.environ.get("XDG_STATE_HOME") and not os.environ.get("EVAL_RADAR_HOME"):
        lock = Path(os.environ["XDG_STATE_HOME"]) / "skills" / ".skill-lock.json"
    else:
        lock = pc.home / ".agents" / ".skill-lock.json"
    entries = (read_json(lock) or {}).get("skills")
    origins = {}
    for name, entry in entries.items() if isinstance(entries, dict) else ():
        if not isinstance(entry, dict) or entry.get("sourceType") != "github":
            continue
        source = str(entry.get("source") or "")
        if re.fullmatch(r"[\w.-]+/[\w.-]+", source) and entry.get("skillPath"):
            path = str(entry["skillPath"]).lstrip("./")
            origins[name] = {
                "repo": source, "ref": entry.get("ref") or "HEAD", "commit": entry.get("commit"),
                "paths": [path if path.endswith("SKILL.md") else path.rstrip("/") + "/SKILL.md"],
                "installed": str(entry.get("updatedAt") or "")[:10] or None,
            }
    return origins


def _origin(folder, name, block, skills_root):
    """The GitHub repository a skill says it comes from, or the one it was cloned from."""
    match = None
    for line in block.splitlines():
        if re.match(r"\s*(source|repository|repo|homepage|url|upstream|origin|github)\s*:", line, re.I):
            match = GITHUB.search(line)
            if match:
                break
    inside = None
    if not match:
        at = Path(folder)
        while at != Path(skills_root) and at != at.parent:
            if (at / ".git" / "config").is_file():
                remote = re.search(r'\[remote "origin"\][^\[]*?url\s*=\s*(\S+)', read_text(at / ".git" / "config", 50_000) or "")
                url = re.sub(r"^git@github\.com:", "https://github.com/", remote[1]) if remote else ""
                match = GITHUB.match(url)
                inside = os.path.relpath(folder, at).replace(os.sep, "/")
                break
            at = at.parent
    if not match:
        return None
    if inside is not None:
        paths = ["SKILL.md" if inside == "." else inside + "/SKILL.md"]
    elif match[4]:
        path = match[4].rstrip("/")
        paths = [path if path.endswith("SKILL.md") else path + "/SKILL.md"]
    else:
        paths = [f"skills/{name}/SKILL.md", "SKILL.md", f"{name}/SKILL.md", f".claude/skills/{name}/SKILL.md"]
    return {"repo": f"{match[1]}/{match[2]}", "ref": match[3] or "HEAD", "commit": None, "paths": paths, "installed": None}


def _models_in(text, limit=20):
    """(name, line) for each Claude model named in a text."""
    return [
        (match[0], text.count("\n", 0, match.start()) + 1)
        for match in list(MODEL.finditer(text))[:limit] if re.search(r"\d", match[0])
    ]


def _where_to_look(pc, stop):
    """([(file, whether it holds settings)], whether it got to the end) of what `find` reads. No .env files, keys or credentials."""
    files, homes, complete = [], [pc.config], True
    for root, _ in find_projects(pc)[0]:
        inside, _, claude_folders, whole = _walk(root, stop)
        complete = complete and whole
        homes += map(Path, claude_folders)
        files += [(root / path, path.endswith(".mcp.json")) for path in inside
                  if is_code(path) or (path.rsplit("/", 1)[-1] in INSTRUCTIONS and ".claude/" not in path)]
    for home in homes:
        files += [(home / "CLAUDE.md", False), (home / "settings.json", True), (home / "settings.local.json", True)]
        for folder in (home / "agents", home / "commands", home / "rules", *map(Path, find_skills(home / "skills"))):
            if "/skills/synced/" not in folder.as_posix():  # those come from claude.ai and can't be edited here
                files += [(path, False) for path in sorted(folder.rglob("*.md"))]
    return files, complete


def find_words(pc, words):
    """Where the projects, the instructions and the settings use each word: file and line, never what the line holds.

    In settings only the names of the options count, because their values can be keys.
    """
    stop = time.monotonic() + SECONDS_IN_TOTAL
    files, complete = _where_to_look(pc, stop)
    found = {word: {"places": [], "total": 0} for word in words}
    for path, settings in files:
        if time.monotonic() > stop:
            complete = False
            break
        text = read_text(path, 300_000) or ""
        for word, result in found.items():
            pattern = r'"{}"\s*:' if settings else r"(?<![\w-]){}(?![\w-])"
            lines = [text.count("\n", 0, match.start()) + 1 for match in re.finditer(pattern.format(re.escape(word)), text)]
            result["total"] += len(lines)
            result["places"] += [f"{pc.show(path)}:{line}" for line in lines[:8 - len(result["places"])]]
    return {"words": found, "complete": complete}


class Inventory:
    def __init__(self, pc):
        self.pc = pc
        self.tags = load_data("tags.json")["tags"]
        self.projects, self.skills, self.instructions = [], [], []
        self.mcp, self.notes = set(), []
        self.agents = 0
        self.hooks = set()      # the events that have one, such as Stop
        self.models_used = {}
        self.models_named = []  # {project, model, file, line, kind}
        self.missing = []       # {project, file, line, path, why, sure, now}
        self.plugins, self.available = [], None
        record = read_json(pc.record) or {}
        self.uses = record.get("skillUsage") if isinstance(record.get("skillUsage"), dict) else {}
        self.mcp.update(record.get("mcpServers") or ())
        for project in (record.get("projects") or {}).values():
            self.mcp.update((project.get("mcpServers") or ()) if isinstance(project, dict) else ())
        self._off = set()

    # Each reader below adds to the lists above.

    def _settings(self, path, project):
        data = read_json(path)
        if not isinstance(data, dict):
            return
        hooks = data.get("hooks")
        if isinstance(hooks, dict):
            self.hooks.update(event for event, value in hooks.items() if value)
        overrides = data.get("skillOverrides")
        if isinstance(overrides, dict):
            self._off.update(name for name, value in overrides.items() if value == "off")
        self._name_models(path, project, "settings", read_text(path) or "")

    def _name_models(self, path, project, kind, text):
        for model, line in _models_in(text):
            self.models_named.append(
                {"project": project, "model": model, "file": self.pc.show(path), "line": line, "kind": kind})

    def _instruction(self, path, project, kind, tree, dates, skill_folder=None):
        text = read_text(path)
        if text is None:
            return None
        self._name_models(path, project, "instructions", text)
        for item in refs.missing(text, str(path), tree, str(self.pc.home), skill_folder):
            self.missing.append({"project": project, "file": self.pc.show(path), "kind": kind, **item})
        relative = os.path.relpath(path, tree.root).replace(os.sep, "/") if tree else None
        edited = dates.get(relative) or day(os.path.getmtime(path))
        return {"file": self.pc.show(path), "kind": kind, "project": project, "lines": text.count("\n") + 1, "edited": edited}, text

    def _skills(self, root, where, project, tree, dates, origins):
        for folder in find_skills(root):
            file = Path(folder) / "SKILL.md"
            read = self._instruction(file, project, "skill", tree, dates, folder)
            if not read:
                continue
            item, text = read
            fields, block = frontmatter(text)
            name = fields.get("name") or os.path.basename(folder)
            use = self.uses.get(name) or self.uses.get(os.path.basename(folder)) or {}
            use = use or next((v for k, v in self.uses.items() if k.endswith(":" + name)), {})
            last = use.get("lastUsedAt")
            item.update(
                name=name, where=where, uses=int(use.get("usageCount") or 0),
                last_used=day(last / 1000) if isinstance(last, (int, float)) else None,
                about=re.sub(r"\s+", " ", fields.get("description", ""))[:140],
                cost=(len(name) + len(fields.get("description", ""))) // 4,  # tokens in every session, roughly
                since=day(os.stat(folder).st_mtime), folder=folder,
                origin=origins.get(name) or origins.get(os.path.basename(folder)) or _origin(folder, name, block, root),
            )
            self.skills.append(item)

    def _claude_folder(self, folder, project, tree, dates, origins):
        self._skills(os.path.join(folder, "skills"), "project" if project else "user", project, tree, dates, origins)
        for kind in ("agents", "commands", "rules"):
            for path in sorted(Path(folder, kind).rglob("*.md")) if os.path.isdir(os.path.join(folder, kind)) else []:
                read = self._instruction(path, project, kind[:-1], tree, dates)
                if read:
                    self.instructions.append(read[0])
                    self.agents += kind == "agents"
        for name in ("settings.json", "settings.local.json"):
            self._settings(os.path.join(folder, name), project)

    def _project(self, root, used, deadline):
        show = self.pc.show(root)
        files, folders, claude_folders, complete = _walk(root, deadline)
        tree = refs.Tree(root, files, folders, complete)
        dates, stamp = {}, None
        for line in refs.git(root, "log", "--name-only", "--relative", "--format=%x01%cs", "-n", "3000", "--",
                             ".claude", *INSTRUCTIONS).splitlines():
            if line.startswith("\x01"):
                stamp = line[1:]
            elif line:
                dates.setdefault(line, stamp)
        before = len(self.skills)
        origins = _locks(root, self.pc)
        for folder in claude_folders:
            self._claude_folder(folder, show, tree, dates, origins)
        for path in files:
            if path.rsplit("/", 1)[-1] in INSTRUCTIONS:
                read = self._instruction(root / path, show, "instructions", tree, dates)
                if read:
                    self.instructions.append(read[0])
        servers = (read_json(root / ".mcp.json") or {}).get("mcpServers")
        self.mcp.update(servers if isinstance(servers, dict) else ())

        looked = 0
        for path in files:
            if not is_code(path):
                continue
            looked += 1
            if looked > MAX_CODE_FILES or time.monotonic() > deadline:
                complete = False
                break
            text = read_text(root / path, 300_000) or ""
            if "claude-" in text:
                self._name_models(root / path, show, "test" if TESTS.search(path) else "code", text)
        self.projects.append({
            "path": show, "tags": detect_tags(root, files, self.tags), "last_used": day(used) if used else None,
            "skills": len(self.skills) - before, "complete": complete,
        })

    def _plugins(self):
        """What is installed and what the known marketplaces offer, from `claude plugin list`."""
        if os.environ.get("EVAL_RADAR_HOME"):
            data = read_json(self.pc.home / "claude-plugin-list.json")
        else:
            data = None
            program = os.environ.get("CLAUDE_CODE_EXECPATH") or shutil.which("claude")
            try:
                done = subprocess.run([program, "plugin", "list", "--available", "--json"], stdin=subprocess.DEVNULL,
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60) if program else None
                data = json.loads(done.stdout.decode("utf-8", "replace")) if done else None
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
        if not isinstance(data, dict):
            return
        self.plugins = [
            {"id": str(item["id"]), "version": str(item.get("version") or "unknown"), "enabled": bool(item.get("enabled"))}
            for item in data.get("installed") or [] if isinstance(item, dict) and item.get("id")
        ]
        self.available = [item for item in data.get("available") or [] if isinstance(item, dict) and item.get("pluginId")]

    def take(self):
        config = self.pc.config
        user = _locks(None, self.pc)
        if config.is_dir():
            self._claude_folder(str(config), None, None, {}, user)
            self._skills(str(config / "plugins" / "synced"), "claude.ai", None, None, {}, {})
        read = self._instruction(config / "CLAUDE.md", None, "instructions", None, {})
        if read:
            self.instructions.append(read[0])
        for skill in self.skills:
            if "/skills/synced/" in skill["file"]:
                skill["where"] = "claude.ai"

        projects, self.models_used, gone = find_projects(self.pc)
        if gone:
            self.notes.append(f"{gone} folders that Claude Code remembers no longer exist and were skipped.")
        stop, late = time.monotonic() + SECONDS_IN_TOTAL, 0
        for folder, used in projects:
            if time.monotonic() > stop:
                late += 1
                continue
            self._project(folder, used, min(stop, time.monotonic() + SECONDS_PER_PROJECT))
        if late:
            self.notes.append(f"No time left to read {late} projects, the ones used longest ago.")
        partial = [project["path"] for project in self.projects if not project["complete"]]
        if partial:
            self.notes.append("Too large to read whole: " + ", ".join(partial[:5]))
        for skill in self.skills:
            skill["off"] = skill["name"] in self._off
        self._plugins()
        return self

    def all_tags(self):
        """Tags of all projects, the most used first."""
        count = {}
        for project in self.projects:
            for tag in project["tags"]:
                count[tag] = count.get(tag, 0) + 1
        return sorted(count, key=lambda tag: (-count[tag], tag))
