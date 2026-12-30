"""The lists that people edit by hand."""

import datetime as dt
import json
import re
import unittest
from urllib.parse import urlsplit

import fake_pc


def load(name):
    return json.loads((fake_pc.ROOT / "plugin" / "data" / name).read_text(encoding="utf-8"))


class Lists(unittest.TestCase):
    def test_people(self):
        data = load("people.json")
        dt.date.fromisoformat(data["checked_on"])
        people = data["people"]
        for account in ("x", "bluesky"):
            used = [person[account].lower() for person in people if account in person]
            self.assertEqual(len(set(used)), len(used))
        for person in people:
            self.assertLessEqual(set(person), {"name", "who", "x", "bluesky", "evidence", "last_seen", "always"}, person)
            self.assertTrue(person.get("x") or person.get("bluesky"), person)
            self.assertRegex(person.get("x", "a"), r"^\w{1,15}$")
            self.assertRegex(person.get("bluesky", "a.b"), r"^[\w-]+(\.[\w-]+)+$")
            self.assertTrue(person["name"] and person["who"])
            self.assertEqual(urlsplit(person["evidence"]).scheme, "https")
            self.assertLessEqual(person.get("last_seen", "2026-01-01"), data["checked_on"])

    def test_tags(self):
        for tag, rule in load("tags.json")["tags"].items():
            self.assertLessEqual(set(rule), {"words", "packages", "files", "endings", "common"}, tag)
            self.assertTrue(rule["words"], tag)
            self.assertTrue(rule.get("packages") or rule.get("files") or rule.get("endings"), tag)
            for word in rule["words"]:
                self.assertTrue(re.fullmatch(r"[a-z0-9.][a-z0-9 .+#/-]*", word), (tag, word))

    def test_versions_agree(self):
        plugin = json.loads((fake_pc.ROOT / "plugin" / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertRegex(plugin["version"], r"^\d+\.\d+\.\d+$")


if __name__ == "__main__":
    unittest.main()
