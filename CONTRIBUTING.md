# Contributing to Agentic Workbench

## Report an issue

Include the Workbench revision, skill name, coding agent, and the request or command you ran. Show what you expected, what happened, and the smallest example that reproduces it. For a handoff issue, include which artifact the next skill received and the result it reported. [Open an issue](https://github.com/correriadev/agentic-workbench/issues/new)

Use an issue to discuss a new skill or a change to a shared contract. Describe what a user should be able to do and which skills or integrations would use the change.

## Send a pull request

Edit the canonical skill in `skills/`. For runtime changes, work in the corresponding fork and use the Workbench integration check when updating its pin. The repository conventions and fork update procedure explain how to validate the affected boundary. [Agent instructions](AGENTS.md) · [Fork maintenance](upstreams/README.md)

Keep the pull request focused and include the commands and results that cover the change. Run checks relevant to your edit from the repository root.

```bash
python3 -m unittest discover -s scripts -p 'test_sync_skills.py'
python3 -m unittest discover -s tests
python3 skills/project-memory/scripts/validate_ontology.py docs
```

[Testing guide](docs/adr/TESTS.md)
