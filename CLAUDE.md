# CLAUDE.md

Conventions for working in this repo.

## Language

- Anything sent to the LLM is in English: system prompt, tool descriptions,
  parameter descriptions, tool result payloads (errors, hints, rules, notes),
  seed data the model may quote (product names).
- Comments, docstrings, CLI output and README are in Ukrainian.
- Test user queries are in Ukrainian (they simulate real customers).

## Code

- Code reflects the current state only. No history of decisions, no
  "added after X", no references to experiments or challenges in comments.
  Experiment history lives in README.md only.
- Short comments, plain wording. No long dashes, no filler.
- Tool descriptions are a contract for the model, not a note for a colleague.
  State where each argument comes from and what it is not.
- Eligibility and side effects are decided in Python, never by the model.

## Workflow

- Run `pytest tests/ -v` before finishing. Tests must pass without an API key.
- Real runs go through `run.py` or `challenge_a.py`. Paste real output into
  README, do not paraphrase.
- Do not commit or push. The user reviews and opens the PR.
