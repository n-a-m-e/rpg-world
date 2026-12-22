# Specialist qualification

Autonomous World: MIT root licence at ac786586a5189bd8129abf1f117f67100153160c. Upstream README identifies Python-only web generator and tests/test_web.py, with a separate JavaScript parity test outside our runtime scope. Prefer native physical generation and avoid starting web servers or GUI. Inspect requirements-web.txt and lock only needed dependencies.

Age of Scribes: MIT root licence at a4e474d1702d11801d70501a3118fa2d972934be. Upstream requirements.txt mixes optional services and standard-library names (sqlite3, threading, os, etc.) with real packages; do not install wholesale. Inspect rumour subsystem imports and lock minimal actual dependencies. Preserve upstream tests where applicable.

Both revisions are candidates, not confirmed historical versions. No execution or integration qualification yet.
