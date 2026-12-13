# Execution plan

**State** — Phase 0 in review. Implementation is blocked on owner approval. No stack choices have been ratified.

## Review checklist

- Confirm one developer, one local synthetic database and PostgreSQL 16 as the reference environment.
- Confirm aggregate-only mode when statement statistics are unavailable and the limits of sampled lock evidence.
- Confirm the [release gates](docs/ROADMAP.md) and the decision to defer external services and AI until the evidence path works.

## After approval

Work serially through M1–M5. Keep one milestone in progress. For each, record the requirement IDs, proposed change, fixture or experiment, measured result, unresolved risks and decision to advance here. Use the roadmap as the single source of acceptance criteria.

Start M1 with a privilege and capability experiment on a disposable target. Measure what the separate observer can see of the workload role before considering any lab-only statistics grant. Preserve only synthetic, credential-free outcomes. Then define adapter records and the first health contract. Stop expansion if the observation boundary fails.

If time is constrained, reduce chart variety and lab convenience features first. Preserve evidence quality checks, isolation, reproduction and a complete investigation through the UI. M6 and M7 require separate prioritization.
