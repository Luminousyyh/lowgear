# First goals to try

Start with a task that is short, visible, and easy to undo. Run it once without `--live` to read
the first proposal, then add `--live` and stay at the keyboard.

These examples assume `LOWGEAR_MODEL` (and a key, if your endpoint needs one) is set. Replace the
model name with a vision-capable one available to you.

| Goal | Suggested flags | Why it is a good first run |
| --- | --- | --- |
| `Open Notepad and type: Remember to stretch.` | `--live --max-steps 6` | Small, visible, and nothing is saved unless you save it. |
| `Open the Start menu and search for Calculator, then open it.` | `--live --max-steps 6` | Uses typing and a click, with no destructive result. |
| `In Notepad, type hello, then press ctrl+s once and stop.` | `--live --confirm risky --max-steps 8` | Shows how a save dialog changes what the next screenshot contains. |
| `Open Settings and find the page that shows the current display resolution. Stop without changing it.` | none (default dry run) | A read-only look at how the agent plans; finish the task yourself if you want. |
| `Close the Calculator window without saving anything.` | `--live --max-steps 6` | A short task with an obvious end state. |

## A safe first session

```bash
# 1. Check the environment. No input is sent.
lowgear doctor

# 2. Watch the offline loop and read the report.
lowgear demo
lowgear report runs/<demo-run> --open

# 3. Read a real proposal without executing it.
lowgear run "Open Notepad and type: Remember to stretch." --model your-vision-model

# 4. Only when the proposal looks right, allow it to act, one confirmed step at a time.
lowgear run "Open Notepad and type: Remember to stretch." --live --max-steps 6
```

Press `n` or Enter at any confirmation to stop. Press `Ctrl+C` in the terminal to interrupt a run.

## Goals to avoid at first

- Anything that sends, buys, pays, deletes, submits, or changes account settings.
- Windows that show passwords, recovery codes, banking details, or private documents.
- Tasks that need many steps or precise drag-and-drop before you have watched how your model
  behaves on a short task.
- `--confirm none` on a machine you cannot restore.

Lowgear is not a sandbox. A task is a good candidate only if you would be comfortable performing
the same clicks yourself while someone reads each step aloud first.
