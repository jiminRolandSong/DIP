# 0047 · Continuous public demo with seven days of storage

Accepted by the owner on 2027-01-03 for the synthetic public demo only.
Extends [ADR 0023](0023-demo-retention.md), [ADR 0025](0025-demo-counter-pairs.md)
and [ADR 0045](0045-light-demo.md). Their other rules still apply.

## Problem

The owner wants the demo to keep running. The store grows by 17.5 MB a day and
reaches 500 MB around January 21. The target certificate ends on January 24.
Cleanup cannot be attached to the existing installation, because it has data.

## Decision

Enroll a new synthetic organization and installation, and install the scoped
cleanup before its first delivery. Recreate the target with a new certificate,
new passwords and a new agent token. Keep the old trial rows. They are outside
the cleanup scope and must stay until the owner decides otherwise.

Expected store size is about 285 MB, the 160 MB in use now plus about 123 MB
for seven days of the new installation.

- **One reviewer.** The owner alone may compare the enrolled triple for this
  synthetic installation. ADR 0023 asks for two operators. The installer
  rejects an installation that has any data, so a wrong choice cannot reach
  stored rows. Real user data still needs two operators.
- **Console installation.** `python -m deploy.demo_install ORG AGENT REVISION`
  renders the reviewed psql files as plain SQL. The provider console then needs
  no database password. The administrator holds migrator for that transaction
  only, and the lab compares role memberships before and after.
- **Hourly job.** `dip-cleanup` is a private staging service that runs
  `dip.cleanup` and exits. Its login can execute `tenancy.prune_demo()` and read
  no table. Limits are 2 s for locks, 10 s for a statement and 15 s in total.
- **Visible failures.** The job exits with an error on any failure, on a full
  batch of 1,000 rows and above 80% of 500 MB. Expect about 240 rows an hour.
  The stricter single full batch replaces the two in ADR 0023, because the job
  keeps no state.
- **Load without an end.** The owner asked for light mode to keep running. The
  generator still requires a UTC end, so the service uses a distant one. The
  size limit, the read-only session and the kill switch remain.

[ADR 0049](0049-steady-clock-offset.md) replaces light mode with a calendar of
small planned incidents.

## Order

1. Merge and review. Set secrets from a trusted computer without printing them.
2. Register the installation. Create `dip_demo_cleanup` as NOLOGIN NOINHERIT.
   The owner compares the triple, then the installer runs.
3. Upload the target. Run one short normal phase to seed it, because light mode
   never writes. Switch the gateway fingerprint, then start the agent.
4. Run the guard once more, enable the cleanup login and add the schedule.
5. Revoke the old installation after the new one delivers.

## Rollback

Remove the schedule and disable the cleanup login first. Old rows are untouched.
Deleted rows older than seven days cannot be restored. Recreating the target
erases its synthetic tables, which the generator can seed again.

## Limits

- The restore gate of ADR 0023 passed with synthetic archives only. No archive
  of the hosted store has been restored. The owner must accept that before
  installation or approve an archive test.
- The target clock gained about 0.9 s a day on its previous host. Incident
  analysis can pause again about five days after a restart.
- Nobody is paged. Someone has to look at failed runs of `dip-cleanup`.
