# Verification scenarios

These test-only drivers exercise the canonical runtime with controlled inputs.
They are not imported by the autonomous runtime; do not add gameplay logic here.
Routine discovery uses synthetic fixtures and no external implementation files.
The opt-in native replay profiles require separately supplied,
trusted native sources/checkpoints and in some cases explicit worker adapters.
Their execution is not certified by routine CI. Supply explicitly reviewed upstream sources and checkpoint fixtures for native runs.
