"""Finds file paths that an instruction file mentions and that no longer exist.

A wrong report here costs trust, so a path only counts as missing when there is
evidence: a broken @import, a file of the skill itself, a deletion recorded by
git, or a folder that is still there without the file.
"""

import os
import posixpath
import re
import shutil
import subprocess

SPAN = re.compile(r"`([^`\n]{3,200})`")
LINK = re.compile(r"\[[^\]\n]*\]\(([^)\s]{3,200})\)")
IMPORT = re.compile(r"(?:^|(?<=[\s(]))@((?:~/|\.{1,2}/|/|[A-Za-z]:/)?[\w.\-]+(?:/[\w.\-]+)*\.[A-Za-z0-9]{1,8})(?=$|[\s).,;:!?])")
LOOKS_LIKE_PATH = re.compile(r"(~/|\.{1,2}/)?[\w.\-]+(/[\w.\-]+)*(/|/[\w\-][\w.\-]*\.[A-Za-z][A-Za-z0-9]{0,7})")
DOMAIN = re.compile(r"[\w-]+(\.[\w-]+)*\.(com|org|net|io|dev|ai|app|sh|co|gg|me|edu|gov)", re.I)
EXAMPLE = re.compile(
    r"(^|[/_.-])(path|paths|to|your|my|foo|bar|baz|qux|example|examples?_?\w*|sample|xxx+|abc|name|filename|yyyy|nnn+)([/_.-]|$)",
    re.I,
)
# Files that come and go on their own, so their absence says nothing.
GENERATED = re.compile(
    r"(^|/)(node_modules|dist|build|out|target|coverage|tmp|temp|logs?|\.next|\.venv|venv|__pycache__)(/|$)"
    r"|(^|/)\.env|\.(log|tmp|out|csv|db|sqlite3?|pyc|zip|tar|gz|png|jpe?g|gif|mp4|pdf)$",
    re.I,
)
OWN_FOLDERS = ("references/", "reference/", "scripts/", "assets/", "templates/", "resources/", "agents/", "docs/")


def git(root, *arguments, timeout=8):
    """Read-only git, with the settings that could start another program turned off."""
    program = shutil.which("git")
    if not program:
        return ""
    command = [program, "-C", str(root), "--no-pager", "-c", "log.showSignature=false", "-c", "core.quotePath=false"]
    quiet = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    try:
        done = subprocess.run(
            command + list(arguments),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=timeout, env=quiet,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else ""


def mentioned(text):
    """(path, line number, is it an @import) for each path in Markdown text."""
    found, fenced = {}, False
    for number, line in enumerate(text.splitlines(), 1):
        if re.match(r"\s*(```|~~~)", line):
            fenced = not fenced
            continue
        if fenced:
            continue
        for match in IMPORT.finditer(SPAN.sub(" ", line)):
            found.setdefault((match[1], True), number)
        words = [word for span in SPAN.findall(line) for word in span.split()]
        words += [link.split("#")[0] for link in LINK.findall(line) if "://" not in link]
        for word in words:
            word = re.sub(r":\d+(-\d+)?$", "", word.strip("\"'(),;"))
            if re.fullmatch(r"[\w.\-\\]+", word):
                word = word.replace("\\", "/")
            if not LOOKS_LIKE_PATH.fullmatch(word) or DOMAIN.fullmatch(word.split("/")[0]):
                continue
            if not EXAMPLE.search(word) and not GENERATED.search(word):
                found.setdefault((word, False), number)
    return [(path, number, is_import) for (path, is_import), number in found.items()]


class Tree:
    """The files of one project, plus what git remembers deleting."""

    def __init__(self, root, files, folders, complete):
        self.root, self.complete = root, complete
        self.names = {}
        for path in files:
            self.names.setdefault(posixpath.basename(path), []).append(path)
        self.folders = folders
        self._deleted = None

    def has(self, wanted):
        wanted = wanted.rstrip("/")
        if posixpath.basename(wanted) not in self.names and "." in posixpath.basename(wanted):
            return False
        candidates = self.names.get(posixpath.basename(wanted), []) + [f for f in self.folders if f.endswith(wanted)]
        return any(path == wanted or path.endswith("/" + wanted) for path in candidates)

    def deleted(self, wanted):
        """(path in git, '2026-10-02 (abc1234)', path it was moved to or None) if git shows that the file is gone."""
        if self._deleted is None:
            self._deleted, stamp = {}, None
            log = git(self.root, "log", "--diff-filter=D", "--no-renames", "--name-only", "--relative",
                      "--format=%x01%cs (%h)", "-n", "4000")
            for line in log.splitlines():
                if line.startswith("\x01"):
                    stamp = line[1:]
                elif line:
                    self._deleted.setdefault(line, stamp)
        for path, stamp in self._deleted.items():
            if path == wanted or path.endswith("/" + wanted):
                commit = re.search(r"\((\w+)\)$", stamp)[1]
                moves = git(self.root, "show", "-M", "--diff-filter=R", "--name-status", "--relative", "--format=", commit)
                return path, stamp, next((new for _, old, new in re.findall(r"^(R\d+)\t(.+)\t(.+)$", moves, re.M) if old == path), None)
        return None

    def same_name(self, wanted):
        """The only file with that name, wherever it is now."""
        same_name = self.names.get(posixpath.basename(wanted), [])
        return same_name[0] if len(same_name) == 1 else None


def missing(text, file, tree, home, skill_folder=None):
    """What `file` points at and is gone: [{line, path, why, sure, now}]."""
    out = []
    root = os.path.realpath(tree.root) if tree else None
    here = os.path.dirname(os.path.realpath(file))
    for path, number, is_import in mentioned(text):
        if path.startswith("~/"):
            exists = os.path.exists(os.path.join(home, path[2:]))
        else:
            # An import counts only from the file that holds it. Prose can also mean the
            # project's root or, for a skill inside a plugin, the plugin's folder.
            bases = [here] if is_import else [here, root, skill_folder]
            if skill_folder and not is_import:
                bases += [os.path.dirname(here), os.path.dirname(os.path.dirname(here))]
            exists = any(os.path.exists(os.path.join(base, path)) for base in bases if base)
        if exists:
            continue
        item = {"line": number, "path": path}
        inside = posixpath.normpath(path)
        if is_import:
            item.update(sure=True, why="this @import points at a file that doesn't exist, so Claude never loads it")
        elif skill_folder and inside.startswith(OWN_FOLDERS) and not (tree and tree.has(inside)):
            item.update(sure=True, why="the skill's own folder doesn't have this file")
        elif not tree or path.startswith(("~/", "/")) or inside.startswith(".."):
            continue
        elif tree.has(inside):
            continue
        else:
            gone, parent = tree.deleted(inside), posixpath.dirname(inside)
            if gone:
                _, stamp, new = gone
                item.update(sure=True, why=f"git shows it was moved to {new} on {stamp}" if new else f"git shows it was deleted on {stamp}")
                if new and os.path.exists(os.path.join(root, new)):
                    item["now"] = new
            elif tree.complete and parent and not path.endswith("/") and os.path.isdir(os.path.join(root, parent)):
                item.update(sure=False, why="the folder exists but this file doesn't")
            else:
                continue
        if tree and "now" not in item and tree.same_name(inside):
            item["now"] = tree.same_name(inside)
        out.append(item)
    return out
