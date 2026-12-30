"""What earlier scans already told, so that nothing is told twice.

state.json           what was seen, turned down or is still open
state.previous.json  the same, before the last report: `collect --again` starts from it
pending.json         what the last `collect` found, until `commit` accepts it
"""

import datetime as dt
import shutil
from pathlib import Path

from .common import now, read_json, write_json

FIRST_LOOK_DAYS = 14
LONGEST_LOOK_DAYS = 60
FORGET_AFTER_DAYS = 400


class State:
    def __init__(self, folder, again=False):
        self.folder, self.again = Path(folder), again
        previous = self.folder / "state.previous.json"
        data = read_json(previous if again else self.folder / "state.json") or {}
        self.last_scan = data.get("last_scan")        # when the last report came out
        self.version = data.get("version")            # newest Claude Code version already told
        self.seen = data.get("seen") or {}            # news id: date
        self.open = data.get("open") or {}            # finding id: date it was first told
        self.rejected = data.get("rejected") or {}    # id: {date, title}. Never told again
        self.stars = data.get("stars") or {}          # repository: [date, stars]
        self.catalog = set(data.get("catalog") or ())
        if again:
            # What the user turned down after that report stays turned down.
            self.rejected = {**self.rejected, **((read_json(self.folder / "state.json") or {}).get("rejected") or {})}

    @classmethod
    def of_this_scan(cls, folder):
        """The state that the scan in progress started from, also when it repeats the last report."""
        pending = read_json(Path(folder) / "pending.json") or {}
        return cls(folder, again=bool(pending.get("again")))

    @property
    def first(self):
        return self.last_scan is None

    def since(self):
        """Look back to the last report, with a day to spare. Two weeks the first time."""
        today = now().date()
        if self.first:
            return (today - dt.timedelta(days=FIRST_LOOK_DAYS)).isoformat()
        last = dt.date.fromisoformat(self.last_scan[:10]) - dt.timedelta(days=1)
        return max(last, today - dt.timedelta(days=LONGEST_LOOK_DAYS)).isoformat()

    def save_pending(self, news, findings, version, stars, catalog):
        write_json(self.folder / "pending.json", {
            "at": now().isoformat(timespec="seconds"), "again": self.again, "version": version, "stars": stars, "catalog": catalog,
            "news": news, "findings": findings})

    def add_pending(self, news):
        """News that turned up after `collect`, such as posts."""
        pending = read_json(self.folder / "pending.json")
        if pending and news:
            pending["news"].update(news)
            write_json(self.folder / "pending.json", pending)

    def commit(self, told):
        """The report with the ids in `told` is about to come out. Returns the ids that nobody knows."""
        pending = read_json(self.folder / "pending.json")
        if not pending:
            return None
        today = now().date().isoformat()
        titles = {**pending["news"], **pending["findings"]}
        unknown = [item for item in told if item not in titles]
        if self.again:
            pass  # state.previous.json already holds what came before the report that is being repeated
        elif (self.folder / "state.json").exists():
            shutil.copyfile(self.folder / "state.json", self.folder / "state.previous.json")
        else:
            write_json(self.folder / "state.previous.json", {})
        limit = (now().date() - dt.timedelta(days=FORGET_AFTER_DAYS)).isoformat()
        seen = {**{key: date for key, date in self.seen.items() if date > limit}, **dict.fromkeys(pending["news"], today)}
        # A finding stays open while the scans keep finding it.
        still = {key: self.open[key] for key in pending["findings"] if key in self.open}
        write_json(self.folder / "state.json", {
            "last_scan": pending["at"], "version": pending["version"] or self.version, "seen": seen,
            "open": {**{key: today for key in told if key in pending["findings"]}, **still},
            "rejected": self.rejected, "stars": pending["stars"] or self.stars,
            "catalog": pending["catalog"] or sorted(self.catalog),
        })
        return unknown

    def reject(self, ids):
        """The user doesn't want to hear about these again. Returns {id: title}."""
        file = self.folder / "state.json"
        data, pending = read_json(file) or {}, read_json(self.folder / "pending.json") or {}
        titles = {**(pending.get("news") or {}), **(pending.get("findings") or {})}
        rejected = data.setdefault("rejected", {})
        for item in ids:
            rejected[item] = {"date": now().date().isoformat(), "title": titles.get(item, "")}
            (data.get("open") or {}).pop(item, None)
        write_json(file, data)
        return {item: rejected[item]["title"] for item in ids}
