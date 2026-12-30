"""Posts on X: what the scout is asked to look for, and the check of what it brings back.

The date is inside the post's number. Existence, author and text come from
publish.x.com, X's own free service for showing posts on other sites.
"""

import datetime as dt
import html
import re
import urllib.parse

from .common import clean, load_data, now, short_id
from .web import WebError

ADDRESS = re.compile(r"https?://(?:www\.|mobile\.)?(?:x|twitter)\.com/(\w{1,20})/status(?:es)?/(\d{12,20})(?:[/?#].*)?")
SEARCH_DELAY_DAYS = 10  # web search finds posts days late, so look further back than the last scan
FIRST_POST = 1288834974657  # X counts time from here, in milliseconds


def oldest(since):
    return (dt.date.fromisoformat(since) - dt.timedelta(days=SEARCH_DELAY_DAYS)).isoformat()


def posted_on(number):
    """The day a post came out, from its number."""
    return dt.datetime.fromtimestamp(((int(number) >> 22) + FIRST_POST) / 1000, dt.timezone.utc).date().isoformat()


def people_for_this_scan(people):
    """Those marked `always` and half of the others. The halves take turns every week, which keeps a scan cheap."""
    people = [person for person in people if person.get("x")]
    others = [person for person in people if not person.get("always")]
    return [person for person in people if person.get("always")] + others[now().date().toordinal() // 7 % 2::2]


def brief(tags, since):
    """All that the scout learns: public people, dates and tags of the closed list. Nothing else about this computer."""
    known, start = load_data("tags.json")["tags"], oldest(since)
    first = (int(dt.datetime.fromisoformat(start + "T00:00:00+00:00").timestamp() * 1000) - FIRST_POST) << 22
    topics = ["Claude Code", "skills", "subagents", "MCP", "new Claude models"] + [known[tag]["words"][0] for tag in tags[:6]]
    people = [f"- {person['name']} @{person['x']} ({person['who']})" for person in people_for_this_scan(load_data("people.json")["people"])]
    return (f"Dates: {start} to {now().date().isoformat()}. In an x.com address, that means a post number of {first} or higher.\n"
            f"Topics: {', '.join(topics)}.\nPeople:\n" + "\n".join(people))


def check(address, web, state, since):
    match = ADDRESS.fullmatch(address.strip())
    if not match:
        return {"url": address[:200], "ok": False, "why": "it isn't the address of a post on X"}
    handle, number = match[1], match[2]
    people = {person["x"].lower(): person for person in load_data("people.json")["people"] if person.get("x")}
    person = people.get(handle.lower())
    post = {"id": short_id("post", number), "url": f"https://x.com/{handle}/status/{number}", "ok": False}
    if not person:
        return {**post, "why": f"@{handle} isn't on the list of verified people"}
    post.update(who=f"{person['name']} ({person['who']})", date=posted_on(number))
    if post["id"] in state.seen or post["id"] in state.rejected:
        return {**post, "why": "already told in an earlier report"}
    if not oldest(since) <= post["date"] <= now().date().isoformat():
        return {**post, "why": f"it is from {post['date']}, outside the dates of this scan"}
    try:
        shown = web.json("https://publish.x.com/oembed?" + urllib.parse.urlencode(
            {"url": post["url"], "omit_script": "true", "dnt": "true"}))
    except WebError as error:
        gone = "404" in str(error)
        return {**post, "why": "it doesn't exist or was deleted" if gone else f"X couldn't confirm it ({error}), so don't recommend it"}
    author = str(shown.get("author_url", "")).rstrip("/").rsplit("/", 1)[-1]
    if author.lower() != handle.lower():
        return {**post, "why": f"X says that @{author} wrote it"}
    words = re.search(r"<p[^>]*>(.*?)</p>", str(shown.get("html", "")), re.S)
    text = html.unescape(re.sub(r"<br\s*/?>", " ", words[1])) if words else ""
    return {**post, "ok": True, "text": clean(text, 400)}
