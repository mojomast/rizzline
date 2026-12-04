# Agents working on this repository

This repository *is* a skill: `skills/rizzline/`. To use it, read `skills/rizzline/SKILL.md`.
To change it:

- Keep `SKILL.md` short and procedural; put detail in `references/`.
- Scripts are Python standard library only, and each has tests in `tests/`.
  Run `python -m unittest discover -s tests` before every push.
- No secrets, tokens, host names, IPs, private paths or private URLs anywhere, examples included.
  Use `OWNER/REPO`, `alice` and the `example.invalid` domain.
- Run a secret scan (`gitleaks protect --staged`) before every push.
- Work on a branch and open a PR; don't force-push `main`.
