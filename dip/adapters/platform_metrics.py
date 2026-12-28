"""Read-only inputs for the isolated DIP staging exporter."""

import json
import math
import os
import re
import subprocess
from time import monotonic, time
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import UUID

import psycopg

from dip.config import ca_file

FEED = "dip-ingress.dip-staging-741e6515.workers.dev"
SERVICES = frozenset(
    ("dip-agent", "dip-ingress", "dip-receiver", "dip-workload", "dip-demo-target")
)
RAIL = {
    "service_cpu_cores": ("metric railway.cpu.time | rate | sum by service", "1"),
    "service_memory_bytes": (
        "metric railway.memory.usage rollup last | sum by service",
        "By",
    ),
    "agent_volume_used_bytes": (
        "metric railway.volume.usage {service=dip-agent} rollup last | sum by service",
        "By",
    ),
}


def number(value):
    if (
        type(value) not in (int, float)
        or not math.isfinite(value)
        or not 0 <= value <= 2**63 - 1
    ):
        raise ValueError("invalid measurement")
    return value


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def public_feed():
    start = monotonic()
    request = Request(
        f"https://{FEED}/live.json",
        headers={
            "Accept": "application/json",
            "User-Agent": "DIP-Platform-Monitor/1.0",
        },
    )
    with build_opener(NoRedirect()).open(request, timeout=5) as response:
        data = response.read(8193)
        if (
            response.status != 200
            or len(data) > 8192
            or response.headers.get_content_type() != "application/json"
        ):
            raise ValueError("feed unavailable")
        view = json.loads(data)
    result = {
        ("feed_duration_seconds", ""): monotonic() - start,
        ("feed_success", ""): 1,
    }
    beat, agent, points = view["heartbeat"], view["agent"], view["points"]
    if not isinstance(points, list) or len(points) > 41:
        raise ValueError("invalid points")
    if points:
        result["sample_age_seconds", ""] = number(points[-1][0])
    if beat is not None:
        _, queued, dropped, error = agent
        if type(error) is not bool:
            raise ValueError("invalid heartbeat")
        result.update(
            {
                ("agent_heartbeat_age_seconds", ""): number(beat),
                ("agent_queued_samples", ""): number(queued),
                ("agent_dropped_samples", ""): number(dropped),
                ("agent_storage_error", ""): int(error),
            }
        )
    elif agent is not None:
        raise ValueError("unexpected agent")
    return result


def cli(*args):
    # Keep the Grafana and database credentials out of the child process.
    env = {
        k: os.environ[k]
        for k in ("PATH", "HOME", "RAILWAY_API_TOKEN")
        if k in os.environ
    }
    output = subprocess.run(
        ["railway", *args, "--json"],
        env=env,
        cwd="/",
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=10,
        check=True,
    )
    if len(output.stdout) > 262144:
        raise ValueError("oversized response")
    return json.loads(output.stdout)


def query(expression, *options):
    expected = str(UUID(os.environ["DIP_METRICS_ENVIRONMENT_ID"]))
    data = cli(
        "o11y",
        "query",
        expression,
        "--project",
        "dip-staging",
        "--environment",
        "staging",
        *options,
    )
    env = data["environment"]
    if env["id"] != expected or env["name"] != "staging":
        raise ValueError("wrong environment")
    return data


def railway(metric):
    expression, unit = RAIL[metric]
    data = query(expression, "--since", "5m", "--step", "60s")["series"]
    if data["unit"] != unit:
        raise ValueError("unexpected units")
    result = {}
    now = time()
    for series in data["series"]:
        name = series["names"].get("service")
        if name not in SERVICES:
            continue
        if metric == "agent_volume_used_bytes":
            if name != "dip-agent":
                continue
            name = ""
        pairs = list(zip(data["timestamps"], series["values"], strict=True))
        for timestamp, value in reversed(pairs):
            if value is not None and 0 <= now - number(timestamp) <= 180:
                result[metric, name] = number(value)
                break
    return result


def disk():
    # Only parse the existing disk diagnostic. No remote shell or file access.
    data = query(
        "logs {service=dip-agent message:agent_disk}",
        "--since",
        "20m",
        "--columns",
        "message",
        "--limit",
        "1",
    )["rows"]
    if [c["name"] for c in data["columns"]] != ["message"] or not data["rows"]:
        return {}
    snapshot = json.loads(data["rows"][0][0])["agent_disk"]
    if not 0 <= time() - number(snapshot["observed"]) <= 1200:
        return {}
    return {("agent_files_allocated_bytes", ""): number(snapshot["accounted_bytes"])}


def bill():
    workspace = str(UUID(os.environ["DIP_METRICS_WORKSPACE_ID"]))
    data = cli("usage", "--workspace", workspace)
    if data["workspace"]["id"] != workspace or data["isCurrentPeriod"] is not True:
        raise ValueError("wrong billing scope")
    return {("railway_projected_usd", ""): number(data["estimatedBillDollars"])}


def store_size():
    ref = os.environ["DIP_METRICS_STORE_REF"]
    host = os.getenv("DIP_METRICS_STORE_HOST", f"db.{ref}.supabase.co")
    user = "dip_metrics"
    if (
        not re.fullmatch("[a-z0-9]{20}", ref)
        or not ca_file()
        or any(k.startswith("PG") for k in os.environ)
    ):
        raise ValueError("invalid store configuration")
    if host != f"db.{ref}.supabase.co":
        if not re.fullmatch(r"aws-[0-9]+-[a-z0-9-]+\.pooler\.supabase\.com", host):
            raise ValueError("invalid pooler")
        user += "." + ref
    with psycopg.connect(
        host=host,
        port=5432,
        user=user,
        dbname="postgres",
        password=os.environ["DIP_METRICS_STORE_PASSWORD"],
        sslmode="verify-full",
        sslrootcert=ca_file(),
        gssencmode="disable",
        connect_timeout=5,
        prepare_threshold=None,
    ) as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        conn.execute("SET LOCAL statement_timeout='3s'")
        conn.execute("SET LOCAL search_path=pg_catalog")
        size = conn.execute("""SELECT pg_database_size(current_database())
            FROM pg_roles WHERE rolname=current_user AND rolname='dip_metrics'
            AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
            AND NOT has_schema_privilege('tenancy','USAGE')
            AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=pg_roles.oid)""").fetchone()
        if not size:
            raise ValueError("unexpected role")
        return {("store_size_bytes", ""): number(size[0])}
