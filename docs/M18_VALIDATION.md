# M18.5 · Synthetic validation

- Nine labelled windows matched the expected finding sets, including
  stable performance, sub-threshold latency and traffic, a single lock
  sample, repeated waits, too few calls and MySQL slowdown and volume.
- Ten invalid windows abstained without inference. Cases include clock
  skew, a gap, restart, eviction, reset, truncation, missing legacy
  measurements, restricted access, monotonic drift and stale data.
- Browser validation submitted 25 authenticated samples, observed a
  10 to 40 ms increase and sampled lock contention, verified references
  and denied both a foreign owner and an unauthenticated reader.
- Six additional labelled incidents ran against the pinned SmolLM2
  135M Q4_K_M fixture. The preferred observation is mean time for latency,
  sampled locks for contention and call rate for volume. With both option
  orders the raw model selected that observation 8/12 times. With the
  application ordering, 2/6 selections were accepted and four fell back
  to rules. All six final answers led with the relevant metric, matched
  the expected rule code and preserved both observations and citations.

Reproduce using the commands in README and tests/test_performance.py.
These are regression fixtures, not an estimate of generalization or
proof of root cause. The model never classifies the incident. No evidence
of an advantage over deterministic ordering has been established.
