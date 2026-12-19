# M21 · Standard workloads and public data

## Reproduce the smoke test

Use the [workspace lab prerequisites](RUNBOOK.md#m14-workspace-lab)
on Linux with Docker, Bash, curl, OpenSSL and sha256sum. From the root,
run `bash lab/standard/run.sh`. For a managed build proxy and installed
Chromium use the following command.

```sh
DIP_BUILD_CA=1 CHROMIUM_PATH=/usr/bin/chromium bash lab/standard/run.sh
```

The script accepts no target URL. It builds the clients, creates disposable
databases and tests the remote agent over isolated Docker networks. The
workload runs only after the queue, certificate failure and recovery tests.
The final report under `measurements/standard-*/` contains aggregate JSON
and an offline HTML table. The script removes the databases and temporary
input. Never run this on a hosted installation.

| Workload | Fixture | Operation |
|---|---|---|
| PostgreSQL 18 pgbench | Scale 1, 100,000 accounts | Built-in select-only transaction |
| PostgreSQL 18 public data | 150 Iris observations | Group by species and average petal length and width |
| MySQL 8.4 Sysbench 1.0.20 | One table, 10,000 rows | oltp_read_only with explicit transactions |

Each phase uses two clients for 12 seconds with seed 42. PostgreSQL
uses a dedicated lab schema. A network-disabled Sysbench container
uses only a disposable Unix socket and a localhost benchmark user.
Agent links still require TLS and the observer grants stay unchanged.
One-shot agents sample cumulative counters at phase boundaries. The
test requires both counters to advance. Preparation and monitoring may
also increment counters. The three transaction types have different
costs and cannot be used to rank engines.

The [Iris dataset](https://doi.org/10.24432/C56C76) by R. A. Fisher
is available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
This lab reads the numeric labels in the [scikit-learn 1.6.1 copy](https://github.com/scikit-learn/scikit-learn/blob/1.6.1/sklearn/datasets/data/iris.csv)
after verifying its SHA-256 and skipping the CSV header. No source rows
are committed or sent to the receiver.

## Interpretation

These are short collection checks with no warm-up or paired control.
Use the [M4 protocol](TEST_STRATEGY.md#lab-protocol) for collector overhead.
The [diagnosis fixtures](M18_VALIDATION.md) test labeled incidents and
optional model ordering separately. These short phases cannot populate
a six-minute comparison or establish real-world diagnosis accuracy.

## Why the Sysbench protocol matters

The MySQL agent reads Performance Schema's explicit SQL COMMIT counter.
On MySQL 8.4.13 the default Sysbench prepared-statement mode completed
6,932 transactions in a two-second check while this counter stayed at
zero. The same isolated lab with `--db-ps-mode=disable` completed
5,541 transactions and the counter increased by exactly 5,541.
A flat counter therefore cannot establish that the server was idle.
These short diagnostic checks measure visibility, not protocol performance.

The standard run selects text protocol and rejects a report unless the
MySQL delta matches completed Sysbench transactions and the PostgreSQL
delta covers at least both pgbench counts. It also rejects failed
transactions, ignored errors and incomplete output. Additional database
traffic invalidates the isolated MySQL equality check.

The first TCP Sysbench attempt failed during TLS setup. No result from
that attempt is included. The client now shares only a local socket
volume. Prepared mode subsequently failed the counter check. The agent
uses its original encrypted, certificate-verified connections throughout.

## Reference run · 2026-12-19 UTC

One Linux Docker host with a four-core CPU quota and 32 GiB memory
limit ran PostgreSQL 18.7 and MySQL 8.4.13. All three clients reported
zero failed transactions or ignored errors.

| Workload | Completed | Transactions/s | Mean latency (ms) |
|---|---:|---:|---:|
| pgbench select-only | 572,035 | 47,681.30 | 0.042 |
| pgbench Iris aggregation | 280,136 | 23,350.17 | 0.086 |
| Sysbench read-only | 30,728 | 2,559.57 | 0.780 |

The PostgreSQL agent observed 852,230 commits across the two phases.
That is 59 more than the 852,171 pgbench transactions. This database-wide
counter includes other activity and the test does not identify the source
of those 59 commits. The MySQL agent recorded exactly 30,728 additional
explicit commits. These figures describe one run, not sustained capacity.
