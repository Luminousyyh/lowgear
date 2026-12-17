# Safety

Lowgear controls a real mouse and keyboard on your primary display. Its safety model is **slow,
visible, and reversible by default**, not sandboxed. This page states what is enforced, what is
only a warning, and how to use it without surprising yourself.

## What Lowgear enforces

| Control | Where | Behaviour |
| --- | --- | --- |
| Dry run by default | `cli.py`, `loop.py` | `lowgear run GOAL` observes and proposes one step, then stops. Input is only sent when `--live` is present. |
| Approval modes | `policy.py` | `all` (default in live mode) confirms every non-finish action. `risky` confirms `type`, `drag`, `right_click`, shortcuts with `ctrl`/`alt`/`win`/`cmd`, and typing that mentions sensitive operations. `none` skips prompts but still checks hard refusals. |
| Hard refusal | `policy.py` | Any `key` combo containing `ctrl`, `alt`, and `delete` is refused in every mode. |
| Fail-closed confirmation | `cli.py`, `loop.py` | A missing callback, EOF, a `n`/Enter answer, or a non-interactive stdin declines the step and ends the run. |
| Coordinate bounds | `actions.py`, `loop.py` | Every pointer coordinate must be inside the observed screenshot. The provider cannot aim outside what it saw. |
| Limits | `actions.py`, `loop.py` | 15 steps by default, 50 hard maximum; waits 0.1-5.0 s; text up to 2,000 characters; scroll 1-10 clicks. |
| Interrupt | `loop.py` | `Ctrl+C` is caught around observe, plan, confirm, and act; the trace records `interrupted`. It does not undo an action already in progress. |
| Secret handling | `providers/openai_compatible.py`, `trace.py` | The API key is read from `LOWGEAR_API_KEY` only and redacted from provider error messages. Typed text is redacted in traces unless `--record-text` is set. Screenshots are not written unless `--save-screenshots` is set. |

These controls are covered by tests that use fake or simulated backends. They are not a guarantee
against a determined model, a compromised dependency, or a person approving a harmful action.

## What Lowgear does not enforce

- **It is not a sandbox.** Live actions run with your user account's permissions on your real
  desktop. There is no container, virtual machine, or privilege boundary.
- **Clicks are not risk-scored.** The policy sees an action like `click(430, 218)`, not the meaning
  of the control underneath. Clicking "Delete", "Send", "Buy", or a confirmation dialog looks like
  any other click. This is why `all` is the default for live runs.
- **No password-field detection.** Lowgear cannot tell a password box from a search box. A
  screenshot is sent to your model on every step, and may contain passwords, tokens, private
  messages, or account data that happen to be visible.
- **No prevention of prompt injection.** The system prompt tells the model to treat screen content
  as untrusted data and ignore instructions inside it. A web page, email, or document can still
  contain text crafted to hijack a model. Policy and human approval are the backstops.
- **No undo.** Lowgear does not snapshot the system, files, or application state. A sent message,
  deleted file, or submitted form stays changed.
- **No integrity check of dependencies.** Like any Python package, Lowgear trusts its installed
  dependencies and model endpoint. Use a lockfile or pinned environment if that matters to you.

## Confirmation modes

| Mode | Click / double-click | Scroll / wait / finish | Type | Drag | Right-click | Key with ctrl/alt/win/cmd | Key without those modifiers |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `all` (default) | confirm | confirm (except finish) | confirm | confirm | confirm | confirm | confirm |
| `risky` | allow | allow | confirm (always; sensitive words add detail) | confirm | confirm | confirm | allow |
| `none` | allow | allow | allow | allow | allow | allow | allow |

In every mode, `finish` needs no confirmation and `ctrl+alt+delete` is denied. Pressing `n` or Enter
at a prompt, or closing stdin, ends the run. Lowgear does not ask for an alternative action after a
decline; start a new run with a narrower goal if needed.

## Data handling

| Data | Where it goes | Default |
| --- | --- | --- |
| Annotated screenshot | Sent to the configured model endpoint every step. Written to `runs/.../shots/` only with `--save-screenshots`. | Not saved |
| Goal, step number, cursor position, recent action results | Included in each model request and the local trace. | Trace only |
| Typed text | Executed live; in the trace, replaced by `text_redacted: true` and its length. | Redacted in trace |
| Model's `reason` | Shown at the gate and written to the trace. It may quote what the model typed or saw. | Stored |
| API key | Read from `LOWGEAR_API_KEY`; sent only in the `Authorization` header to the configured base URL. Removed from error messages. | Never logged |
| Clipboard | Read and restored by the desktop backend when pasting text. Not included in prompts or traces. | Local only |
| Telemetry | None. The HTML report loads no remote assets. | None |

A local endpoint (Ollama, LM Studio, vLLM) keeps screenshots on your machine. A hosted endpoint
receives them under that provider's data policy. The trace and report themselves are local files
you choose to share.

## Operating guidance

1. **Start with `lowgear demo`.** It never touches real input and shows what a run looks like.
2. **Read the proposal in a dry run first.** `lowgear run "..."` with no `--live` costs one model
   call and shows the first intended action.
3. **Use `all` mode for anything that matters.** Switch to `risky` only for tasks where you are
   comfortable with unconfirmed clicks; use `none` only when you are watching and can press Ctrl+C.
4. **Keep the goal narrow and observable.** "Open Notepad and type this sentence" is easier to
   supervise than "clean up my desktop". Use `--max-steps` to cap a run below the default when the
   task is short.
5. **Do not leave it unattended on valuable data.** For experiments or untrusted sites, use a
   separate user account, a disposable virtual machine, or a machine you can restore.
6. **Prefer local models for sensitive screens.** If a password manager or private document must
   be visible, use an endpoint you control.
7. **Review what you share.** A trace with `--save-screenshots` or `--record-text` can contain
   anything that was on screen or typed. Redact before attaching it to an issue.

## If something goes wrong

- **Stop the run:** press `Ctrl+C` in the terminal. If the terminal is not focused, move the pointer
  to a screen corner; PyAutoGUI's fail-safe raises an error that Lowgear records. Closing the
  terminal process also stops the loop, though an in-flight input event may still land.
- **What happened?** Read `runs/<run>/trace.jsonl` or open `report.html`. Each proposal, policy
  decision, confirmation, and result has its own event.
- **Report a vulnerability:** follow [SECURITY.md](../SECURITY.md). Do not open a public issue with a
  working exploit or a trace that contains private data.

## Threat model summary

Lowgear assumes the person running it can see the terminal and is willing to approve steps. It
defends against accidental broad actions through validation, bounded steps, explicit approval, and
local records. It does not defend against a malicious model endpoint with access to your network,
malicious local code, or a person who approves every step without reading it.
