"""The commands as the skill runs them: another process, with its output read as JSON."""

import json
import os
import subprocess
import sys
import unittest

import fake_pc
from fake_pc import FakePcCase, skill, write

RADAR = str(fake_pc.SCRIPTS / "radar.py")
POST = "https://x.com/ana_example/status/2136763952133046272"


class RadarCase(FakePcCase):
    def radar(self, *arguments, folder=None, **settings):
        done = subprocess.run([sys.executable, RADAR, *map(str, arguments)], cwd=str(folder or self.home), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, env={**os.environ, **settings})
        self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8", "replace"))
        self.printed = done.stdout.decode("utf-8")
        return json.loads(self.printed)

    def collect(self, *more, **settings):
        return self.radar("collect", "--data", self.data, *more, **settings)

    def ids(self, report):
        return [item["id"] for item in report["findings"]] + [item["id"] for group in report["news"].values() for item in group]


class Collect(RadarCase):
    def test_the_whole_report(self):
        report = self.collect()
        self.assertEqual(report["scan"]["news_since"], "2026-12-16")
        self.assertTrue(report["scan"]["first_scan"])
        self.assertEqual(len(report["findings"]), 5)
        self.assertEqual([p["path"] for p in report["setup"]["projects"]],
                         ["~/work/" + fake_pc.PRIVATE_NAMES[0], "~/games/orbit", "~/work/tidy"])
        self.assertFalse([item for item in report["findings"] if "orbit" in str(item) or "tidy" in str(item)])
        self.assertLess(len(self.printed), 28_000)

    def test_nothing_secret_is_printed_or_kept(self):
        self.collect()
        self.radar("commit", "--data", self.data)
        kept = "".join(path.read_text(encoding="utf-8") for path in self.data.iterdir())
        for secret in fake_pc.SECRETS:
            self.assertNotIn(secret, self.printed + kept)

    def test_the_scout_learns_only_public_words(self):
        brief = self.collect()["scout_brief"]
        self.assertIn("\nBoris Cherny @bcherny December 2026\n", brief)
        for word in (*fake_pc.PRIVATE_NAMES, *fake_pc.SECRETS, "orbit", "tidy", "commit-notes", "unity", "react", "/", "~", "\\"):
            self.assertNotIn(word, brief)

    def test_everybody_is_searched_within_two_weeks(self):
        people = json.loads((fake_pc.ROOT / "plugin" / "data" / "people.json").read_text(encoding="utf-8"))["people"]
        briefs = []
        for moment in ("2026-12-30T12:00:00", "2027-01-06T12:00:00"):
            self.at(moment)
            briefs.append(self.collect()["scout_brief"])
        for person in [person for person in people if person.get("x")]:
            times = sum(f"@{person['x']} " in brief for brief in briefs)
            self.assertEqual(times, 2 if person.get("always") else 1, person)

    def test_a_large_setup_still_fits(self):
        for number in range(160):
            skill(self.pc["config"] / "skills", f"skill-with-a-rather-long-name-{number}", "Does something. " * 12,
                  "Read `references/gone.md`.\n", days_old=300)
        report = self.collect()
        self.assertLess(len(self.printed), 28_000)
        self.assertIn("Left out to keep this short", " ".join(report["notes"]))
        self.assertEqual(report["findings"][0]["kind"], "retired-model")

    def test_an_empty_computer(self):
        empty = self.data.parent / "empty"
        empty.mkdir()
        report = self.collect(EVAL_RADAR_HOME=str(empty))
        self.assertEqual((report["findings"], report["setup"]["projects"]), ([], []))
        self.assertTrue(report["news"]["claude.dev"])

    def test_text_in_other_alphabets_on_an_old_console(self):
        write(self.pc["shop"] / "package.json", '{"dependencies": {"react": "19"}}')
        skill(self.pc["config"] / "skills", "设计", "Diseño de páginas ✨")
        self.collect(PYTHONIOENCODING="ascii", LC_ALL="C", PYTHONUTF8="0")
        self.assertIn("设计", self.printed)

    def test_a_file_name_that_is_not_text(self):
        try:
            with open(os.fsencode(self.pc["clean"]) + b"/caf\xe9.py", "w") as file:
                file.write("'claude-sonnet-4-20250514'")
        except (OSError, UnicodeError):
            self.skipTest("this system doesn't allow such names")
        self.assertIn("caf?.py", str(self.collect()["findings"]))
        self.radar("commit", "--data", self.data)

    def test_files_in_the_current_folder_are_not_run(self):
        folder = self.data.parent / "trap"
        write(folder / "json.py", "raise SystemExit('the wrong json was loaded')\n")
        write(folder / "radar_lib" / "__init__.py", "raise SystemExit('the wrong package was loaded')\n")
        self.radar("collect", "--data", self.data, folder=folder)


class Remember(RadarCase):
    def test_a_second_scan_right_after_has_nothing_new(self):
        first = self.collect()
        self.assertEqual(self.radar("commit", "--data", self.data, *self.ids(first)), {"remembered": len(self.ids(first))})
        second = self.collect()
        self.assertEqual(second["news"], {})
        self.assertEqual({item["status"] for item in second["findings"]}, {"open since 2026-12-30"})
        self.assertFalse(second["scan"]["first_scan"])

    def test_without_commit_nothing_is_lost(self):
        self.assertEqual(self.ids(self.collect()), self.ids(self.collect()))

    def test_the_last_report_can_be_repeated_as_often_as_wanted(self):
        first = self.ids(self.collect())
        self.radar("commit", "--data", self.data, *first)
        for _ in range(3):
            self.assertEqual(self.ids(self.collect("--again")), first)
            self.radar("commit", "--data", self.data, *first)
        self.assertEqual(self.collect()["news"], {})

    def test_what_the_user_rejects_never_comes_back(self):
        first = self.collect()
        self.radar("commit", "--data", self.data, *self.ids(first))
        path = next(item for item in first["findings"] if item["kind"] == "missing-path")
        answer = self.radar("reject", "--data", self.data, path["id"])
        self.assertIn("src/utils/format.ts", answer["never_again"][path["id"]])
        self.assertNotIn(path["id"], self.ids(self.collect()))
        self.assertNotIn(path["id"], self.ids(self.collect("--again")))
        self.radar("commit", "--data", self.data)
        self.assertNotIn(path["id"], self.ids(self.collect()))

    def test_a_solved_problem_disappears_and_a_new_note_arrives(self):
        self.radar("commit", "--data", self.data, *self.ids(self.collect()))
        write(self.pc["shop"] / "src" / "lib" / "ai.ts", "export const MODEL = 'claude-sonnet-5-6'\n")
        self.at("2027-01-06T12:00:00")
        report = self.collect()
        self.assertNotIn("retired-model", {item["kind"] for item in report["findings"]})
        self.assertEqual(report["scan"]["news_since"], "2026-12-29")

    def test_after_a_long_break_it_looks_back_two_months(self):
        self.radar("commit", "--data", self.data, *self.ids(self.collect()))
        self.at("2027-09-01T12:00:00")
        report = self.collect()
        self.assertEqual(report["scan"]["news_since"], "2027-07-03")
        self.assertTrue([note for note in report["notes"] if "people and sources" in note])

    def test_commit_needs_a_scan(self):
        self.assertIn("run collect first", self.radar("commit", "--data", self.data)["error"])
        self.collect()
        self.assertEqual(self.radar("commit", "--data", self.data, "cc-00000000")["unknown_ids"], ["cc-00000000"])


class Posts(RadarCase):
    """Uses a copy of the plugin with a made-up list of people."""

    def setUp(self):
        super().setUp()
        import shutil
        copy = self.data.parent / "plugin"
        shutil.copytree(fake_pc.ROOT / "plugin", copy, ignore=shutil.ignore_patterns("__pycache__"))
        write(copy / "data" / "people.json", json.dumps({"checked_on": "2026-12-30", "people": [
            {"name": "Ana Example", "who": "Example Labs", "x": "ana_example"},
            {"name": "Blue Only", "who": "independent", "bluesky": "blue.example"}]}))
        global RADAR
        before, RADAR = RADAR, str(copy / "scripts" / "radar.py")
        self.addCleanup(globals().update, RADAR=before)

    def check(self, *addresses):
        return self.radar("posts", "--data", self.data, *addresses)

    def test_a_real_post(self):
        result = self.check(POST, POST + "?s=20", "ana_example/2136763952133046272")
        self.assertEqual(result["posts"], [{
            "id": result["posts"][0]["id"], "date": "2026-12-26", "url": POST, "who": "Ana Example (Example Labs)",
            "text": "Skills under 100 lines work best with Opus 5.6. Delete & retry t.co/x"}])
        self.assertEqual((result["left_out"], result["coverage"]["ok"]), ({}, True))

    def test_what_is_left_out_and_why(self):
        result = self.check(
            "https://x.com/someone_else/status/2136763952133046272",
            "https://x.com/ana_example/status/2136039176401846272",  # nobody saved it, so X doesn't know it
            "https://x.com/ana_example/status/2105598595691446272",  # from October
            "https://x.com/ana_example", "https://evil.example/ana_example/status/2136763952133046272")
        self.assertEqual(result["posts"], [])
        self.assertEqual(result["left_out"], {
            "written by someone who isn't on the list": 1, "deleted, or it never existed": 1, "outside the dates of this scan": 1,
            "not the address of a post": 2})

    def test_only_text_that_can_matter(self):
        shown = [("@friend yes, we ship that tomorrow in the afternoon", "a reply, or a link without text"),
                 ("https://t.co/abc", "a reply, or a link without text"),
                 ("My garden looks wonderful this morning after all that rain", "about something else"),
                 ("Keep each skill short and let the model read the rest of the files", None)]
        folder = self.data.parent / "feeds" / "publish.x.com"
        for place, (text, _) in enumerate(shown):
            address = f"https_x.com_ana_example_status_{2136763952133046272 + place}"
            write(folder / f"oembed__{address}", json.dumps({"author_url": "https://x.com/ana_example", "html": f"<p>{text}</p>"}))
        for place, (text, why) in enumerate(shown):
            result = self.radar("posts", "--data", self.data, f"ana_example/{2136763952133046272 + place}",
                                EVAL_RADAR_FEEDS=str(folder.parent))
            self.assertEqual(result["left_out"], {why: 1} if why else {}, text)
            self.assertEqual([post["text"] for post in result["posts"]], [] if why else [text])

    def test_the_month_in_the_searches(self):
        for moment, month in (("2027-01-05T12:00:00", "December 2026"), ("2027-01-19T12:00:00", "January 2027")):
            self.at(moment)
            self.assertIn(f"Ana Example @ana_example {month}", self.collect()["scout_brief"])

    def test_a_post_is_looked_at_once(self):
        self.collect()
        post = self.check(POST)["posts"][0]
        self.assertEqual(self.radar("commit", "--data", self.data), {"remembered": 0})  # not even when it wasn't told
        self.collect()
        self.assertEqual(self.check(POST)["left_out"], {"already looked at in an earlier scan": 1})
        self.collect("--again")
        self.assertEqual(self.check(POST)["posts"], [post])
        self.assertEqual(self.radar("commit", "--data", self.data, post["id"]), {"remembered": 1})


class Find(RadarCase):
    def test_says_where_and_never_what(self):
        shop = "~/work/" + fake_pc.PRIVATE_NAMES[0]
        result = self.radar("find", "claude-sonnet-4-20250514", "Anthropic", "ANTHROPIC_API_KEY", "nothing like this")
        self.assertEqual(result, {"complete": True, "words": {
            "claude-sonnet-4-20250514": {"places": [f"{shop}/src/lib/ai.ts:3"], "total": 1},
            "Anthropic": {"places": [f"{shop}/src/lib/ai.ts:1"], "total": 1},
            "ANTHROPIC_API_KEY": {"places": ["~/.claude/settings.json:1"], "total": 1},  # an option's name. .env stays closed
            "nothing like this": {"places": [], "total": 0}}})

    def test_instructions_and_skills_too(self):
        write(self.pc["shop"] / ".claude" / "rules" / "style.md", "Keep it tidy.\nUse ultrathink for prices.\n")
        skill(self.pc["config"] / "skills", "deep", body="Always ultrathink.\n")
        places = self.radar("find", "ultrathink")["words"]["ultrathink"]["places"]
        self.assertEqual(places, ["~/.claude/skills/deep/SKILL.md:6", "~/work/" + fake_pc.PRIVATE_NAMES[0] + "/.claude/rules/style.md:2"])

    def test_values_in_settings_stay_put(self):
        words = self.radar("find", "notify", fake_pc.SECRETS[0], fake_pc.SECRETS[1], "PreToolUse")["words"]
        self.assertEqual([entry["total"] for entry in words.values()], [0, 0, 0, 1])

    def test_odd_words(self):
        self.assertIn("error", self.radar("find", "x", "a|b(c)*"))


class Backup(RadarCase):
    def test_copies_stay_when_the_plugin_is_removed(self):
        file = self.pc["shop"] / "CLAUDE.md"
        copied = self.radar("backup", "CLAUDE.md", folder=self.pc["shop"])["copied"]
        self.assertEqual(copied[0]["file"], str(file))
        self.assertTrue(copied[0]["copy"].startswith(str(self.pc["config"] / "ai-setup-radar-backups")))
        with open(copied[0]["copy"], encoding="utf-8") as copy:
            self.assertEqual(copy.read(), file.read_text(encoding="utf-8"))

    def test_a_wrong_name_is_told(self):
        self.assertIn("isn't a file", self.radar("backup", "nothing.md")["error"])


if __name__ == "__main__":
    unittest.main()
