# Contributing to Lowgear

Thanks for taking a look. Lowgear is a small project with a narrow core: a bounded
observe → plan → gate → act → record loop for a real desktop. Contributions that keep that core
readable and safe are especially welcome.

## Good first contributions

- A bug report with a **redacted** trace or the exact command and error output.
- A clearer error message or a doctor check for a setup problem you hit.
- A provider adapter (see [docs/extending.md](docs/extending.md#add-a-provider)).
- A backend adapter or platform permission check (see [docs/extending.md](docs/extending.md#add-a-backend)).
- A test for an edge case in actions, policy, trace redaction, or the report.
- Documentation fixes, especially Chinese translations of new sections.

For anything larger than a focused fix, open an issue first so the design can be discussed before
you spend time on it.

## Development setup

```bash
git clone https://github.com/Luminousyyh/lowgear.git
cd lowgear
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m pytest
lowgear demo --out runs
```

Python 3.11+ is required. The test suite uses Pillow (through the package dependencies) and runs
without a display. `lowgear demo` uses a simulated desktop; it does not need a model or API key.

## Ground rules

1. **Tests never move the real mouse or keyboard.** Use `tests.fakes.FakeBackend`,
   `SimulatedBackend`, or an injected transport. If you need a manual live check, describe it in
   the pull request instead of automating it in CI.
2. **No secrets or private screenshots in issues, tests, or commits.** Traces can contain screen
   text, typed text, and model reasons even with redaction on. Review before pasting.
3. **Keep safety defaults intact.** Dry run without `--live`, `all` confirmations by default,
   fail-closed prompts, bounded steps, and the `ctrl+alt+delete` refusal should not be weakened
   without a clear discussion in the issue.
4. **One concern per pull request.** A provider, a policy rule, or a bug fix with its test is the
   right size. Refactors that touch the loop and a feature at once are hard to review.
5. **Match the surrounding code.** Four-space Python, type hints on public functions, standard
   library where it is sufficient, no new runtime dependency without a reason. See
   [docs/extending.md](docs/extending.md) for the extension patterns.

## Making a change

- **Bug fix:** add a failing test that captures the bug, then fix it. Mention the run status or
  trace event involved if the bug is in the loop.
- **Action or policy change:** follow the checklists in
  [docs/extending.md](docs/extending.md#change-the-action-vocabulary) and
  [docs/extending.md](docs/extending.md#change-policy). Update both READMEs and the tables in
  [docs/architecture.md](docs/architecture.md) and [docs/safety.md](docs/safety.md) when behaviour
  changes.
- **Report or page change:** keep it self-contained. The report must load no remote assets and must
  insert model-controlled strings with `textContent`. The homepage lives in `site/` and has no build
  step.
- **New provider or backend:** include unit tests that run offline, a docs page (or a section in
  [docs/providers.md](docs/providers.md)), and a note about any platform-specific setup.

Run before pushing:

```bash
python -m pytest
lowgear demo --out runs
python -m build
```

CI runs the tests on Windows and Ubuntu with Python 3.11 and 3.13, runs the offline demo, and
builds and installs the package.

## Pull request checklist

- [ ] The change is focused and the description explains why, not only what.
- [ ] Tests cover the new behaviour and do not use real input.
- [ ] `python -m pytest` passes locally.
- [ ] User-facing docs and both READMEs are updated when behaviour or flags change.
- [ ] No secrets, private screenshots, or unredacted traces are included.
- [ ] Safety defaults are preserved or the change is explicitly discussed.

## Reporting bugs and security issues

Use the issue templates for bugs and feature requests. Include your OS, Python version, the exact
command, and the printed error. `lowgear doctor` output helps, but review it before posting.

For security problems, follow [SECURITY.md](SECURITY.md) instead of opening a public issue.

## Community

Be direct, be kind, and assume good faith. The
[Code of Conduct](CODE_OF_CONDUCT.md) applies to every project space. Maintainers may edit a pull
request or ask for a smaller change to keep the core small; that is about the code, not about you.
