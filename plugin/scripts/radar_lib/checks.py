"""What went out of date on this computer. Facts only: each finding says how it is known.

`sure` is False when a person has to look before believing it.
"""

import datetime as dt
import difflib
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from .common import clean, now, read_text, short_id
from .inventory import frontmatter
from .news import current_models
from .web import WebError

MODELS_PAGE = "https://platform.claude.com/docs/en/about-claude/model-deprecations"
GUIDES = "https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-"
OLD_ENOUGH_DAYS = 30
WORTH_SAYING_TOKENS = 500


def _names(models):
    """Every way to write a model of the table: with its date, without it, with -latest."""
    names = {}
    for name in sorted(models):
        short = re.sub(r"-\d{8}$", "", name)
        for alias in (name, short, short + "-latest", short + "-0" if re.search(r"-(opus|sonnet)-\d$", short) else name):
            names[alias] = name
    return names


def retired_models(inventory, models):
    names, groups = _names(models), {}
    for item in inventory.models_named:
        name = names.get(item["model"])
        if name and models[name]["state"] in ("retired", "deprecated"):
            groups.setdefault((item["project"], name), []).append(item)
    out = []
    today = now().date()
    for (project, name), items in groups.items():
        if all(item["kind"] == "test" for item in items):
            continue
        model = models[name]
        if model["state"] == "retired":
            what = f"{name} was retired" + (f" on {model['date']}" if model["date"] else "")
            if any(item["kind"] == "code" for item in items):
                what += ": requests to the Claude API that name it fail"
        elif model["date"]:
            left = (dt.date.fromisoformat(model["date"]) - today).days
            what = f"{name} is retired on {model['date']}, in {left} days"
        else:
            what = f"{name} is deprecated and has no retirement date yet"
        order = {"settings": 0, "code": 1, "instructions": 2, "test": 3}
        items.sort(key=lambda item: order[item["kind"]])
        out.append({
            "id": short_id("model", project, name), "kind": "retired-model", "sure": True, "what": what,
            "where": [f"{item['file']}:{item['line']}" for item in items[:4]], "places": len(items),
            "in": sorted({item["kind"] for item in items}), "replace_with": model["use"][:2], "url": MODELS_PAGE,
            "weight": 100 if model["state"] == "retired" else 80})
    return out


def missing_paths(inventory):
    out = []
    for item in inventory.missing:
        found = {"id": short_id("path", item["file"], item["path"]), "kind": "missing-path", "sure": item["sure"],
                 "what": f"it mentions {item['path']}, which is gone: {item['why']}", "where": [f"{item['file']}:{item['line']}"],
                 "weight": 70 if item["sure"] else 30}
        if item.get("now"):
            found["maybe_now"] = item["now"]
        out.append(found)
    return out


def _version(text):
    return tuple(int(part) for part in re.findall(r"\d+", text.split("+")[0])[:4]) if re.match(r"v?\d+(\.\d+)*", text) else None


def outdated_plugins(inventory):
    offered = {str(plugin["pluginId"]): str(plugin.get("version") or "") for plugin in inventory.available or ()}
    out = []
    for plugin in inventory.plugins:
        have, there = _version(plugin["version"]), _version(offered.get(plugin["id"], ""))
        if have and there and there > have and plugin["enabled"]:
            newest = offered[plugin["id"]]
            out.append({"id": short_id("version", plugin["id"], newest), "kind": "outdated-plugin", "sure": True,
                        "what": f"plugin {plugin['id']} is at {plugin['version']} and {newest} is out",
                        "fix": f"claude plugin update {plugin['id']}", "weight": 50})
    return out


def unused_skills(inventory):
    """Only when this computer has use counts at all, and only skills that have been here for a while."""
    if not inventory.uses:
        return []
    limit = (now().date() - dt.timedelta(days=OLD_ENOUGH_DAYS)).isoformat()
    unused = [skill for skill in inventory.skills
              if skill["where"] != "claude.ai" and not skill["uses"] and not skill["off"]
              and max(skill["since"] or "", skill["edited"] or "") < limit]
    tokens = sum(skill["cost"] for skill in unused)
    if tokens < WORTH_SAYING_TOKENS:
        return []
    unused.sort(key=lambda skill: -skill["cost"])
    return [{"id": short_id("unused"), "kind": "unused-skills", "sure": True,
             "what": f"{len(unused)} skills with no recorded use. Their descriptions add about {tokens} tokens to the start of a session",
             "where": [skill["file"] for skill in unused[:8]], "places": len(unused),
             "fix": "turn them off with /skills, or see /skill-doctor", "weight": 20}]


def _same(text):
    return "\n".join(line.rstrip() for line in (text or "").replace("\r\n", "\n").strip().split("\n"))


def _original(skill, web, ref):
    """(path, text) of the skill's original on GitHub, or None when it isn't where the skill says."""
    origin = skill["origin"]
    for path in origin["paths"]:
        try:
            text = web.text(f"https://raw.githubusercontent.com/{origin['repo']}/{urllib.parse.quote(ref)}/{urllib.parse.quote(path)}", 400_000)
        except WebError as error:
            if "404" in str(error):
                continue
            raise
        # When the place is a guess, make sure that it is the same skill.
        if len(origin["paths"]) == 1 or frontmatter(text)[0].get("name") == skill["name"]:
            return path, text
    return None


def _changed_original(skill, web):
    origin = skill["origin"]
    found = _original(skill, web, origin["ref"])
    if not found:
        return None
    path, theirs = found
    mine, theirs = _same(read_text(f"{skill['folder']}/SKILL.md")), _same(theirs)
    if mine == theirs:
        return None
    edited_here = None
    if origin["commit"]:
        try:
            before = web.text(f"https://raw.githubusercontent.com/{origin['repo']}/{origin['commit']}/{urllib.parse.quote(path)}", 400_000)
            if _same(before) == theirs:
                return None  # only this copy changed
            edited_here = _same(before) != mine
        except WebError:
            pass
    try:
        commits = web.json(f"https://api.github.com/repos/{origin['repo']}/commits?" + urllib.parse.urlencode(
            {"path": path, "sha": origin["ref"], "per_page": 1}))
        date = commits[0]["commit"]["committer"]["date"][:10]
    except (WebError, LookupError, TypeError):
        date = None
    copied = origin["installed"] or skill["edited"]
    if edited_here is None and date and copied and date <= copied:
        return None  # the copy is newer than the last change of the original
    lines = list(difflib.unified_diff(mine.split("\n"), theirs.split("\n"), lineterm="", n=0))[2:]
    more, fewer = sum(line[0] == "+" for line in lines), sum(line[0] == "-" for line in lines)
    sample = [line[0] + " " + clean(line[1:], 140) for line in lines if line[0] in "+-" and line[1:].strip()]
    return {
        "id": short_id("copy", skill["file"], theirs), "kind": "changed-original", "sure": bool(date or origin["commit"]),
        "what": f"the original of skill {skill['name']} changed" + (f" on {date}" if date else "")
                + (f", after this copy of {copied}" if copied else "") + f": {more} lines added, {fewer} removed",
        "changes": sample[:8],
        "where": [skill["file"]], "url": f"https://github.com/{origin['repo']}/blob/{origin['ref']}/{path}", "date": date,
        "edited_here": {True: "yes, so updating would lose those edits", False: "no", None: "not known"}[edited_here],
        "weight": 60 + min(skill["uses"], 20)}


def changed_originals(inventory, web):
    """(findings, coverage line) for skills copied from GitHub."""
    copied = [skill for skill in inventory.skills if skill["origin"] and skill["where"] != "claude.ai"][:40]
    out, errors = [], []
    with ThreadPoolExecutor(8) as pool:
        for job in [pool.submit(_changed_original, skill, web) for skill in copied]:
            try:
                out.append(job.result())
            except WebError as error:
                errors.append(str(error))
    detail = f"{len(copied) - len(errors)} of {len(copied)} copied skills compared with their original"
    return [item for item in out if item], {
        "source": "Originals of copied skills", "ok": not errors, "detail": detail + (f": {errors[0]}" if errors else "")}


def new_model(inventory, models, versions, web):
    """Skills and instructions written before the model this computer uses came out."""
    current = current_models(models)
    families = [family for family in current if any(f"-{family}-" in used for used in inventory.models_used)]
    released = {}
    for version in versions:
        for text in version["items"]:
            for family in families or ("opus", "sonnet"):
                if current.get(family) and re.match(r"Added .*`" + re.escape(current[family]) + "`", text):
                    released[family] = (version["date"], current[family])
    if not released:
        return []
    date, name = max(released.values())
    older = [item for item in inventory.skills if item["where"] != "claude.ai" and not item["off"] and item["edited"] < date]
    older.sort(key=lambda item: -item["uses"])
    texts = [item for item in inventory.instructions if item["edited"] < date]
    if not older and not texts:
        return []
    try:
        web.text(f"{GUIDES}{name}.md", 2_000)
        guide = {"guide": GUIDES + name}
    except WebError:
        guide = {}
    return [{"id": short_id("audit", name), "kind": "new-model", "sure": True, **guide,
             "what": f"{name} came out on {date}. {len(older)} skills and {len(texts)} instruction files here are older than that",
             "where": [item["file"] for item in older[:4] + texts[:2]], "url": "https://code.claude.com/docs/en/changelog",
             "fix": "/doctor prompt-audit, Anthropic's own review of these files. It takes a path to review only one of them",
             "weight": 75}]


def run(inventory, news, web, state):
    """(findings, coverage). Those already told and not solved come back as open."""
    found = missing_paths(inventory) + outdated_plugins(inventory) + unused_skills(inventory)
    if news.models:
        found += retired_models(inventory, news.models) + new_model(inventory, news.models, news.versions, web)
    changed, line = changed_originals(inventory, web)
    found += changed
    found = [item for item in found if item["id"] not in state.rejected]
    for item in found:
        item["status"] = "open since " + state.open[item["id"]] if item["id"] in state.open else "new"
    found.sort(key=lambda item: -item.pop("weight"))
    return found, [line] if "0 of 0" not in line["detail"] else []
