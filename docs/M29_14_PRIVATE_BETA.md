# M29.14 · Private beta onboarding and release review

**Hold enrollment.** Implementation and synthetic rehearsal only.
No DNS, service, signing, distribution or PC changes are included.

## First owner

Use the single-use owner code from the approved isolated bootstrap on
the independently verified private HTTPS origin. Redemption establishes
the Workspace role and signs the user in. A viewer code joins the existing
team. Open signup and arbitrary tenant creation remain disabled.

1. Review the Workspace name under Members → Workspace settings. Viewers
   can read all metrics. Invite only the intended team.
2. Open Windows setup as an owner. If no signed release is available,
   wait. No Windows token is needed. Keep credentials off the public demo.
3. Compare the executable hash and verify the publisher independently.
   Follow [Windows acceptance](M29_13_WINDOWS.md) on synthetic targets.
   Confirm the private host in the wizard and test locally without a token.
4. On the same download page enter a non-sensitive alias and confirm the
   checks. A missing or superseded release blocks this form before a token
   is generated. Reopen the guide and recheck the replacement if needed.
5. Copy the one-time token only into the verified Agent. Approve one sample,
   then check the scoped receipt within 45 seconds. Start monitoring
   separately. Preserve the profile and queue on a failed first delivery.

The checkbox records a user assertion in the request. It does not prove
execution or transmit local test details. The existing terminal registration
path remains available under Advanced for synthetic rehearsals. Token
rotation and revocation are independent of installer availability.

## Offline operator review

Follow [the release order](M29_12_BETA.md) and the
[private service contract](M25_5_CLOUD.md). Use a clean reviewed build,
an independently pinned DIP_SETUP_PUBLIC_KEY and a protected directory
containing final Authenticode-signed DIP-Setup.exe and DIP-Setup.sig.
Never place a private signing key in the service or repository.

Use the JSON schema in M29.12. Replace the release_verified field with
installer_sha256 containing the independently approved lowercase SHA-256
of the final executable. Keep all remaining fields. Use measured values
and record missing evidence as false. Unknown costs block review.

```sh
uv run python -m deploy.candidate /path/to/release < candidate.json
```

The check reads local files only. It verifies the detached signature over
the specified host and exact bytes. Any failed check or hold returns nonzero.
Zero permits owner review only. Verify Authenticode separately on Windows.
The output includes executable size and the distance to the $13 review
and $15 stop thresholds in cents. Reaching either threshold blocks release.
The legacy estimate command remains available for what-if analysis.

## Infrastructure decision

| Component | Reuse | Evidence needed before enrollment |
| --- | --- | --- |
| Railway | Reviewed service images and private network pattern | Separate private services, no public port, supported read-only release mount, measured memory and all-project monthly spend |
| Supabase | Managed schema and role migrations | Separate empty store, restricted roles, restore test and measured growth including indexes |
| Cloudflare | Tunnel design | Dedicated private origin, verified TLS, no shared cache, independent Host and route checks |
| Grafana | Aggregate monitoring approach | No tenant labels, secrets, SQL or user identifiers in metrics or logs |

No live capacity or price has been verified. At fictional monthly inputs of
$9 + $2 + $1, the margin to review is $1 and the margin to stop is $3.
A 20 MB baseline plus 25 MB/day for one Agent over seven days projects
195 MB. Two Agents project 370 MB and trigger review on a 500 MB quota.
Confirm prior trial shutdown independently. Leave staging automation and
legacy production untouched. Obtain separate authorization for every live
change. On failure follow the preservation and rollback procedure in M29.12.

Run `uv run pytest -q lab/test_cloud_workspace.py tests/test_tenants.py`
and `bash lab/check-managed.sh workspace` in an isolated lab. Require the
Windows 11 matrix, real publisher verification and private routing evidence
before admitting the first user.
