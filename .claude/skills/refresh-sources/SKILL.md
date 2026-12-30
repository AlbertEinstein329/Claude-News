---
name: refresh-sources
description: Upkeep of ai-setup-radar before a new version. Checks one by one the people whose posts it reads, the pages it downloads, the technologies it recognizes and the product facts in its guides, and fixes what went out of date. Use it when the maintainer asks to refresh, review or update the sources, the people or the version.
---

# Refresh the sources

The radar tells people what went out of date, so its own lists can't be. Go through them with evidence from today and change only what a page or a post shows. What you remember doesn't count: people change jobs and products change names.

## 1. People

`plugin/data/people.json`. A recommendation from someone on this list goes high in the report, so each one needs proof of who they are.

1. Search X for everyone, one search per person and written like this: `NAME @handle MONTH YEAR`, with `allowed_domains` set to `x.com`. Use the current month, or the previous one during the first ten days. Topics in the search bring old posts, so leave them out.
2. The number of a post gives its date:

   ```bash
   python3 -c "import sys; sys.path.insert(0, 'plugin/scripts'); from radar_lib.posts import posted_on; print(*(f'{n} {posted_on(n)}' for n in sys.argv[1:]), sep='\n')" NUMBER NUMBER
   ```

3. Update `last_seen` with the newest post, and `who` when the job changed, with the link that shows it in `evidence`: a page of the company, or a post of theirs or of a colleague.
4. Take out whoever has written nothing on X or Bluesky for six months, or no longer writes about working with AI. Look for replacements where a company is left with nobody: Anthropic, OpenAI, Google, Microsoft, Meta and SpaceX, plus independent developers. They need an account under their own name, posts about how they work and proof of who they are.
5. `always` is for the Claude Code team and few more, because each one adds a search to every scan.

Show the maintainer who leaves, who comes in and who changed jobs, with links, and write it after their yes. Then set `checked_on`.

## 2. Sources

`plugin/data/sources.json`. Collect into an empty folder and read `coverage`:

```bash
python3 plugin/scripts/radar.py collect --data "$(mktemp -d)"
```

A source that fails may have moved: find its new address in the site itself. A source that answers with zero may have changed its format: compare it with the page and fix its reader in `radar_lib/news.py`, with a test. A new host also goes in `hosts`, and in the README if it receives anything about the user. Check that the `github_topics` still bring new repositories.

## 3. Technologies

`plugin/data/tags.json`. Add the ones that became common, each with how to recognize it in a project. Only these words can reach GitHub, so none of them may say anything private.

## 4. Facts in the guides

Check against https://code.claude.com/docs what `plugin/skills/scan` and both READMEs say about Claude Code: commands, versions, the steps of the scheduled task, the options of `claude plugin eval` and how the plugin is installed in each app.

## 5. New version

1. `python3 -m unittest discover -s tests`, `claude plugin validate ./plugin --strict` and `claude plugin validate . --strict`.
2. If the skill, the scout or the scripts changed, `python3 tests/live_run.py`. It spends usage, so ask first.
3. Raise `version` in `plugin/.claude-plugin/plugin.json`, because people only receive an update when it changes, and write what changed for them in `CHANGELOG.md`.
4. Commit, and leave the push to the maintainer.
