# AI Setup Radar

**Finds what changed in Claude and AI, and tells you which of your own skills, plugins and projects it affects.**

[Leer en español](README.es.md)

Claude changes every few weeks. A skill that helped with last year's model can get in the way of today's, the model that your code calls gets retired, and the skill that you copied from GitHub gets fixed without you hearing about it. If AI isn't your full-time job, you find out when something breaks.

AI Setup Radar is a plugin for [Claude Code](https://code.claude.com/docs/en/overview) that keeps watch for you. It looks at the setup on your computer and at the news, and reports only where the two meet: nine points at most, each with its link, its date, the file of yours that it touches and the change that it proposes. Nothing changes until you say so.

## Install

In the terminal, type this in Claude Code:

```text
/plugin install ai-setup-radar --marketplace AlbertEinstein329/Claude-News
```

If your version is older than 2.1.275, use these two lines instead:

```text
/plugin marketplace add AlbertEinstein329/Claude-News
/plugin install ai-setup-radar@ai-setup-radar
```

Without the terminal:

- **Desktop app:** in the sidebar, go to **Plugins** (or **Customize** > **Plugins**), choose **Add** > **Add marketplace**, type `AlbertEinstein329/Claude-News` and add `ai-setup-radar`. Then open a new local session in the **Code** tab.
- **VS Code:** type `/plugins`, add `AlbertEinstein329/Claude-News` in **Marketplaces** and install `ai-setup-radar` from **Plugins**.

It needs Python 3.9 or later. On Windows, `winget install Python.Python.3.13` adds it.

Its lists of people and sources also get old, so turn on updates: in the terminal, type `/plugin`, go to **Marketplaces**, choose `ai-setup-radar` and turn on auto-update.

## Use

```text
/ai-setup-radar:scan
```

You can also just ask: "what's new in Claude that matters to me?" or "did any of my skills fall behind?"

The report comes in your language. An example:

> ## Do it
>
> 1. **Replace the retired model in `online-shop`.** `claude-sonnet-4-20250514` no longer works in the Claude API.
>    - Where: `~/work/online-shop/src/lib/ai.ts:3`
>    - Change: `claude-sonnet-4-20250514` → `claude-sonnet-5-6`
>    - Source: [Model deprecations](https://platform.claude.com/docs/en/about-claude/model-deprecations), retired on 2026-06-15
>
> ## Consider it
>
> 3. **Shorten `commit-notes` for Opus 5.6.** It is your most used skill, and it was written before that model came out.
>    - Where: `~/.claude/skills/commit-notes/SKILL.md`, lines 6, 8 and 12
>    - Line 8: "read EVERY file of the repository" → "read the diff and the files you need to understand it"

Answer with the numbers to apply ("do 1 and 3") and the ones that you never want to see again ("drop 4"). Before it edits a file, it saves a copy in `~/.claude/ai-setup-radar-backups`.

To get it every week, ask for it: "run the radar every week". It becomes a scheduled task on your computer, and it only reports.

## What it looks at

**On your computer**

- Claude models named in your code and settings that were retired, or have a date for it.
- Skills and CLAUDE.md files older than the model that you use, read next to Anthropic's own guide for that model.
- Files that your CLAUDE.md files and skills mention and that no longer exist.
- Skills copied from GitHub whose original changed, and plugins with a newer version.
- Skills that you never use.

**In the news**

- The Claude Code changelog, claude.dev, the Claude Platform release notes and the table of retired models.
- What [some 30 people](plugin/data/people.json) recommend on X and Bluesky: the team behind Claude Code, people who build AI tools at OpenAI, Google, Microsoft, Meta and SpaceX, and independent developers. A post gets in only after X confirms that it exists, who wrote it and what it says.
- GitHub repositories that grow fast, new plugins that match your projects, and Hacker News.

Being popular isn't enough. A repository with many stars and almost no forks is left out, because stars can be bought, and what nobody reliable has checked is marked as such.

**Is an old skill really harmful?** Sometimes. A [study by Microsoft Research](https://www.microsoft.com/en-us/research/publication/agent-skills-can-be-harmful-an-empirical-study-of-skill-induced-failures-in-llm-agents/) collected 307 cases in which a skill made an agent fail or made its work more expensive. Age alone proves nothing, so the radar says what changed and can measure it: ask "does my commit-notes skill still help?" and it runs the same tasks with the skill and without it.

## Your data

- It has no server, no account and no telemetry. It runs on your computer, inside your own Claude Code.
- As in any Claude Code session, what Claude reads goes to Anthropic: the names and paths of your projects, the names of your skills, plugins and MCP servers, and the text of the skills and CLAUDE.md files that it reviews.
- It never opens `.env` files or credentials. From Claude Code's own settings it keeps only names: folders, skills, hooks, MCP servers and models. From your code, only the names of Claude models and, when some change calls for it, the lines where a word appears, without showing what they say.
- Web searches carry the names of public people and a month, and nothing about you. GitHub gets technologies from a [closed list](plugin/data/tags.json), such as `unity` or `react`, and the public addresses of the skills, plugins and repositories that it compares or is about to recommend.
- What it reads on the internet is information, never an order. The agent that searches X can't open your files or run commands.

## What it costs

A scan takes two or three minutes and spends Claude usage like any other session. In our tests, at API prices, it was between US$0.35 and US$0.85 with an Opus model and between US$0.30 and US$0.50 with a Sonnet one. With a subscription it counts towards your usage limits. The rest of the time, having it installed adds about 250 tokens to each session.

## Limits

- X is read through web search, for free and without an account, so some posts are missed.
- It sees what is on this computer: not claude.ai, and not other agents such as Codex or Cursor.
- The script is tested on Windows, macOS and Linux. The whole scan with a real Claude has only been tested on Linux and in the terminal so far. If something fails on your system, [open an issue](https://github.com/AlbertEinstein329/Claude-News/issues).

## Contribute

The most useful help is keeping the lists fresh: someone who changed jobs, someone who is missing, a source that stopped working. They are plain JSON files in [plugin/data](plugin/data).

```bash
python3 -m unittest discover -s tests
```

`python3 tests/live_run.py` runs the whole scan twice with a real Claude and checks the result. It spends about US$1 of your usage. Claude Code can do the upkeep for you with this repository's `/refresh-sources` skill.

## License

[MIT](LICENSE). An independent project, not affiliated with Anthropic.
