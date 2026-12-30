# Does this skill still help?

A skill written for an older model can be dead weight for a newer one, but its age doesn't prove it. This measures it: the same tasks with the skill and without it.

There is a cheaper step first. `/skill-doctor` shows how much each skill is used and how much room it takes, and `/doctor prompt-audit` reviews its text against the current model. Offer those two if the user only wants an opinion.

Measuring spends the user's Claude usage: each task runs three times with the skill and three without. Say how many runs it will be and the limit you are going to set, and wait for a yes. It needs Claude Code 2.1.269 or later.

1. **A copy.** `claude plugin eval` works on plugins, so make one in a temporary folder and leave the original alone:

   ```text
   skill-check/
     .claude-plugin/plugin.json      {"name": "skill-check", "version": "0.0.1"}
     skills/<name>/                  the whole folder of the skill
     evals/<task>/prompt.md
     evals/<task>/graders/<check>.md
   ```

2. **Two or three tasks.** Ask the user for real requests that they make, and write each one in `prompt.md` as they would, without naming the skill. Each run starts in an empty folder, so put the material in the request.

   ```markdown
   ---
   max_turns: 15
   allowed_tools: [Read, Glob, Grep, Skill]
   ---

   <the request>
   ```

3. **What a good result is.** Agree on it with the user before running anything, and write it as checks of the result, not of the way to get there. The skill's own habits aren't quality. Use `type: regex` for what can be checked in the text and `type: llm` for the rest:

   ```markdown
   ---
   type: llm
   ---

   PASS if <what a good answer has>.
   FAIL if <what a bad one has or lacks>.
   ```

   Each task also needs this one, which doesn't count for the score and tells whether the skill was used:

   ```markdown
   ---
   type: tool_used
   tool: Skill
   ---
   ```

4. **Run it**, with the model that the user works with:

   ```bash
   claude plugin eval <folder>/skill-check --trust-plugin --model <model> --max-cost-usd 3 --no-publish
   ```

   Add `--allow-tools Write Edit` if the skill writes files. If it runs commands, it also needs `Bash`, and that works only where Claude Code has a sandbox: macOS, WSL2, or Linux with bubblewrap.

5. **Read Δ**, the score with the skill minus the score without it, and first the answers in the `report.html` whose path it prints. If everything fails in both, the checks are too strict. If the skill wasn't used, Δ says nothing about its text: what needs fixing is its `description`.

   - Clearly above zero: it still helps. Keep it.
   - Around zero: the model does the same without it. Offer to turn it off with `/skills`, which deletes nothing.
   - Below zero: it gets in the way in these tasks. Show the user where, and offer to trim it or turn it off.

   With three runs, a difference below 0.3 can be chance. Say so, and don't stretch the result beyond the tasks that were measured.
