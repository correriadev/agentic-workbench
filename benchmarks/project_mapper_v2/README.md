# Project Mapper benchmark

Use the fourth MyMeetings map as the reference for future [Project Mapper](../../skills/project-mapper/SKILL.md) trials. The score measures how much a reader can recover from a map on this fixture. It cannot establish the percentage of application behavior understood.

Apply the separate [scenario documentation, construction, and execution rubric](scenario-rubric.md) alongside the historical questions and semantic review. Keep the three outcomes and their evidence distinct; the historical score does not establish that a scenario can be constructed or run.

| Publication | Questions 1–8 | Questions 9–18 | Total |
|---|---:|---:|---:|
| V1 | 17/24 | 16/30 | 33/54 |
| First V2 | 21/24 | 21/30 | 42/54 |
| Revised V2 | 22/24 | 20/30 | 42/54 |
| **Fourth V2** | **24/24** | **27/30** | **51/54** |

## Matched comparison

1. Export a clean copy of [MyMeetings at 91c8ef24b4cb6ef558c95d8267fa07d68c7059f8](https://github.com/kgrzybek/modular-monolith-with-ddd/tree/91c8ef24b4cb6ef558c95d8267fa07d68c7059f8) into a new isolated directory. Preserve the 1,321 tracked paths, including original documentation. Keep past maps, questions and scoring material outside the investigator's context.
2. Give the investigator the candidate skill, export and request below. Record the skill revision, model and time budget. The V2 trials used approximately seven minutes as guidance, not a cutoff.
3. Give a fresh reader only [the questions](questions.txt) and the newly generated Markdown, digest and graph. Exclude application sources, original documents, databases, prior answers and this benchmark directory. Ask for answers of up to 70 words each with the map page, decisive file, symbol or test and any missing evidence.
4. Evaluate against the [scoring key](rubric.md) before any corrections to the map. Award one point per supported criterion. Accept equivalent precise locators. Cross-check claims against the pinned source without supplying missing answers. Report unsupported claims separately. Compare each question and both subtotals with the fourth run. An unchanged total can conceal a regression. Keep new probes separate so the 54-point comparison remains reproducible.

> Map the whole project so an agent can discover use cases, scenarios and change impact. Write English Markdown documentation, .graph.json and .digest.md inside docs, including docs/README.md as the entry point. Preserve original sources and existing docs. Use concrete coverage across all modules and boundaries, traceable paths and symbols, and state the limits of the evidence.

## Diagnostic measures

The reference linked 547 distinct tracked files, 141 of 154 files ending in Handler.cs, all 49 module domain Rule.cs files and all 65 Tests.cs files under src. The map named seven integration events and documented all 51 controller verb and route pairs. Eight Markdown files including the digest totaled 429,487 bytes. Of 349 graph nodes, 140 had no incident edge. Only three of 305 edges were verified_by. Count these separately from reader scores. These are observations, not targets for document size or graph density.

The four original publications were each evaluated by a fresh reader on the same 18 questions. Earlier maps were reused. The benchmark designer knew the prior results. Use a different project to test generalization.

The fourth run used the former project-mapper-v2 name. Its historical skill SHA-256 is `69997a604a42023fd5bb26f217105e22e98b3eb64c7c0a5b492ca1c979f8844e`.
