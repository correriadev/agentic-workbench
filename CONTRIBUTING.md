# Contributing to Agentic Workbench

## Report an issue

Include the Workbench revision, skill name, coding agent, and the request or command you ran. Show what you expected, what happened, and the smallest example that reproduces it. For a handoff issue, include which artifact the next skill received and the result it reported. [Open an issue](https://github.com/correriadev/agentic-workbench/issues/new)

Use an issue to discuss a new skill or a change to a shared contract. Describe what a user should be able to do and which skills or integrations would use the change.

## Send a pull request

Edit the canonical skill in `skills/`. Follow the [repository conventions](AGENTS.md) and check the affected handoffs.

Keep the pull request focused and include the commands and results that cover the change. Run checks relevant to your edit from the repository root.

```bash
python3 -m pip install "PyYAML>=6,<7"
python3 -m unittest discover -s scripts
python3 scripts/generate_docs_graph.py docs --check
python3 -m unittest discover -s tests
python3 scripts/validate_ontology.py docs
```

[Testing guide](docs/adr/TESTS.md)
