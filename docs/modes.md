# Execution modes

[Windows private sharing, local models and voice setup](private-voice.md)

Lowgear has one loop and four ways to carry a step out. `--live` remains an alias for `--mode drive`.

| Mode | Flag | Sees | Can change your desktop? | Pointer |
| --- | --- | --- | --- | --- |
| Dry run | `--mode dry-run` (default) | Screenshot + grid | No — proposes one step and stops | Untouched |
| Drive | `--mode drive` or `--live` | Screenshot + grid | Yes, after policy/approval | Moves and types |
| Background | `--mode background` | Screenshot + numbered element boxes + accessibility tree | Yes, through UI Automation patterns only | Never moves |
| Guide | `--mode guide` | Screenshot + grid | No — draws annotations and waits for **Next** | Untouched |

## Background mode

`AccessibilityBackend` reads the foreground window's UI Automation tree, assigns IDs (`e1`, `e2`, ...)
to actionable controls, and draws numbered boxes on a screenshot. The model answers with element
actions instead of coordinates:

```json
{"action": "invoke", "element_id": "e3"}
{"action": "set_value", "element_id": "e4", "text": "hello"}
{"action": "toggle", "element_id": "e5"}
{"action": "select", "element_id": "e6"}
{"action": "focus", "element_id": "e7"}
```

- Pointer actions (`click`, `drag`, `scroll`) and `type`/`key` are refused by policy in background
  mode; element actions are refused in drive/guide modes.
- Password fields are marked `password:true`; their values are never read and `set_value` on them is
  refused.
- If a control lacks the required pattern, Lowgear returns an explicit error and suggests drive
  mode. It never falls back to mouse clicks or keystrokes.
- Windows-first. Install the optional extra: `python -m pip install "lowgear[background] @ https://github.com/Luminousyyh/lowgear/archive/refs/tags/v0.6.0.zip"`.
- UIA trees vary by toolkit. Classic Win32/WinUI/WPF apps expose the most; Tkinter apps expose
  little beyond a window and blank panes.

## Guide mode

`GuideBackend` uses the normal vision planner but sends **no input**:

- Pointer actions draw a ring/crosshair (or drag path) at the mapped screen coordinates with a label.
- `type` / `key` / `wait` show an instruction card.
- On Windows a click-through transparent overlay covers the primary display and a small topmost bar
  offers **Next** (or Enter) and **Stop** (or Esc). The next screenshot is taken only after Next.
- Without Windows/Tk the annotation is printed and Enter advances; a Stop from the overlay requests
  a cooperative stop.

## Confirmation and stop

Policy still applies in drive and background modes (`--confirm all|risky|none`). Guide mode never
executes input, so it runs without confirmation prompts. Double-tap Esc (global) or STOP in the
control desk sets the cooperative stop flag in every acting mode.
