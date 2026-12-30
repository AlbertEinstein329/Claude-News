"""Checks a post on X before anyone is told about it: who wrote it, when, and that it exists.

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
SEARCH_DELAY_DAYS = 10  # web search finds posts about a week late, so look further back than the last scan


def oldest(since):
    return (dt.date.fromisoformat(since) - dt.timedelta(days=SEARCH_DELAY_DAYS)).isoformat()


def posted_on(number):
    """The day a post came out, from its number."""
    stamp = ((int(number) >> 22) + 1288834974657) / 1000
    return dt.datetime.fromtimestamp(stamp, dt.timezone.utc).date().isoformat()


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
