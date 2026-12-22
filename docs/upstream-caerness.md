# Caerness upstream candidate

[Inspected revision](https://github.com/ferreiracade-dotcom/Caerness/tree/b1185903d6a23cbe1ba49bb5755d1a42a762582a). Upstream AGENTS.md specifies Python 3.13 and NumPy, schema 108, isolated regression suite and phone ZIP. Historical experiment revision remains unconfirmed. No root LICENSE, LICENSE.md or COPYING found; confirm permission before executing under project policy or redistributing. No upstream source vendored.

Use upstream tools/run_suite.py with an absolute output directory. Its main function reports failures but does not return a failing exit status: qualification must independently validate progress.jsonl, require nonzero expected coverage and reject FAIL/TIMEOUT/missing tests. Never rely on process exit alone. Use disposable copies; upstream tests rewrite model request files. Existing tools/package_phone.py provides a portable ZIP and SQLite backup but ZIP timestamps and dependency closure need independent reproducibility verification. Do not distribute upstream canon without permission.

Historical integration evidence: https://lsi.youtrack.cloud/articles/COM-A-4 and https://lsi.youtrack.cloud/articles/COM-A-8. Recover adapters and exact source revisions before claiming continuity.
