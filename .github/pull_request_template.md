## What this changes

<!-- A short description of the change and why it is needed. Link an issue if one exists. -->

## How it was tested

<!-- Commands run, new tests added, or the manual check performed. -->

- [ ] `python -m pytest` passes locally
- [ ] `lowgear demo --out runs` runs (no network, no real input)
- [ ] Tests do not move the real mouse or keyboard

## Safety and compatibility

- [ ] Dry run remains the default and `--live` is still required to act
- [ ] Confirmation defaults and hard refusals are unchanged, or the change is explained above
- [ ] New flags, actions, or provider/backend behaviour are documented in both READMEs and `docs/`
- [ ] No secrets, private screenshots, or unredacted traces are included

## Notes for reviewers

<!-- Anything you are unsure about, or follow-up work you intentionally left out. -->
