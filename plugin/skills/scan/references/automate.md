# Run the scan every week

It has to be a task on this computer, because it reads the user's files. A cloud task can't see them, and `/loop` stops when the session closes.

The task's prompt is `/ai-setup-radar:scan` and then, in the user's language, that the report should be written in that language. Once a week is enough: each scan spends some of the user's Claude usage, and few things can't wait some days.

## In the Claude desktop app

If you have a tool that creates scheduled tasks on this computer, use it: name `ai-setup-radar`, the prompt above, every Monday at 8:47 or when the user prefers.

If not, the user creates it in the **Code** tab:

1. **Scheduled** in the sidebar (or **Routines**), then **New task**.
2. Name `ai-setup-radar`, and the prompt above as the instructions.
3. **Advanced settings** > turn on **Only on this computer** and pick a folder. Any project will do, because the scan covers them all.
4. **Weekly**, with the day and time. **Create**.

Then ask the user to press **Run now** once and to choose "always allow" in each question. Without this first run, the weekly one can stop at a question that nobody sees.

It runs while the app is open and the computer is awake. If it misses a week, it runs once when the app opens again.

## Without the desktop app

The system's own scheduler runs this line: cron or launchd on macOS and Linux, Task Scheduler on Windows.

```bash
claude -p "/ai-setup-radar:scan" --permission-prompts none --max-budget-usd 3 > ai-setup-radar.md
```

Write the full line for the user's system, with the full path of `claude` and of the file, because schedulers don't know the user's folders. Show it, and add it only after a yes. Run it by hand once before trusting it.
