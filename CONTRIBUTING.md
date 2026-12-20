# Contributing

Thanks for helping improve Jalid ColdChain.

- Run tests before opening a PR: `pip install -e . pytest && python -m pytest tests -q`
- Benchmarks must stay honest: tune on validation seeds, report held-out test
  seeds, and label simulation vs field evidence (see ADR 0003).
- New planning operators should ship with an ablation flag so their effect is
  measurable, following the existing `JalidConfig` pattern.
- Arabic UI/manifest strings: keep them plain and operational (drivers and
  coordinators read them under time pressure).
- No patient data, no secrets, no real dispatch records in issues or PRs.
