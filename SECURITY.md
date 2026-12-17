# Security policy

Lowgear sends real mouse and keyboard input and handles screen images and API keys, so security
reports are taken seriously.

## Supported versions

| Version | Supported |
| --- | --- |
| 0.1.x | Yes, until a newer minor release is published |
| Older | No |

## Report a vulnerability privately

Use GitHub's private vulnerability reporting:

<https://github.com/Luminousyyh/lowgear/security/advisories/new>

Please do **not** open a public issue for a vulnerability. Include:

- the affected version and platform;
- a description of the impact and the conditions required;
- minimal reproduction steps or a proof of concept;
- any suggested fix, if you have one.

Do not attach real screenshots, API keys, clipboard contents, or traces containing private data.
If a trace is essential, recreate the issue with synthetic text and redact the rest.

You can expect an acknowledgement within a few days and a decision about the report after
investigation. This is a volunteer project, so timelines are best effort. Please give the
maintainer a reasonable window to release a fix before publishing details.

## In scope

- Bypassing action validation, coordinate bounds, step limits, or hard refusals in `policy.py`.
- A path that sends the API key to a host other than the configured endpoint, or writes it to a
  trace, report, or error message.
- A way for model output or a malicious trace to execute script in `report.html`.
- A trace or report writing outside its run directory, or storing typed text or screenshots
  without the corresponding opt-in flag.
- Confirmation handling that executes an action after a decline, EOF, or a non-interactive stdin.
- Dependency or packaging issues that affect the default install.

## Out of scope (known and documented)

Lowgear is not a sandbox. The following are documented design limits, not vulnerabilities by
themselves, unless the report shows a way to exceed the stated behaviour:

- A model proposing a harmful click that a person approves; clicks are not risk-classified.
- Prompt injection from screen content that leads to an approved action.
- Screenshots containing passwords or private data being sent to the configured model endpoint,
  or saved when `--save-screenshots` is passed.
- Typed text appearing in the model's `reason` field even when the action payload is redacted.
- Actions by a model endpoint or local process that already has access to your machine.
- `--live --confirm none` executing without prompts; this is an explicit opt-in.
- Missing platform permissions on macOS or Linux; see the platform table in the README.

Read [docs/safety.md](docs/safety.md) for the full safety model before using `--live`.

## Dependency note

Lowgear depends on Pillow, PyAutoGUI, and pyperclip. Report vulnerabilities in those projects to
their maintainers as well; if Lowgear's use of them creates a specific issue, report it here too.
