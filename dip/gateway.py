"""Single synthetic installation, bounded live view, no database credentials."""

import asyncio
import hashlib
import hmac
import http.client
import ipaddress
import json
import os
import re
import ssl
from collections import deque
from itertools import pairwise
from pathlib import Path
from time import monotonic, time

import uvicorn
from anyio import to_thread
from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.requests import ClientDisconnect, Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from dip import demo_metrics
from dip.database_health import coverage_check
from dip.origin import hostname
from dip.performance import WINDOW, analyze
from dip.schedule import at, parse
from dip.telemetry import HEARTBEAT, SAMPLES, Heartbeat, Sample, history

SECURITY = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=86400",
}


SIGNALS = {
    "slowdown": "slower",
    "volume": "volume",
    "possible_lock_contention": "lock",
}


RANK = ("volume", "slower", "lock")  # From general to specific.
TOP = 6  # Query groups in the public ranking.
MINUTE = 4  # Sampling intervals behind each ranking.
DAY = 86400  # Findings and outages older than this leave the log.
LOG = 20  # Newest incidents in the public log.
OUTAGES = 10
TRACED = 8  # Newest incidents that keep their intervals.
TRACE_BYTES = 3500  # Their share of the Worker's 8192-byte limit.
SPREAD = 2  # Seconds. Both stamps are whole, so a constant offset can vary by this.
OFFSET = 300  # Seconds. Beyond this someone has to look at the clock.
LOST = 60  # Seconds without a heartbeat before the agent counts as lost.


def aligned(window: list[dict]) -> list[dict]:
    """Remove a steady offset between the two wall clocks for incident rules.

    The rules divide by the Agent's monotonic clock and read waits and counters
    from one sample. A constant offset therefore changes no result. Anything
    that is not constant returns the window unchanged and the shared
    five-second guard rejects it. Works on copies, never on stored samples.
    """
    points = [r["payload"] for r in window]
    offsets = sorted(p["target_time"] - p["observed"] for p in points)
    if max(map(abs, offsets)) <= 5:
        return window
    if (
        offsets[-1] - offsets[0] > SPREAD
        or max(map(abs, offsets)) > OFFSET
        or any(
            abs(b["observed"] - a["observed"] - (b["tick"] - a["tick"])) > 2
            for a, b in pairwise(points)
        )
    ):
        return window
    shift = offsets[len(offsets) // 2]
    return [
        {**r, "payload": {**p, "target_time": p["target_time"] - shift}}
        for r, p in zip(window, points, strict=True)
    ]


def demo_rates(rows: list[dict]) -> str | None:
    """Recover local deltas only in the disposable public projection.

    Never change raw samples. Incident detection uses aligned() instead.
    Require two consecutive intervals with independently advancing clocks.
    """
    stable = 0
    previous = None
    warning = None
    for row in rows:
        p = row["payload"]
        warning = None
        if p["status"] != "available":
            previous = None
            stable = 0
            continue
        offset = p["target_time"] - p["observed"]
        if abs(offset) > 5:
            warning = "unstable"
        if previous is not None:
            dt = p["tick"] - previous["tick"]
            old_offset = previous["target_time"] - previous["observed"]
            comparable = (
                p["engine"] == "postgresql"
                and p["observed"] // 15 == previous["observed"] // 15 + 1
                and all(
                    p[k] == previous[k]
                    for k in ("engine", "epoch", "restart", "reset", "scope")
                )
                and all(p[k] >= previous[k] for k in ("commits", "rollbacks"))
                # Wall timestamps are whole seconds. Do not compare a
                # quantized 14 s step directly to e.g. a 15.001 s tick.
                and abs(dt - 15) <= 0.5
                and abs(offset - old_offset) <= 1
                and all(
                    abs(p[k] - previous[k] - 15) <= 1
                    for k in ("observed", "target_time")
                )
            )
            stable = stable + 1 if comparable else 0
            if row["rate_reason"] == "clock" and max(abs(offset), abs(old_offset)) > 5:
                warning = "unstable"
                if stable >= 2:
                    for k in ("commits", "rollbacks"):
                        row[k + "_per_s"] = (p[k] - previous[k]) / dt
                    warning = "relative"
        previous = p
    return warning


def statement_pair(a: dict, b: dict) -> bool:
    if (
        any(q.get("status") != "available" or q["truncated"] for q in (a, b))
        or a["reset_us"] != b["reset_us"]
        or a["evictions"] != b["evictions"]
    ):
        return False
    after = {g["group"]: g for g in b["groups"]}
    return all(
        g["group"] in after
        and all(after[g["group"]][k] >= g[k] for k in ("calls", "execution_us"))
        for g in a["groups"]
    )


def statement_delta(previous: dict, current: dict) -> tuple[int, int] | None:
    """Counts and microseconds, including verified quiet intervals."""
    a, b = (p.get("queries") or {} for p in (previous, current))
    if not statement_pair(a, b):
        return None
    before = {g["group"]: g for g in a["groups"]}
    calls = time_us = 0
    for g in b["groups"]:
        # A group without an earlier value started from zero.
        old = before.get(g["group"], {"calls": 0, "execution_us": 0})
        calls += g["calls"] - old["calls"]
        time_us += g["execution_us"] - old["execution_us"]
    if not calls and time_us:
        return None
    return calls, time_us


def mean_ms(previous: dict, current: dict) -> float | None:
    delta = statement_delta(previous, current)
    return round(delta[1] / delta[0] / 1000, 3) if delta and delta[0] else None


def ranked(rows: list[dict], labels: dict[str, int]) -> list[list]:
    """Load per query group between two samples. Never returns a group hash.

    Each entry is a local number, calls/s, execution ms/s, mean ms and sampled
    lock waits. The number only says that two readings mean the same group.
    """
    first, last = rows[0], rows[-1]
    a, b = first.get("queries") or {}, last.get("queries") or {}
    statements = [r.get("queries") or {} for r in rows]
    if not all(statement_pair(x, y) for x, y in pairwise(statements)):
        return []
    seconds = last["tick"] - first["tick"]
    before = {g["group"]: g for g in a["groups"]}
    result = []
    for g in b["groups"]:
        old = before.get(g["group"], {"calls": 0, "execution_us": 0})
        calls = g["calls"] - old["calls"]
        time_us = g["execution_us"] - old["execution_us"]
        if calls < 0 or time_us < 0:
            return []
        if calls:
            label = labels.setdefault(g["group"], len(labels) + 1)
            result.append(
                [
                    label,
                    round(calls / seconds, 2),
                    round(time_us / 1000 / seconds, 2),
                    round(time_us / 1000 / calls, 3),
                    g["locks"],
                ]
            )
    return sorted(result, key=lambda r: (-r[2], r[0]))[:TOP]


def trace(window: list[dict], group: str) -> list[list]:
    """Calls/s, execution ms/s and sampled lock waits per interval of one group."""
    result = []
    previous = None
    for row in window:
        p = row["payload"]
        g = next(g for g in p["queries"]["groups"] if g["group"] == group)
        if previous:
            tick, old = previous
            seconds = p["tick"] - tick
            result.append(
                [
                    round((g["calls"] - old["calls"]) / seconds, 2),
                    round(
                        (g["execution_us"] - old["execution_us"]) / 1000 / seconds, 1
                    ),
                    g["locks"],
                ]
            )
        previous = p["tick"], g
    return result


def episodes(found: dict[int, tuple]) -> list[tuple]:
    """Join findings at most a minute apart. Newest first, no group hash.

    Each entry is first and last detection, the end of the strongest window of
    the most specific finding, and its numbers: code, local query number, calls/s
    and mean ms before and during, and sampled lock waits.
    """
    runs: list[list[int]] = []
    for slot in sorted(found):
        if runs and slot - runs[-1][-1] <= 60:
            runs[-1].append(slot)
        else:
            runs.append([slot])
    result = []
    for run in reversed(runs[-LOG:]):
        # A rate change is what a volume finding is about. Else compare time.
        peak = max(
            run,
            key=lambda s: (
                RANK.index(found[s][0]),
                found[s][3 if found[s][0] == "volume" else 5],
            ),
        )
        result.append((run[0], run[-1], peak, *found[peak]))
    return result


class Feed:
    """Only already accepted scalar measurements can enter this projection.

    Holds 16 minutes so that the oldest visible point still has the six-minute
    window that the query rules need. The incident log keeps only the numbers
    behind each finding, for one day at most. The newest incidents also keep the
    intervals of their strongest window.
    """

    def __init__(self, measured=False):
        self.coverage = demo_metrics.Coverage() if measured else None
        self.latest = None
        self.comparisons = {}
        self.beat = None
        self.rows: dict[int, dict] = {}
        self.signals: dict[int, list[str] | None] = {}
        self.points: list[tuple] = []
        self.clock_warning: str | None = None
        self.labels: dict[str, int] = {}
        self.quiet = 0
        self.queries: list[list] = []
        self.since: int | None = None
        self.found: dict[int, tuple] = {}
        self.traces: dict[int, list[list]] = {}
        self.incidents: list[tuple] = []
        # First and last heartbeat around a silence, and the recovered slots.
        self.outages: deque[tuple[int, int, set[int]]] = deque(maxlen=OUTAGES)

    def record(self, event: Heartbeat | Sample):
        if self.since is None:
            self.since = event.observed
        if isinstance(event, Heartbeat):
            if not self.beat or event.observed >= self.beat.observed:
                if self.beat and event.observed - self.beat.observed > LOST:
                    start, end = self.beat.observed, event.observed
                    inside = {s for s in self.rows if start // 15 < s // 15 < end // 15}
                    self.outages.append((start, end, inside))
                self.beat = event
            return
        slot = event.observed // 15 * 15
        for start, end, recovered in self.outages:
            if start // 15 < slot // 15 < end // 15:
                recovered.add(slot)
        self.rows[slot] = {"slot": slot, "payload": event.model_dump(mode="json")}
        if self.coverage:
            self.coverage.add(self.rows[slot])
        for old in sorted(self.rows)[:-64]:
            del self.rows[old]
            self.signals.pop(old, None)
        # Late samples can complete windows that end up to six minutes later.
        for end in self.rows:
            if slot <= end <= slot + WINDOW:
                self.signals[end] = self.detect(end)
        if self.coverage:
            self.latest = demo_metrics.latest([self.rows[k] for k in sorted(self.rows)])
        self.points = self.project()
        for old in [s for s in self.found if s < max(self.rows) - DAY]:
            del self.found[old]
        self.incidents = episodes(self.found)
        shown = {peak for _, _, peak, *_ in self.incidents[:TRACED]}
        self.traces = {s: t for s, t in self.traces.items() if s in shown}

        self.comparisons = {s: t for s, t in self.comparisons.items() if s in shown}

    def detect(self, end: int) -> list[str] | None:
        self.found.pop(end, None)
        self.traces.pop(end, None)
        self.comparisons.pop(end, None)
        window = [
            self.rows[s]
            for s in range(end - WINDOW, end + 1, 15)
            if s in self.rows and self.rows[s]["payload"]["status"] == "available"
        ]
        if len(window) != WINDOW // 15 + 1:
            return None
        window = aligned(window)
        report = analyze(window, end)
        if report["assessment"]["status"] == "insufficient":
            return None
        if report["findings"]:
            main = max(
                report["findings"],
                key=lambda f: (
                    RANK.index(SIGNALS[f["code"]]),
                    f["change_ms_per_s"],
                    f["group"],
                ),
            )
            before, during = main["baseline"], main["current"]
            self.found[end] = (
                SIGNALS[main["code"]],
                self.label(main["group"]),
                round(before["calls_per_s"], 2),
                round(during["calls_per_s"], 2),
                round(before["mean_ms"], 2),
                round(during["mean_ms"], 2),
                during["lock_samples"],
            )
            self.traces[end] = trace(window, main["group"])
            if self.coverage:
                self.comparisons[end] = demo_metrics.compare(window, end)
        return sorted({SIGNALS[f["code"]] for f in report["findings"]})

    def details(self, now: int) -> list[list]:
        """Age of the window end and its intervals, in the order of the log."""
        result = []
        room = TRACE_BYTES
        for _, end, peak, *_ in self.incidents[:TRACED]:
            if end <= now - DAY:
                break
            entry = [max(0, now - peak), self.traces.get(peak, [])]
            room -= len(json.dumps(entry))
            if room < 0:
                break
            result.append(entry)
        return result

    def label(self, group: str) -> int:
        return self.labels.setdefault(group, len(self.labels) + 1)

    def project(self) -> list[tuple]:
        points = []
        previous = None
        rows = history([dict(self.rows[s]) for s in sorted(self.rows)])
        self.clock_warning = demo_rates(rows)
        recent = rows[-MINUTE - 1 :]
        comparable = len(recent) > MINUTE and all(
            r["commits_per_s"] is not None for r in recent[1:]
        )
        self.quiet = 0
        for a, b in reversed(list(pairwise(recent))):
            if b["commits_per_s"] is None or statement_delta(
                a["payload"], b["payload"]
            ) != (0, 0):
                break
            self.quiet += 1
        if len(self.labels) > 500:  # Statistics hold 100 groups. Bound churn.
            self.labels.clear()
            self.found.clear()  # Its numbers would point at other groups.
            self.traces.clear()
            self.comparisons.clear()
        self.queries = (
            ranked([r["payload"] for r in recent], self.labels) if comparable else []
        )
        for row in rows:
            p = row["payload"]
            commits = row["commits_per_s"]
            rollbacks = row["rollbacks_per_s"]
            points.append(
                (
                    p["observed"],
                    p["active"],
                    p["waits"],
                    None if commits is None else round(commits, 2),
                    None if rollbacks is None else round(rollbacks, 2),
                    None if commits is None else mean_ms(previous, p),
                    self.signals.get(row["slot"]),
                )
            )
            previous = p
        return points

    def snapshot(self, now: int) -> dict:
        beat = self.beat if self.beat and self.beat.observed > now - 600 else None
        extra = {}
        if self.quiet and self.points and 0 <= now - self.points[-1][0] < 45:
            extra["quiet"] = self.quiet
        if self.clock_warning and self.points and 0 <= now - self.points[-1][0] < 45:
            extra["clock"] = self.clock_warning
        if self.coverage:
            days = self.coverage.report(now)
            extra["week"] = days
            if days:
                extra["review"] = coverage_check(
                    sum(d[2] for d in days),
                    sum(d[0] for d in days),
                    sum(d[4] for d in days),
                )
            extra["measured"] = (
                self.latest
                if self.points and 0 <= now - self.points[-1][0] < 45
                else None
            )
            extra["comparisons"] = [
                self.comparisons.get(peak)
                for _, end, peak, *_ in self.incidents[:TRACED]
                if end > now - DAY
            ]
        return {
            **extra,
            "heartbeat": max(0, now - beat.observed) if beat else None,
            "agent": [beat.status, beat.queued, beat.dropped, beat.storage_error]
            if beat
            else None,
            "points": [
                [max(0, now - p[0]), *p[1:]] for p in self.points if p[0] > now - 600
            ],
            # The page shows this as current load, so it expires with the sample.
            "queries": self.queries
            if self.points and self.points[-1][0] > now - 45
            else [],
            "since": None if self.since is None else max(0, now - self.since),
            "incidents": [
                [max(0, now - start), max(0, now - end), *facts]
                for start, end, _, *facts in self.incidents
                if end > now - DAY
            ],
            "details": self.details(now),
            "outages": [
                [
                    max(0, now - start),
                    max(0, now - end),
                    len(recovered),
                    end // 15 - start // 15 - 1,
                ]
                for start, end, recovered in reversed(self.outages)
                if end > now - DAY
            ],
        }


def forward(path: str, body: bytes, auth: str, trust: ssl.SSLContext) -> int:
    conn = http.client.HTTPSConnection(
        "dip-receiver.railway.internal", 9443, context=trust, timeout=2
    )
    try:
        conn.request(
            "POST",
            path,
            body,
            {"Content-Type": "application/json", "Authorization": auth},
        )
        code = conn.getresponse().status
        return (
            code if code in {200, 201, 401, 409, 413, 415, 422, 428, 429, 503} else 502
        )
    except (OSError, http.client.HTTPException):
        return 502
    finally:
        conn.close()


def address(value: str) -> str:
    if "%" in value:
        raise ValueError("Scoped address")
    ip = ipaddress.ip_address(value)
    if ip.is_unspecified or ip.is_multicast:
        raise ValueError("Invalid unicast address")
    return str(getattr(ip, "ipv4_mapped", None) or ip)


class Refused(Exception):
    """A request stopped at the trust boundary before any body is read."""

    def __init__(self, status: int):
        self.status = status


class Direct:
    """ADR 0020 profile. Exclusive socket peers overwrite the client address."""

    def __init__(self, host: str, peers: str):
        self.host = host
        self.trusted = {address(item.strip()) for item in peers.split(",")}

    def admit(self, request: Request) -> str:
        h = request.headers
        sources = h.getlist("x-forwarded-for")
        if not request.client or len(sources) != 1 or "forwarded" in h:
            raise Refused(403)
        try:
            if address(request.client.host) not in self.trusted:
                raise Refused(403)
            source = address(sources[0])
        except ValueError:
            raise Refused(403) from None
        if h.getlist("host") != [self.host] or h.getlist("x-forwarded-proto") != [
            "https"
        ]:
            raise Refused(403)
        return source

    def reserve(self, request: Request) -> None:
        """Nothing to consume. The peer is the credential."""

    def intact(self, request: Request, body: bytes) -> bool:
        return True


def create_app(
    host: str, digest: str, trust: ssl.SSLContext, peers: str, schedule: str = ""
) -> Starlette:
    return build(digest, trust, Direct(host, peers), schedule)


def fit_view(view):
    """Drop whole oldest entries only. Keep incident/trace associations intact."""
    if len(JSONResponse(view).body) <= 8192:
        return
    view["limited"] = True
    for key in ("details", "incidents", "points"):
        while len(view[key]) > 1:
            if len(JSONResponse(view).body) <= 8192:
                return
            if key == "points":
                view[key].pop(0)
            else:
                view[key].pop()
                if key == "incidents":
                    del view["comparisons"][len(view[key]) :]
    if len(JSONResponse(view).body) > 8192:
        view["details"] = []


def build(
    digest: str,
    trust: ssl.SSLContext,
    boundary,
    schedule: str = "",
    *,
    measured: bool = False,
) -> Starlette:
    if not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError("Expected the SHA-256 fingerprint of a synthetic installation")
    feed = Feed(measured)
    phases = parse(schedule) if schedule else None

    def view(now: float) -> dict:
        # The calendar is an expectation, never a measurement. Say nothing
        # unless an operator declared that the generator follows it.
        phase = at(phases, now) if phases else None
        result = {
            **feed.snapshot(int(now)),
            "schedule": [phase.name, phase.left] if phase else None,
        }

        if measured:
            fit_view(result)
        return result

    reads, writes = deque(), deque()
    slots = asyncio.Semaphore(8)
    assets = {
        path: (Path(__file__).parent / "live" / file).read_bytes()
        for path, file in [
            ("/", "index.html"),
            ("/live.css", "live.css"),
            ("/live.js", "live.js"),
        ]
    }

    async def handle(request: Request) -> Response:
        h = request.headers
        path = request.scope["path"]
        try:
            source = boundary.admit(request)
        except Refused as error:
            return Response(status_code=error.status)
        if request.scope["raw_path"] != path.encode() or request.scope["query_string"]:
            return Response(status_code=404)
        post = request.method == "POST"
        bucket = writes if post else reads
        now = monotonic()
        while bucket and bucket[0][0] <= now - 1:
            bucket.popleft()
        if len(bucket) >= (12 if post else 40) or sum(
            ip == source for _, ip in bucket
        ) >= (8 if post else 16):
            return Response(status_code=429)
        bucket.append((now, source))
        try:
            boundary.reserve(request)
        except Refused as error:
            return Response(status_code=error.status)
        if not post:
            if path == "/live.json":
                return JSONResponse(view(time()), headers=SECURITY)
            mime = {
                "/": "text/html",
                "/live.css": "text/css",
                "/live.js": "text/javascript",
            }
            return Response(assets[path], media_type=mime[path], headers=SECURITY)

        auth = h.getlist("authorization")
        if (
            "cookie" in h
            or "origin" in h
            or len(auth) != 1
            or not re.fullmatch(r"Bearer [A-Za-z0-9_-]{43}", auth[0])
            or not hmac.compare_digest(
                hashlib.sha256(auth[0][7:].encode()).hexdigest(), digest
            )
        ):
            return Response(status_code=401)
        if h.getlist("content-type") != ["application/json"] or "content-encoding" in h:
            return Response(status_code=415)
        if slots.locked():
            return Response(status_code=503)
        try:
            async with slots, asyncio.timeout(5):
                data = bytearray()
                async for chunk in request.stream():
                    if len(data) + len(chunk) > (2048 if path == HEARTBEAT else 20480):
                        return Response(status_code=413)
                    data.extend(chunk)
                if not boundary.intact(request, bytes(data)):
                    return Response(status_code=403)
                event = (
                    Heartbeat if path == HEARTBEAT else Sample
                ).model_validate_json(data)
                if measured and event.engine != "postgresql":
                    return Response(status_code=422)
                if (
                    not measured
                    and isinstance(event, Sample)
                    and (event.health is not None or event.sessions is not None)
                ):
                    # Other profiles reject the extended blocks by default.
                    return Response(status_code=422)
                status = await to_thread.run_sync(
                    forward, path, bytes(data), auth[0], trust
                )
                if status == 201:
                    feed.record(event)
                return Response(status_code=status)
        except ValidationError:
            return Response(status_code=422)
        except (TimeoutError, ClientDisconnect):
            return Response(status_code=503)

    app = Starlette(
        routes=[
            *(Route(path, handle, methods=["GET"]) for path in (*assets, "/live.json")),
            *(Route(path, handle, methods=["POST"]) for path in (HEARTBEAT, SAMPLES)),
        ]
    )
    app.router.redirect_slashes = False
    return app


def isolated(env) -> bool:
    """Neither gateway profile may hold operator, database or agent secrets."""
    return "PRIVATE KEY" not in env["DIP_RECEIVER_CA_PEM"] and not any(
        k.endswith("_PASSWORD")
        or k
        in {
            "DATABASE_URL",
            "DIP_AGENT_TOKEN",
            "DIP_RECEIVER_KEY_PEM",
            "RAILWAY_TCP_PROXY_DOMAIN",
            "RAILWAY_TOKEN",
            "RAILWAY_API_TOKEN",
            "SUPABASE_SERVICE_ROLE_KEY",
            "STORE_HOST",
            "TARGET_HOST",
            "PGPASSWORD",
        }
        for k in env
    )


def receiver_trust(ca: str) -> ssl.SSLContext:
    trust = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    trust.load_verify_locations(cadata=ca)
    return trust


def main() -> None:
    env = os.environ
    host = hostname(env["RAILWAY_PUBLIC_DOMAIN"])
    if (
        env.get("RAILWAY_ENVIRONMENT_NAME") != "staging"
        or env.get("RAILWAY_SERVICE_NAME") != "dip-gateway"
        or not host.endswith(".up.railway.app")
        or not isolated(env)
    ):
        raise ValueError("Expected an isolated staging gateway")
    trust = receiver_trust(env["DIP_RECEIVER_CA_PEM"])
    app = create_app(
        host,
        env["DIP_DEMO_SHA256"],
        trust,
        env["DIP_EDGE_PEERS"],
        env.get("DIP_SCHEDULE", ""),
    )
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=int(env["PORT"]),
        proxy_headers=False,
        access_log=False,
        server_header=False,
        ws="none",
        limit_concurrency=64,
        timeout_keep_alive=4,
    )


if __name__ == "__main__":
    main()
