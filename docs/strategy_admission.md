# Strategy admission

Stages are evidence states, not permissions:

```text
RESEARCH_ONLY -> DATA_READY -> SHADOW_READY
-> EXECUTION_ENGINEERING_READY -> PAPER_READY
-> CONTROLLED_LIVE_READY -> ECONOMICALLY_ADMITTED
```

The current implementation only evaluates research/data/shadow/engineering evidence. Paper, controlled-live and economic admission are hard-blocked in `AdmissionFramework`, regardless of supplied evidence.

Admission configuration is parameterized (`min_cycles`, `min_sessions`, `min_oos_sessions`, `confidence_threshold`). No sample count is hard-coded in the engine; the example template uses 1000 cycles as a research planning default.

