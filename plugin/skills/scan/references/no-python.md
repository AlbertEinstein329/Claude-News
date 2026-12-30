# Without Python

Make a shorter scan with your own tools, and say so at the top of the report: this one skips X, GitHub and the plugin directory, and it can't remember what it already told. For the full scan the user needs Python 3.9 or later, from https://www.python.org/downloads/ or, on Windows, with `winget install Python.Python.3.13`.

1. **Setup.** Read `~/.claude/CLAUDE.md`, the names and descriptions in `~/.claude/skills/*/SKILL.md`, and the same files in the current project. `claude plugin list --json` shows the plugins.
2. **News of the last 14 days.** Open with WebFetch the addresses under `official` in `${CLAUDE_PLUGIN_ROOT}/data/sources.json`.
3. **Out of date.** Check that the paths named in the project's CLAUDE.md still exist, and compare the Claude models that it names with the retirement table. Searches with `grep` are blocked during a scan because they also print keys, so give the user the list of retired models to look for in their code.
4. **Report** with the same rules and format as always.
