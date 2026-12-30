import json
import os
import unittest
from unittest import mock

import fake_pc
from fake_pc import FakePcCase, git, session, skill, write
from radar_lib import refs
from radar_lib.common import Pc
from radar_lib.inventory import Inventory, find_projects


class InventoryCase(FakePcCase):
    def inventory(self):
        return Inventory(Pc()).take()


class Projects(InventoryCase):
    def test_finds_projects_and_leaves_out_what_is_not_one(self):
        found, models, gone = find_projects(Pc())
        self.assertEqual([folder for folder, _ in found], [self.pc["shop"], self.pc["game"], self.pc["clean"]])
        self.assertEqual(gone, 1)
        self.assertEqual(set(models), {"claude-opus-5-6", "claude-sonnet-5-6"})

    def test_a_worktree_counts_as_its_project(self):
        session(self.home, self.pc["game"] / ".claude" / "worktrees" / "fix-1", "claude-opus-5-6")
        (self.pc["game"] / ".claude" / "worktrees" / "fix-1").mkdir(parents=True)
        found, _, _ = find_projects(Pc())
        self.assertEqual(len(found), 3)

    def test_a_folder_that_only_holds_projects_is_not_a_project(self):
        session(self.home, self.home / "work", "claude-opus-5-6")
        found, _, _ = find_projects(Pc())
        self.assertNotIn(self.home / "work", [folder for folder, _ in found])

    def test_a_folder_inside_a_project_is_read_once_with_the_project(self):
        session(self.home, self.pc["shop"] / "src", "claude-opus-5-6")
        found, _, _ = find_projects(Pc())
        self.assertEqual(len(found), 3)

    def test_tags_come_from_the_closed_list(self):
        tags = {project["path"]: project["tags"] for project in self.inventory().projects}
        self.assertEqual(set(tags["~/work/" + fake_pc.PRIVATE_NAMES[0]]), {"react", "next.js", "claude api"})
        self.assertEqual(set(tags["~/games/orbit"]), {"unity", "c#"})
        self.assertEqual(set(tags["~/work/tidy"]), {"python", "fastapi"})


class Skills(InventoryCase):
    def by_name(self):
        return {item["name"]: item for item in self.inventory().skills}

    def test_use_counts_and_origin(self):
        skills = self.by_name()
        self.assertEqual(skills["commit-notes"]["uses"], 41)
        self.assertEqual(skills["commit-notes"]["last_used"], "2026-12-29")
        self.assertIsNone(skills["commit-notes"]["origin"])
        self.assertEqual(skills["old-converter"]["uses"], 0)
        self.assertEqual(skills["page-design"]["origin"]["repo"], "example/skills")
        self.assertEqual(skills["page-design"]["origin"]["paths"], ["skills/page-design/SKILL.md"])

    def test_origin_from_the_skill_text(self):
        folder = self.pc["config"] / "skills"
        skill(folder, "linked", extra="metadata:\n  source: https://github.com/example/kit/tree/main/skills/linked\n")
        skill(folder, "homepage", extra="homepage: https://github.com/example/kit\n")
        skills = self.by_name()
        self.assertEqual(skills["linked"]["origin"]["paths"], ["skills/linked/SKILL.md"])
        self.assertEqual(skills["linked"]["origin"]["ref"], "main")
        self.assertIn("SKILL.md", skills["homepage"]["origin"]["paths"])

    def test_origin_of_a_cloned_skill(self):
        folder = self.pc["config"] / "skills" / "cloned"
        skill(folder / "inner", "deep")
        git(folder, "init")
        git(folder, "remote", "add", "origin", "git@github.com:example/cloned.git")
        origin = self.by_name()["deep"]["origin"]
        self.assertEqual((origin["repo"], origin["paths"]), ("example/cloned", ["inner/deep/SKILL.md"]))

    def test_skills_behind_a_link(self):
        real = skill(self.pc["shop"] / ".agents" / "skills", "linked").parent
        (self.pc["shop"] / ".claude" / "skills").mkdir(parents=True)
        try:
            os.symlink(real, self.pc["shop"] / ".claude" / "skills" / "linked", target_is_directory=True)
        except OSError:
            self.skipTest("this computer doesn't allow links")
        found = self.by_name()["linked"]
        self.assertEqual((found["where"], found["project"]), ("project", "~/work/" + fake_pc.PRIVATE_NAMES[0]))

    def test_a_skill_that_is_turned_off_is_marked(self):
        write(self.pc["config"] / "settings.json", json.dumps({"skillOverrides": {"old-converter": "off"}}))
        self.assertTrue(self.by_name()["old-converter"]["off"])


class Models(InventoryCase):
    def test_names_in_code_with_their_line(self):
        named = [(item["file"], item["line"], item["model"], item["kind"]) for item in self.inventory().models_named]
        self.assertEqual(named, [
            (f"~/work/{fake_pc.PRIVATE_NAMES[0]}/src/lib/ai.ts", 3, "claude-sonnet-4-20250514", "code")])

    def test_cloud_and_gateway_names_are_left_out(self):
        from radar_lib.inventory import _models_in
        text = ("anthropic.claude-opus-4-1-20250805-v1:0 claude-sonnet-4@20250514 anthropic/claude-3.5-sonnet "
                "anthropic:claude-opus-4-1 claude-code 'claude-haiku-4-5'.")
        self.assertEqual([name for name, _ in _models_in(text)], ["claude-opus-4-1", "claude-haiku-4-5"])

    def test_tests_and_settings_are_told_apart(self):
        write(self.pc["shop"] / "tests" / "ai.test.ts", "'claude-3-opus-20240229'")
        write(self.pc["shop"] / ".claude" / "settings.json", '{"model": "claude-opus-4-1"}')
        kinds = {item["model"]: item["kind"] for item in self.inventory().models_named}
        self.assertEqual(kinds["claude-3-opus-20240229"], "test")
        self.assertEqual(kinds["claude-opus-4-1"], "settings")


class Privacy(InventoryCase):
    def test_no_secret_is_kept(self):
        kept = {key: value for key, value in vars(self.inventory()).items() if key not in ("pc", "tags")}
        text = json.dumps(kept, default=str)
        for secret in fake_pc.SECRETS:
            self.assertNotIn(secret, text)
        self.assertNotIn("claude-3-opus", text)  # only written in .env and in Unity's Library folder

    def test_env_files_are_never_opened(self):
        opened = []
        real = open

        def spy(path, *rest, **more):
            opened.append(str(path))
            return real(path, *rest, **more)

        with mock.patch("builtins.open", spy):
            self.inventory()
        self.assertTrue(any(path.endswith("ai.ts") for path in opened))
        self.assertFalse([path for path in opened if os.path.basename(path).startswith(".env")])

    def test_only_names_of_servers(self):
        self.assertEqual(self.inventory().mcp, {"billing", "github", fake_pc.PRIVATE_NAMES[1]})


class MissingPaths(InventoryCase):
    def test_a_deleted_file_is_reported_with_its_date(self):
        found = self.inventory().missing
        self.assertEqual(len(found), 1, found)
        self.assertEqual((found[0]["path"], found[0]["line"], found[0]["sure"]), ("src/utils/format.ts", 4, True))
        self.assertIn("deleted on 2026-10-02", found[0]["why"])

    def test_a_file_with_the_same_name_may_be_the_one(self):
        write(self.pc["shop"] / "src" / "money" / "format.ts", "")
        self.assertEqual(self.inventory().missing[0]["now"], "src/money/format.ts")

    def test_a_moved_file_says_where_it_went(self):
        shop = self.pc["shop"]
        (shop / "src" / "views").mkdir()
        os.rename(shop / "src" / "app" / "page.tsx", shop / "src" / "views" / "home.tsx")
        git(shop, "add", "-A")
        git(shop, "commit", "-m", "tidy up", date="2026-11-05T10:00:00+00:00")
        found = next(item for item in self.inventory().missing if item["path"] == "src/app/page.tsx")
        self.assertIn("moved to src/views/home.tsx on 2026-11-05", found["why"])
        self.assertEqual(found["now"], "src/views/home.tsx")

    def test_imports_and_files_of_the_skill(self):
        write(self.pc["clean"] / "CLAUDE.md", "See @docs/gone.md and `@docs/quoted.md`.\n")
        skill(self.pc["config"] / "skills", "guide", body="Read `references/gone.md` and `references/here.md`.\n")
        write(self.pc["config"] / "skills" / "guide" / "references" / "here.md", "")
        paths = {item["path"]: item["sure"] for item in self.inventory().missing}
        self.assertEqual(paths, {"src/utils/format.ts": True, "docs/gone.md": True, "references/gone.md": True})

    def test_without_git_it_only_suspects(self):
        write(self.pc["clean"] / "tools" / "one.py", "")
        write(self.pc["clean"] / "CLAUDE.md", "Use `tools/two.py`, `nowhere/three.py` and `tools/out.log`.\n")
        found = [item for item in self.inventory().missing if item["file"].endswith("tidy/CLAUDE.md")]
        self.assertEqual([(item["path"], item["sure"]) for item in found], [("tools/two.py", False)])

    def test_what_is_not_a_path(self):
        text = ("`npm run build` `owner/repo` `application/json` `code.claude.com/docs/en/x.md` `src/*.ts` `@types/node` "
                "[web](https://a.b/c.md) `your-app/main.py` me@site.com `<dir>/file.py`\n```\ncat inside/a/fence.py\n```\n")
        self.assertEqual(refs.mentioned(text), [])


if __name__ == "__main__":
    unittest.main()
