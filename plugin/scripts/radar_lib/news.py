"""What is new outside: official notes, the plugin directory, GitHub, Hacker News and Bluesky.

The only words about this computer that a request can carry are the tags of
data/tags.json. Everything downloaded is cleaned before it is shown.
"""

import datetime as dt
import math
import re
import urllib.parse
import xml.etree.ElementTree as xml
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime

from .common import ABOUT_AI, clean, load_data, now, short_id, us_date
from .web import Web, WebError

FAMILIES = ("fable", "opus", "sonnet", "haiku")


# ---------------------------------------------------------------- readers of each format

def parse_changelog(text):
    """[{version, date, items}], newest first."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        version = re.fullmatch(r"(?:\*\*|## )(\d+\.\d+\.\d+)(?:\*\*)?", line)
        if version:
            out.append({"version": version[1], "date": None, "items": []})
        elif out and line[:2] in ("* ", "- "):
            out[-1]["items"].append(line[2:])
        elif out and out[-1]["date"] is None:
            out[-1]["date"] = us_date(line)
    return out


def parse_release_notes(text):
    """[(date, note)], newest first."""
    out, date = [], None
    for line in text.splitlines():
        heading = re.fullmatch(r"#{2,4} (.+)", line.strip())
        if heading:
            date = us_date(heading[1])
        elif date and line[:2] in ("* ", "- "):
            out.append((date, line[2:]))
    return out


def parse_feed(text):
    """[{title, url, date, author, about}] from RSS or Atom."""
    if re.search(r"<!(DOCTYPE|ENTITY)", text[:5_000], re.I):
        raise WebError("the feed has a part that isn't safe to read")
    try:
        root = xml.fromstring(text.encode("utf-8"))
    except xml.ParseError:
        raise WebError("the feed couldn't be read") from None
    out = []
    for item in [node for node in root.iter() if node.tag.split("}")[-1] in ("item", "entry")]:
        field = {}
        for node in item:
            name = node.tag.split("}")[-1]
            value = node.get("href") if name == "link" and node.get("href") else "".join(node.itertext())
            field.setdefault(name, value.strip())
        stamp = field.get("pubDate") or field.get("published") or field.get("updated") or ""
        try:
            date = (parsedate_to_datetime(stamp) if field.get("pubDate") else dt.datetime.fromisoformat(stamp[:10])).date()
        except (ValueError, TypeError):
            continue
        out.append({"title": field.get("title", ""), "url": field.get("link", ""), "date": date.isoformat(),
                    "author": field.get("creator") or field.get("author", ""),
                    "about": field.get("description") or field.get("summary", "")})
    return out


def parse_models(text, today):
    """{model: {state, date, use}} from Anthropic's tables of current and retired models."""
    models = {}
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) == 4 and re.fullmatch(r"claude-[\w.-]+", cells[0]):
            models[cells[0]] = {"state": cells[1].lower(), "date": us_date(cells[3]), "use": []}
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) == 3 and us_date(cells[0]) and re.fullmatch(r"`claude-[\w.-]+`", cells[1]):
            name, date = cells[1].strip("`"), us_date(cells[0])
            model = models.setdefault(name, {"state": "retired" if date <= today else "deprecated", "date": date, "use": []})
            model["use"] = model["use"] or re.findall(r"claude-[\w.-]*\w", cells[2])
    if not any(model["state"] == "active" for model in models.values()):
        raise WebError("the table changed format")
    return models


def current_models(models):
    """The newest active model of each family, such as {'opus': 'claude-opus-5-6'}."""
    best = {}
    for name, model in models.items():
        parts = re.fullmatch(r"claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?:-\d{8})?", name)
        if model["state"] == "active" and parts and parts[1] in FAMILIES:
            version = (int(parts[2]), int(parts[3] or 0))
            if version > best.get(parts[1], ((-1, 0), ""))[0]:
                best[parts[1]] = (version, name)
    return {family: name for family, (_, name) in sorted(best.items())}


# ---------------------------------------------------------------- what matters to this computer

class Relevance:
    """Orders release notes by what this computer has. Claude makes the real choice; this only shortens the list."""

    ONLY_COMPANIES = re.compile(
        r"self-hosted runner|enterprise|managed (settings|policy|agents)|gateway|bedrock|vertex|foundry|google cloud|"
        r"\baws\b|admin api|compliance|hipaa|\bsso\b|telemetry|workload identity|tenant|organi[sz]ation", re.I)
    SYSTEMS = {"Windows": r"windows|powershell|\bwsl\b", "Darwin": r"macos|\bmac\b|apple|keychain", "Linux": r"\blinux\b"}

    def __init__(self, inventory, system):
        self.wanted = [re.compile(pattern, re.I) for pattern, has in (
            (r"\bskills?\b", inventory.skills), (r"\bmcp\b|connector", inventory.mcp), (r"\bhooks?\b", inventory.hooks),
            (r"\bplugins?\b|marketplace", inventory.plugins), (r"sub-?agents?\b|\bagents/", inventory.agents),
            (r"claude\.md|agents\.md|\bmemory\b|\brules?\b", inventory.instructions),
            (r"\b(opus|sonnet|haiku|fable)\b|\beffort\b|default model", True),
        ) if has]
        self.other_systems = re.compile("|".join(p for name, p in self.SYSTEMS.items() if name != system), re.I)
        self.this_system = re.compile(self.SYSTEMS.get(system, "$^"), re.I)

    def score(self, text):
        # Some notes start with the system or app they are about: "Windows: Fixed..."
        first = re.match(r"\W*(?:[\w ./-]{2,30}: )?(\w*)", text)[1].lower()
        points = {"added": 3, "changed": 3, "removed": 4, "deprecated": 4, "improved": 1, "fixed": -3}.get(first, 0)
        points += 2 * sum(bool(pattern.search(text)) for pattern in self.wanted)
        points += 2 * bool(re.search(r"no longer|by default|breaking|deprecat|retire|instead of|now (asks|requires|needs)", text, re.I))
        points -= 4 * bool(self.ONLY_COMPANIES.search(text))
        if self.other_systems.search(text[:60]) and not self.this_system.search(text):
            points -= 5
        return points


def tag_words(tags):
    """{tag: pattern} that recognises a tag in a public text."""
    known = load_data("tags.json")["tags"]
    return {
        tag: re.compile(r"(?<![\w.+#-])(" + "|".join(re.escape(word) for word in known[tag]["words"]) + r")(?![\w+#-])", re.I)
        for tag in tags if tag in known
    }


# ---------------------------------------------------------------- each source

class News:
    def __init__(self, web, inventory, state, since, system):
        self.web, self.inventory, self.state, self.since = web, inventory, state, since
        self.today = now().date()
        self.sources = load_data("sources.json")
        self.known = load_data("tags.json")["tags"]
        self.tags = inventory.all_tags()
        # Nearly every project has Python or Docker, so they only count when there is nothing more telling.
        self.special = [tag for tag in self.tags if not self.known[tag].get("common")] or self.tags
        self.words = tag_words(self.tags)
        self.relevance = Relevance(inventory, system)
        self.models = None
        self.versions = []  # of Claude Code, newest first
        self.stars = {}
        self.catalog = []   # every plugin offered, to know next time which ones are new
        self.unlisted = []  # found but not listed: they had their chance, so they don't come back as new

    def new(self, item):
        return item["id"] not in self.state.seen and item["id"] not in self.state.rejected

    def changelog(self):
        source = self.sources["official"]["changelog"]
        versions = parse_changelog(self.web.text(source["url"], 900_000))
        if not versions:
            raise WebError("the page changed format")
        last = tuple(map(int, self.state.version.split("."))) if self.state.version else None
        fresh = [v for v in versions if (tuple(map(int, v["version"].split("."))) > last if last else (v["date"] or "") >= self.since)]
        self.versions = versions
        items = []
        for version in fresh:
            for text in version["items"]:
                item = {"id": short_id("cc", version["version"], text), "date": version["date"],
                        "url": source["page"] + "#" + version["version"].replace(".", "-"),
                        "title": "Claude Code " + version["version"], "text": clean(text, 260, tags=False),
                        "score": self.relevance.score(text)}
                if self.new(item):
                    items.append(item)
        items.sort(key=lambda item: -item["score"])
        shown = [item for item in items[:30] if item["score"] > 2]
        return shown, f"{len(fresh)} new versions, {len(items)} notes, the {len(shown)} closest to this setup are listed"

    def blog(self):
        source = self.sources["official"]["blog"]
        items = []
        for post in parse_feed(self.web.text(source["url"])):
            item = {"id": short_id("blog", post["url"]), "date": post["date"], "url": post["url"],
                    "title": clean(post["title"], 160), "text": clean(post["about"], 260), "by": clean(post["author"], 60), "score": 8}
            if post["date"] >= self.since and post["url"].startswith("https://claude.dev/") and self.new(item):
                items.append(item)
        return items, f"{len(items)} new posts"

    def platform(self):
        source = self.sources["official"]["platform"]
        items = []
        for date, text in parse_release_notes(self.web.text(source["url"], 400_000)):
            item = {"id": short_id("api", date, text), "date": date, "url": source["page"],
                    "title": "Claude Platform", "text": clean(text, 260, tags=False), "score": self.relevance.score(text)}
            item["score"] += 3 * bool(re.search(r"\bcan break\b|\bbreak(s|ing)?\b|retir|deprecat|no longer|return an error", text, re.I))
            if date >= self.since and self.new(item):
                items.append(item)
        items.sort(key=lambda item: -item["score"])
        shown = [item for item in items[:8] if item["score"] > 0]
        self.unlisted += [item["id"] for item in items]
        return shown, f"{len(items)} new notes, {len(shown)} listed"

    def model_table(self):
        source = self.sources["official"]["models"]
        self.models = parse_models(self.web.text(source["url"]), self.today.isoformat())
        return [], f"{len(self.models)} models"

    def _search(self, query, count):
        address = "https://api.github.com/search/repositories?" + urllib.parse.urlencode(
            {"q": query, "sort": "stars", "order": "desc", "per_page": count})
        found = self.web.json(address)
        return found.get("items") or [] if isinstance(found, dict) else []

    def _repository(self, repo, since_snapshot=None):
        """One repository as a news item, or None when it isn't worth a line."""
        name, stars, forks = str(repo.get("full_name")), int(repo.get("stargazers_count") or 0), int(repo.get("forks_count") or 0)
        created = str(repo.get("created_at"))[:10]
        about = clean(repo.get("description"), 170)
        if not about or repo.get("archived") or not re.fullmatch(r"[\w.-]+/[\w.-]+", name):
            return None
        text = " ".join([name, about, *map(str, repo.get("topics") or [])])
        tags = [tag for tag, pattern in self.words.items() if pattern.search(text)]
        special = [tag for tag in tags if tag in self.special]
        days = max(1, (self.today - dt.date.fromisoformat(created)).days)
        item = {"id": short_id("gh", name), "date": created, "url": "https://github.com/" + name,
                "title": name, "text": about, "stars": stars, "forks": forks, "stars_per_day": round(stars / days),
                "score": 4 * len(special) + math.log10(1 + stars / days) * 2}
        if tags:
            item["matches"] = tags
        # A project that people use gets copied: around 10 forks for every 100 stars.
        # Far below that, the stars may be bought, so it can't be recommended.
        if forks * 100 < stars:
            item["doubt"] = "almost no forks for its stars, so its popularity isn't verified"
            item["score"] -= 6
        if since_snapshot:
            item.update(since_snapshot)
        return item

    def github(self):
        month, quarter = self.today - dt.timedelta(days=30), self.today - dt.timedelta(days=90)
        searches = [(f"topic:{topic} created:>{month}", 25) for topic in self.sources["github_topics"]]
        searches += [(f"{self.known[tag]['words'][0]} claude in:name,description,topics created:>{quarter} stars:>=30", 10)
                     for tag in self.special[:3]]
        found, errors = {}, []
        with ThreadPoolExecutor(5) as pool:
            jobs = [pool.submit(self._search, *search) for search in searches]
            large = pool.submit(self._search, "topic:claude-code stars:>=3000", 100)
            for job in jobs:
                try:
                    for repo in job.result():
                        if repo.get("stargazers_count", 0) >= 30:
                            found[repo.get("full_name")] = self._repository(repo)
                except WebError as error:
                    errors.append(str(error))
            try:
                established = large.result()
            except WebError as error:
                established = []
                errors.append(str(error))
        if not found and errors:
            raise WebError(errors[0])

        items = [item for item in found.values() if item and self.new(item)]
        items.sort(key=lambda item: -item["score"])
        self.unlisted += [item["id"] for item in items]
        matching = [item for item in items if item.get("matches") and set(item["matches"]) & set(self.special)][:6]
        others = [item for item in items if item not in matching and "doubt" not in item][:4]
        shown = matching + others

        # Older repositories that take off: compare with the count saved last time.
        for repo in established:
            name, stars = str(repo.get("full_name")), int(repo.get("stargazers_count") or 0)
            before = self.state.stars.get(name)
            self.stars[name] = [self.today.isoformat(), stars]
            if before and name not in found:
                days = (self.today - dt.date.fromisoformat(before[0])).days
                gained = stars - before[1]
                if days < 5:
                    self.stars[name] = before  # too soon to compare: keep the older count
                elif gained >= 500 and gained >= 0.08 * before[1]:
                    item = self._repository(repo, {"id": short_id("gh", name, self.today.strftime("%Y-%m")),
                                                   "gained": f"{gained} stars in {days} days"})
                    if item and self.new(item):
                        shown.append(item)
        detail = f"{len(items)} new repositories, {len(shown)} listed"
        if not self.state.stars:
            detail += "; growth of older ones shows from the next scan on"
        return shown, detail + (f"; part of it failed: {errors[0]}" if errors else "")

    def directory(self):
        """Plugins offered by the marketplaces this computer knows that match its projects."""
        if self.inventory.available is None:
            raise WebError("`claude plugin list` didn't answer")
        installed = {plugin["id"] for plugin in self.inventory.plugins}
        items = []
        for plugin in self.inventory.available:
            name = str(plugin["pluginId"])
            self.catalog.append(name)
            if name in installed or name in self.state.catalog:
                continue
            title, about = clean(plugin.get("name"), 80), clean(plugin.get("description"), 170)
            hits = [tag for tag in self.special if tag in self.words and self.words[tag].search(title.replace("-", " ") + " " + about)]
            if not hits:
                continue
            source = plugin.get("source")
            url = source.get("url", "") if isinstance(source, dict) else ""
            repo = re.fullmatch(r"https://github\.com/([\w.-]+/[\w.-]+?)(?:\.git)?", url)
            in_title = sum(bool(self.words[tag].search(title.replace("-", " "))) for tag in hits)
            item = {"id": short_id("plugin", name), "date": None,
                    "url": "https://github.com/" + repo[1] if repo else "", "title": name, "text": about, "matches": hits,
                    "score": 3 * in_title + 2 * len(hits) + self.relevance_of_tag(hits[0])}
            if self.new(item):
                items.append((item, repo[1] if repo else None))
        items.sort(key=lambda pair: -pair[0]["score"])
        best = items[:14]
        self._add_stars(best)
        best = [pair for pair in best if pair[0].get("stars", 10) >= 10]  # below that nobody else uses it yet
        best.sort(key=lambda pair: (-min(pair[0].get("stars", 0), 50), -pair[0]["score"]))
        shown = [item for item, _ in best[:6]]
        return shown, f"{len(self.catalog)} plugins, {len(items)} new ones match these projects, {len(shown)} listed"

    def relevance_of_tag(self, tag):
        return 2 if self.tags.index(tag) < 3 else 0

    def _add_stars(self, pairs):
        """Stars of the best matches, asked for in groups to stay inside GitHub's limit."""
        repos = [repo for _, repo in pairs if repo]
        for start in range(0, len(repos), 7):
            try:
                counts = {str(r.get("full_name")).lower(): r for r in
                          self._search(" ".join("repo:" + repo for repo in repos[start:start + 7]), 10)}
            except WebError:
                return
            for item, repo in pairs:
                if repo and repo.lower() in counts:
                    item["stars"] = int(counts[repo.lower()].get("stargazers_count") or 0)

    def hacker_news(self):
        stamp = int(dt.datetime.fromisoformat(self.since).replace(tzinfo=dt.timezone.utc).timestamp())
        items = {}
        for query in self.sources["hacker_news"]:
            address = "https://hn.algolia.com/api/v1/search?" + urllib.parse.urlencode(
                {"query": query, "tags": "story", "numericFilters": f"created_at_i>{stamp},points>=40", "hitsPerPage": 20})
            for hit in self.web.json(address).get("hits") or []:
                number = str(hit.get("objectID"))
                if not number.isdigit():
                    continue
                item = {"id": short_id("hn", number), "date": str(hit.get("created_at"))[:10],
                        "url": "https://news.ycombinator.com/item?id=" + number, "title": clean(hit.get("title"), 160),
                        "text": clean(hit.get("url"), 160), "points": int(hit.get("points") or 0),
                        "score": int(hit.get("points") or 0) / 100}
                if self.new(item):
                    items[number] = item
        shown = sorted(items.values(), key=lambda item: -item["score"])[:6]
        self.unlisted += [item["id"] for item in items.values()]
        return shown, f"{len(items)} stories with 40 points or more, {len(shown)} listed"

    def bluesky(self):
        people = [person for person in load_data("people.json")["people"] if person.get("bluesky")]
        if not people:
            raise WebError("nobody on the list has an account there")
        def posts(person):
            address = "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?" + urllib.parse.urlencode(
                {"actor": person["bluesky"], "limit": 40, "filter": "posts_no_replies"})
            out = []
            for entry in self.web.json(address).get("feed") or []:
                post, record = entry.get("post") or {}, (entry.get("post") or {}).get("record") or {}
                key = str(post.get("uri", "")).rsplit("/", 1)[-1]
                date, text = str(record.get("createdAt"))[:10], str(record.get("text") or "")
                if entry.get("reason") or date < self.since or not ABOUT_AI.search(text) or not re.fullmatch(r"\w+", key):
                    continue
                likes = int(post.get("likeCount") or 0)
                out.append({"id": short_id("post", key), "date": date,
                            "url": f"https://bsky.app/profile/{person['bluesky']}/post/{key}",
                            "title": f"{person['name']} ({person['who']})", "text": clean(text, 280), "likes": likes,
                            "score": math.log10(1 + likes) * 2 + self.relevance.score(text)})
            return out

        total, best, errors = 0, [], []
        with ThreadPoolExecutor(6) as pool:
            for job in [pool.submit(posts, person) for person in people]:
                try:
                    theirs = sorted((item for item in job.result() if self.new(item)), key=lambda item: -item["score"])
                except WebError as error:
                    errors.append(str(error))
                    continue
                total += len(theirs)
                best += theirs[:3]  # someone who writes every day doesn't push the rest out
                self.unlisted += [item["id"] for item in theirs]
        if errors and len(errors) == len(people):
            raise WebError(errors[0])
        best = sorted(best, key=lambda item: -item["score"])[:8]
        return best, f"{len(people) - len(errors)} of {len(people)} people answered, {total} new posts, {len(best)} listed"

    def gather(self):
        """({source: items}, coverage) with every source asked at the same time."""
        jobs = [("Claude model retirement table", self.model_table), ("Claude Code changelog", self.changelog),
                ("claude.dev", self.blog), ("Plugin directory", self.directory), ("GitHub", self.github),
                ("Hacker News", self.hacker_news), ("Bluesky", self.bluesky)]
        if "claude api" in self.tags:
            jobs.insert(2, ("Claude Platform release notes", self.platform))
        items, coverage = {}, []
        with ThreadPoolExecutor(len(jobs)) as pool:
            for name, job in [(name, pool.submit(work)) for name, work in jobs]:
                try:
                    found, detail = job.result()
                    if found:
                        items[name] = found
                    coverage.append({"source": name, "ok": True, "detail": detail})
                except WebError as error:
                    coverage.append({"source": name, "ok": False, "detail": str(error)})
        return items, coverage
