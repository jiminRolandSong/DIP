# Database Intelligence Platform (DIP)

**Phase 0 · Design awaiting approval.** This repository contains plans only. There is no runnable service yet.

DIP will help a developer investigate a slow PostgreSQL workload locally. Start with a spike in database time, find which statement accounts for it, then check whether lock waits support a contention hypothesis. Every finding should expose its measurements and what could disprove it.

## Review path

1. [Vision](docs/PROJECT_VISION.md) and [requirements](docs/REQUIREMENTS.md) define the first useful investigation.
2. [Architecture](docs/ARCHITECTURE.md) covers the stack, interfaces, API and diagnostic rules. [ADR 0001](docs/adr/0001-initial-architecture.md) records the proposed decision.
3. [Data model](docs/DATA_MODEL.md), [security](docs/SECURITY.md) and [test strategy](docs/TEST_STRATEGY.md) specify how to preserve and verify evidence.
4. [Roadmap](docs/ROADMAP.md) defines release gates. [Research questions](docs/RESEARCH_QUESTIONS.md) identify assumptions to test.
5. [Execution plan](PLANS.md) and [contributor guidance](AGENTS.md) govern future work.

## Decision requested

Approve a single-user, loopback-only MVP with one synthetic PostgreSQL 16 target, a separate PostgreSQL repository, one Python process and a small React dashboard. Deterministic findings are the release goal. Model-generated explanations and external monitoring integrations are independent follow-ups. Approval of the design is required before implementation begins.
