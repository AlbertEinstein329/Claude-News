"""Posts on X: the searches that the scout runs, and the check of the addresses it brings back.

The date is inside the post's number. Existence, author and text come from
publish.x.com, X's own free service for showing posts on other sites.
"""

import collections
import datetime as dt
import html
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from .common import ABOUT_AI, MONTHS, clean, load_data, now, short_id
from .web import WebError

ADDRESS = re.compile(r"(?:https?://(?:www\.|mobile\.)?(?:x|twitter)\.com/)?(\w{1,20})/(?:status(?:es)?/)?(\d{12,20})(?:[/?#].*)?")
SEARCH_DELAY_DAYS = 10  # web search finds some posts days late, so look further back than the last scan
FIRST_POST = 1288834974657  # X counts time from here, in milliseconds
MOST_CHECKED, MOST_SHOWN = 200, 40


def oldest(since):
    return dt.date.fromisoformat(since) - dt.timedelta(days=SEARCH_DELAY_DAYS)


def posted_on(number):
    """The day a post came out, from its number."""
    return dt.datetime.fromtimestamp(((int(number) >> 22) + FIRST_POST) / 1000, dt.timezone.utc).date()


def people_for_this_scan(people):
    """Those marked `always` and half of the others. The halves take turns every week, which keeps a scan cheap."""
    people = [person for person in people if person.get("x")]
    others = [person for person in people if not person.get("always")]
    return [person for person in people if person.get("always")] + others[now().date().toordinal() // 7 % 2::2]


def brief(since):
    """Everything the scout is told: public names and a month. Nothing about this computer.

    The name, the account and the month find the newest posts. Adding a topic
    finds old posts about that topic instead: in a test in December 2026, 12
    recent posts from 20 people with topics and 70 from 14 without them.
    """
    start, today = oldest(since), now().date()
    first = (int(dt.datetime(start.year, start.month, start.day, tzinfo=dt.timezone.utc).timestamp() * 1000) - FIRST_POST) << 22
    days = collections.Counter((day.year, day.month) for day in (start + dt.timedelta(n) for n in range((today - start).days + 1)))
    year, month = max(days, key=lambda one: (days[one], one))
    month = f"{next(name for name, number in MONTHS.items() if number == month)} {year}"
    return f"Lowest number: {first}\nSearches:\n" + "\n".join(
        f"{person['name']} @{person['x']} {month}" for person in people_for_this_scan(load_data("people.json")["people"]))


class LeftOut(Exception):
    """Why a post can't go in the report."""


def confirm(address, people, web, state, since):
    """The post with its date and its text as X shows it. Raises LeftOut."""
    match = ADDRESS.fullmatch(address)
    if not match:
        raise LeftOut("not the address of a post")
    handle, number = match[1], match[2]
    person, date = people.get(handle.lower()), posted_on(number)
    post = {"id": short_id("post", number), "date": date.isoformat(), "url": f"https://x.com/{handle}/status/{number}"}
    if not person:
        raise LeftOut("written by someone who isn't on the list")
    if post["id"] in state.seen or post["id"] in state.rejected:
        raise LeftOut("already looked at in an earlier scan")
    if not oldest(since) <= date <= now().date():
        raise LeftOut("outside the dates of this scan")
    try:
        shown = web.json("https://publish.x.com/oembed?" + urllib.parse.urlencode(
            {"url": post["url"], "omit_script": "true", "dnt": "true"}))
    except WebError as error:
        raise LeftOut("deleted, or it never existed" if "404" in str(error) else f"X didn't answer: {error}") from None
    if str(shown.get("author_url", "")).rstrip("/").rsplit("/", 1)[-1].lower() != handle.lower():
        raise LeftOut("X says that someone else wrote it")
    words = re.search(r"<p[^>]*>(.*?)</p>", str(shown.get("html", "")), re.S)
    text = clean(html.unescape(re.sub(r"<br\s*/?>", " ", words[1])) if words else "", 400)
    text = re.sub(r"\s*pic\.twitter\.com/\w+", "", text)
    if text.startswith("@") or len(re.sub(r"\S*t\.co/\S*|@\w+", "", text).strip()) < 30:
        raise LeftOut("a reply, or a link without text")
    if not person.get("always") and not ABOUT_AI.search(text):
        raise LeftOut("about something else")
    return {**post, "who": f"{person['name']} ({person['who']})", "text": text}


def check(addresses, web, state, since):
    """{posts, left_out, coverage}: those that X confirms, newest first, and how many didn't pass and why."""
    people = {person["x"].lower(): person for person in load_data("people.json")["people"] if person.get("x")}
    posts, left_out = {}, collections.Counter()

    def one(address):
        try:
            return confirm(address, people, web, state, since)
        except LeftOut as reason:
            return str(reason)

    with ThreadPoolExecutor(8) as pool:
        for found in pool.map(one, dict.fromkeys(address.strip(" ,") for address in addresses[:MOST_CHECKED])):
            if isinstance(found, str):
                left_out[found] += 1
            else:
                posts[found["id"]] = found
    shown = sorted(posts.values(), key=lambda post: post["date"], reverse=True)[:MOST_SHOWN]
    silent = [reason for reason in left_out if reason.startswith("X didn't answer")]
    detail = f"{len(shown)} recent posts of {len({post['who'] for post in shown})} people confirmed" + (f". {silent[0]}" if silent else "")
    return {"posts": shown, "left_out": dict(left_out), "coverage": {"source": "X", "ok": not silent, "detail": detail}}
