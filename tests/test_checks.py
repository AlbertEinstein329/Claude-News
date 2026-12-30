import json
import unittest
from unittest import mock

import fake_pc
from fake_pc import FakePcCase, skill, write
from radar_lib import checks, news
from radar_lib.common import Pc
from radar_lib.inventory import Inventory
from radar_lib.state import State
from radar_lib.web import Web, WebError

SHOP = "~/work/" + fake_pc.PRIVATE_NAMES[0]
ORIGINAL = (fake_pc.FEEDS / "raw.githubusercontent.com/example/skills/HEAD/skills/page-design/SKILL.md").read_text(encoding="utf-8")


class ChecksCase(FakePcCase):
    def setUp(self):
        super().setUp()
        self.web = Web()
        self.saved = {}  # extra pages for one test: {address start: text or WebError}
        real = self.web.text

        def text(address, *rest):
            for start, answer in self.saved.items():
                if address.startswith(start):
                    if isinstance(answer, WebError):
                        raise answer
                    return answer
            return real(address, *rest)

        self.web.text = text

    def run_checks(self):
        state = State(self.data)
        inventory = Inventory(Pc()).take()
        found = news.News(self.web, inventory, state, state.since(), "Linux")
        found.model_table()
        found.changelog()
        findings, self.coverage = checks.run(inventory, found, self.web, state)
        return findings

    def add_clutter(self):
        """Five more skills that nobody uses, with long descriptions."""
        for number in range(5):
            skill(self.pc["config"] / "skills", f"clutter-{number}", "Does something. " * 40)

    def kind(self, kind):
        return [item for item in self.run_checks() if item["kind"] == kind]


class Models(ChecksCase):
    def test_a_retired_model_in_the_code(self):
        found = self.kind("retired-model")
        self.assertEqual(len(found), 1, found)
        self.assertEqual(found[0]["where"], [SHOP + "/src/lib/ai.ts:3"])
        self.assertEqual(found[0]["replace_with"], ["claude-sonnet-5-6"])
        self.assertIn("claude-sonnet-4-20250514 was retired on 2026-06-15", found[0]["what"])
        self.assertIn("fail", found[0]["what"])
        self.assertTrue(found[0]["sure"])

    def test_the_other_ways_to_write_a_model(self):
        write(self.pc["clean"] / "main.py", "A = 'claude-sonnet-4-0'\nB = 'claude-opus-4-1'\nC = 'claude-opus-4-5'\nD = 'claude-opus-5-6'\n")
        found = {item["what"].split(" ")[0]: item for item in self.kind("retired-model") if "tidy" in item["where"][0]}
        self.assertEqual(set(found), {"claude-sonnet-4-20250514", "claude-opus-4-1-20250805", "claude-opus-4-5-20251101"})
        self.assertIn("is retired on 2027-01-22, in 23 days", found["claude-opus-4-5-20251101"]["what"])

    def test_a_model_named_only_in_tests_is_not_reported(self):
        write(self.pc["clean"] / "tests" / "test_ai.py", "'claude-3-opus-20240229'")
        self.assertFalse([item for item in self.kind("retired-model") if "tidy" in str(item)])

    def test_in_settings_it_does_not_talk_about_the_api(self):
        write(self.pc["config"] / "settings.json", '{"model": "claude-opus-4-1"}')
        found = [item for item in self.kind("retired-model") if item["in"] == ["settings"]]
        self.assertEqual(found[0]["what"], "claude-opus-4-1-20250805 was retired on 2026-08-05")


class Plugins(ChecksCase):
    def test_versions_are_compared_as_numbers(self):
        found = self.kind("outdated-plugin")
        self.assertEqual([item["what"] for item in found], ["plugin db-helper@example-market is at 1.2.0 and 1.10.0 is out"])
        self.assertEqual(found[0]["fix"], "claude plugin update db-helper@example-market")


class CopiedSkills(ChecksCase):
    def skill_from(self, **lock):
        entry = {"source": "example/skills", "sourceType": "github", "skillPath": "skills/page-design/SKILL.md",
                 "updatedAt": "2026-09-01T00:00:00.000Z", **lock}
        write(self.home / ".agents" / ".skill-lock.json", json.dumps({"version": 3, "skills": {"page-design": entry}}))

    def test_the_original_changed(self):
        found = self.kind("changed-original")
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0]["date"], found[0]["edited_here"], found[0]["sure"]), ("2026-12-05", "not known", True))
        self.assertEqual(found[0]["url"], "https://github.com/example/skills/blob/HEAD/skills/page-design/SKILL.md")
        self.assertEqual(found[0]["changes"], ["- Old advice.", "+ New advice.", "+ - Start from the content, not from a template."])
        self.assertEqual(self.coverage[0]["detail"], "1 of 1 copied skills compared with their original")

    def test_the_same_text_with_other_line_ends_is_not_a_change(self):
        write(self.pc["config"] / "skills" / "page-design" / "SKILL.md", ORIGINAL.replace("\n", "  \r\n"))
        self.assertEqual(self.kind("changed-original"), [])

    def test_a_copy_newer_than_the_original(self):
        self.skill_from(updatedAt="2026-12-20T00:00:00.000Z")
        self.assertEqual(self.kind("changed-original"), [])

    def test_with_a_known_commit_it_tells_who_changed_what(self):
        address = "https://raw.githubusercontent.com/example/skills/abc123/skills/page-design/SKILL.md"
        mine = (self.pc["config"] / "skills" / "page-design" / "SKILL.md").read_text(encoding="utf-8")
        self.skill_from(commit="abc123")
        self.saved[address] = mine
        self.assertEqual(self.kind("changed-original")[0]["edited_here"], "no")
        self.saved[address] = "---\nname: page-design\n---\nThe first version.\n"
        self.assertTrue(self.kind("changed-original")[0]["edited_here"].startswith("yes"))
        self.saved[address] = ORIGINAL  # the original didn't move, only this copy was edited
        self.assertEqual(self.kind("changed-original"), [])

    def test_an_original_that_cannot_be_found_says_nothing(self):
        self.skill_from(skillPath="skills/renamed/SKILL.md")
        self.assertEqual(self.kind("changed-original"), [])

    def test_no_answer_goes_to_the_coverage(self):
        self.saved["https://raw.githubusercontent.com/"] = WebError("no connection")
        self.assertEqual(self.kind("changed-original"), [])
        self.assertEqual((self.coverage[0]["ok"], self.coverage[0]["detail"]),
                         (False, "0 of 1 copied skills compared with their original: no connection"))


class UnusedAndOlder(ChecksCase):
    def test_skills_without_use(self):
        self.assertEqual(self.kind("unused-skills"), [])  # one with a short description isn't worth a point
        self.add_clutter()
        found = self.kind("unused-skills")[0]
        self.assertEqual((found["places"], found["where"][0]), (6, "~/.claude/skills/clutter-0/SKILL.md"))

    def test_without_counts_it_does_not_accuse(self):
        self.add_clutter()
        record = json.loads((self.home / ".claude.json").read_text(encoding="utf-8"))
        del record["skillUsage"]
        write(self.home / ".claude.json", json.dumps(record))
        self.assertEqual(self.kind("unused-skills"), [])

    def test_a_new_skill_gets_time(self):
        self.add_clutter()
        skill(self.pc["config"] / "skills", "brand-new", days_old=3)
        self.assertNotIn("brand-new", str(self.kind("unused-skills")))

    def test_a_new_model_points_at_what_was_written_before_it(self):
        found = self.kind("new-model")
        self.assertIn("claude-opus-5-6 came out on 2026-12-21", found[0]["what"])
        self.assertEqual(found[0]["where"][0], "~/.claude/skills/commit-notes/SKILL.md")  # the most used one first
        self.assertTrue(found[0]["guide"].endswith("/prompting-claude-opus-5-6"))

    def test_a_model_without_a_guide(self):
        with mock.patch("radar_lib.checks.GUIDES", "https://platform.claude.com/docs/en/nowhere/prompting-"):
            self.assertNotIn("guide", self.kind("new-model")[0])

    def test_nothing_old_nothing_to_say(self):
        import os
        for path in self.home.rglob("*.md"):
            fake_pc.age(path, 1)
        with mock.patch("radar_lib.inventory.refs.git", return_value=""):
            self.assertEqual(self.kind("new-model"), [], os.listdir(self.home))


class Memory(ChecksCase):
    def test_rejected_and_open(self):
        first = self.run_checks()
        self.assertEqual({item["status"] for item in first}, {"new"})
        write(self.data / "state.json", json.dumps({
            "last_scan": "2026-12-23T12:00:00+00:00", "rejected": {first[0]["id"]: {}}, "open": {first[1]["id"]: "2026-12-23"}}))
        second = {item["id"]: item["status"] for item in self.run_checks()}
        self.assertNotIn(first[0]["id"], second)
        self.assertEqual(second[first[1]["id"]], "open since 2026-12-23")

    def test_the_most_serious_goes_first(self):
        self.add_clutter()
        self.assertEqual([item["kind"] for item in self.run_checks()], [
            "retired-model", "new-model", "missing-path", "changed-original", "outdated-plugin", "unused-skills"])


if __name__ == "__main__":
    unittest.main()
