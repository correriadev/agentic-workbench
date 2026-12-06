# Language and platform review cues

Use the project's actual language version, framework, linters and conventions.
These are prompts to investigate applicable failure modes, not blanket rules or
findings. Trace a concrete path and contract before reporting a problem.

| Language or boundary | Inspect when relevant |
|---|---|
| Python | Exception handling and cleanup across context managers, mutable defaults or shared state, async cancellation, blocking calls in async paths, and iterator or type assumptions at inputs. |
| JavaScript / TypeScript | Promise rejection and missing awaits, cancellation and resource cleanup, `null`/`undefined` at runtime despite types, event listeners, and numeric or serialization boundaries. |
| C# / .NET | Async completion and cancellation propagation, disposal lifetimes, shared mutable state, nullable contracts, transaction boundaries and materialized database queries. |
| Go | Error propagation, context cancellation, goroutine and channel lifetimes, deferred resource cleanup, data races, and zero-value or nil interface behavior. |
| Rust | Error propagation, panic or `unsafe` preconditions, lock scope, ownership and lifetimes across async tasks, cancellation and resource release. |
| Java / Kotlin | Exception propagation, resource and executor lifetimes, cancellation, shared state, nullable/platform types, and transaction or lazy-loading boundaries. |
| C / C++ | Ownership and lifetime, bounds and integer conversions, error returns, allocation failure, undefined behavior, and synchronization around shared state. |
| SQL / persistence | Parameterization, transaction isolation and atomicity, indexes under the actual query shape, constraints, migration compatibility and unbounded or repeated queries. |
| Shell / automation | Argument boundaries, quoting, exit-status propagation, temporary-file ownership, cleanup and unintended side effects. |

For another language, derive similarly targeted checks from the inspected code,
the project's standards and the language/runtime documentation when needed.
