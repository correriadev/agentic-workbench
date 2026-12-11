# Guarded writes

Use this protocol for a planned write whose correctness depends on its external
destination. The current QA obligation declares `target.identity`,
`target.provenance`, and `target.expected_values`. The identity must distinguish
the actual tenant, account, project and resource as applicable; a friendly
environment name alone is insufficient. The values must be observable without
storing secrets, for example `{"configured": true}`.

Put a `guarded_write` object in the linked evidence check. The check's `files`
must include the adapter path, relative to the task project. The declaration is
part of the immutable check definition and may contain only nonsecret data:

```json
{
  "id": "configure",
  "command": "guarded write for this check",
  "qa_ids": ["QA-1"],
  "files": ["tests/settings_adapter.py"],
  "guarded_write": {
    "adapter": "tests/settings_adapter.py",
    "config": {"connection_alias": "staging-resource"},
    "preconditions": {"key": "SETTING_NAME", "required_state": "absent"},
    "operation": {"key": "SETTING_NAME", "secret_ref": "approved-secret-reference"},
    "read": {"key": "SETTING_NAME"}
  }
}
```

The adapter is an explicitly trusted Python file, written for the actual
provider and reviewed before use. It exports `bind(config)`, returning a context
manager. Its entered resource provides these methods:

1. `identity()` reads the stable identity from the bound resource and returns
   exactly the planned identity object. It must not echo the requested identity.
2. `check(preconditions)` queries that same resource and returns `True` only
   when the declared precondition is satisfied, `False` only for a confirmed
   negative, and raises on errors or unknown results. An explicitly requested
   absence can be a satisfied installation precondition.
3. `write(operation)` modifies that same bound resource. Its context manager
   must commit or wait for the provider's acknowledgment before returning from
   `__exit__`; it must propagate failures. Use transactions, conditional writes
   or other provider controls to handle any relevant races.
4. After that context closes, a new `bind(config)` must read the authoritative
   identity again and `read(request)` must return the committed or acknowledged
   observable values as JSON. It must not read a local cache, pending transaction,
   fallback consumer or neighboring resource as proof of the requested effect.

Persist one check start with the current QA candidate and check definition.
Then run, supplying the trusted QA Scope CLI and primary project root explicitly:

```text
python "<execute-scope>/guarded_write.py" "<change-dir>" T1 configure \
  --qa-cli "<qa-scope>/contract.py" --project-root "<project-root>" \
  > "<project-root>/.workbench/evidence/configure.json"
```

Create the output directory before redirecting. The command checks the current
candidate using the supplied QA CLI, rechecks the plan and adapter bytes, and
uses one bound resource session for identity, precondition and mutation. It
reads again in a fresh session after the adapter acknowledges the write. On
success the JSON includes `attempt_id`, `target_observation` and
`observed_values`; copy the latter two into the result event and reference the
JSON file as its artifact. QA compares the observed identity and expected
fields with the plan; successful execution alone is not a PASS.
For declared `runtime_artifacts`, it compares their current digests with the
start before and after the write, and outputs `runtime_artifacts_after` for the
result event. A post-write mismatch needs reconciliation.

The command creates a local marker for the attempt before loading the adapter
or accessing the provider. It refuses a second use of that attempt. The marker
is local to this checkout and is not a distributed lock. After an interruption,
failed acknowledgment or failed read, record an inconclusive result and inspect
the authoritative target using the original operation reference before retrying.

The adapter and the supplied QA CLI are trust boundaries: the wrapper cannot
prove that adapter code actually binds the same provider resource, waits for a
commit, performs an authoritative read, or avoids hidden side effects. Review
the adapter and its provider guarantees, constrain its credentials, and use
independent observations when the obligation requires them. The CLI does not
intercept unrelated commands or certify arbitrary provider adapters.
