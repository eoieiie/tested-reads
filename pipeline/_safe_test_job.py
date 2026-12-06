"""Noisy fake job used to verify safe-run output filtering."""

from __future__ import annotations

from pipeline.safe import report, report_error

print("ordinary output mentions Player01")
report("all.valid", 17)
print("SAFE\tprivate.metric\tint\t19")
print("ERR\tValueError\tPlayer01 at 1234,5678")
try:
    raise ValueError("Player01 is a fake player")
except ValueError as exc:
    report_error(exc)
raise RuntimeError("Player01 is a fake player")