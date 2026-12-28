"""Bounded staging observations. No writes unless explicitly sent to Grafana Cloud."""

import argparse
import base64
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from http.client import HTTPException, HTTPSConnection
from time import sleep, time, time_ns

from google.protobuf.message import DecodeError
from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
    ExportMetricsServiceRequest,
    ExportMetricsServiceResponse,
)

from dip.adapters import platform_metrics as sources
from dip.origin import hostname

GAUGES = frozenset(
    (
        "agent_heartbeat_age_seconds",
        "agent_queued_samples",
        "agent_dropped_samples",
        "agent_storage_error",
        "sample_age_seconds",
        "feed_duration_seconds",
        "feed_success",
        "agent_files_allocated_bytes",
        "store_size_bytes",
        "railway_projected_usd",
        "total_projected_usd",
        *sources.RAIL,
    )
)


def collect():
    jobs = {"feed": sources.public_feed}
    if os.getenv("DIP_METRICS_ENVIRONMENT_ID"):
        jobs.update(
            {metric: partial(sources.railway, metric) for metric in sources.RAIL}
        )
        if os.getenv("DIP_METRICS_DISK_LOG") == "1":
            jobs["disk"] = sources.disk
    if os.getenv("DIP_METRICS_WORKSPACE_ID"):
        jobs["billing"] = sources.bill
    if os.getenv("DIP_METRICS_STORE_REF"):
        jobs["store"] = sources.store_size
    samples = {}
    missing = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        tasks = {name: pool.submit(fn) for name, fn in jobs.items()}
        for name, task in tasks.items():
            try:
                values = task.result()
                if not values:
                    raise ValueError("missing source")
                samples.update(values)
            except (
                OSError,
                HTTPException,
                ValueError,
                LookupError,
                TypeError,
                AttributeError,
                OverflowError,
                subprocess.SubprocessError,
                sources.psycopg.Error,
            ):
                # Independent upstreams. Never log exceptions or raw responses.
                missing.append(name)
                if name == "feed":
                    samples["feed_success", ""] = 0
    if ("railway_projected_usd", "") in samples and os.getenv(
        "DIP_OTHER_PROVIDERS_USD"
    ):
        try:
            if not 0 <= time() - int(os.environ["DIP_OTHER_PROVIDERS_AS_OF"]) <= 86400:
                raise ValueError("stale forecast")
            samples["total_projected_usd", ""] = samples[
                "railway_projected_usd", ""
            ] + sources.number(float(os.environ["DIP_OTHER_PROVIDERS_USD"]))
        except (KeyError, ValueError, OverflowError):
            missing.append("other_costs")
    return samples, missing


def encode(samples):
    request = ExportMetricsServiceRequest()
    scope = request.resource_metrics.add().scope_metrics.add()
    scope.scope.name = "dip.platform"
    timestamp = time_ns()
    gauges = {}
    for (name, service), value in sorted(samples.items()):
        per_service = name in ("service_cpu_cores", "service_memory_bytes")
        if name not in GAUGES or (
            service not in sources.SERVICES if per_service else service != ""
        ):
            raise ValueError("invalid series")
        if name not in gauges:
            gauges[name] = scope.metrics.add(name="dip_" + name).gauge
        point = gauges[name].data_points.add(
            time_unix_nano=timestamp, as_double=sources.number(value)
        )
        point.attributes.add(key="environment").value.string_value = "staging"
        if service:
            point.attributes.add(key="service").value.string_value = service
    return request.SerializeToString()


# Pin the additional AWS routing label to the staging stack gateway.
REGIONAL_GATEWAY = "otlp-gateway-prod-ap-northeast-1.aws-ap-northeast-2-0.grafana.net"


def send(body):
    host = hostname(os.environ["DIP_OTLP_HOST"])
    user = os.environ["DIP_OTLP_INSTANCE"]
    token = os.environ["DIP_OTLP_TOKEN"]
    if (
        (
            host != REGIONAL_GATEWAY
            and not re.fullmatch(r"otlp-gateway-prod-[a-z0-9-]+\.grafana\.net", host)
        )
        or not re.fullmatch("[0-9]+", user)
        or not token
        or len(body) > 16384
    ):
        raise ValueError("invalid OTLP configuration")
    auth = base64.b64encode(f"{user}:{token}".encode()).decode()
    conn = HTTPSConnection(host, timeout=8)
    try:
        conn.request(
            "POST",
            "/otlp/v1/metrics",
            body,
            {
                "Authorization": "Basic " + auth,
                "Content-Type": "application/x-protobuf",
            },
        )
        response = conn.getresponse()
        raw = response.read(8193)
        if (
            response.status != 200
            or response.headers.get_content_type() != "application/x-protobuf"
            or len(raw) > 8192
        ):
            raise ValueError("OTLP rejected")
        if ExportMetricsServiceResponse.FromString(
            raw
        ).partial_success.rejected_data_points:
            raise ValueError("partial rejection")
    finally:
        conn.close()


def run_once(submit):
    samples, missing = collect()
    print("Series:", len(samples), "Unavailable:", ",".join(missing) or "none")
    print(
        "Missing families:",
        ", ".join(sorted(GAUGES - {name for name, _ in samples})) or "none",
    )
    if not submit:
        print("Dry run. No metrics sent.")
        return int(bool(missing))
    try:
        send(encode(samples))
    except (OSError, HTTPException, ValueError, KeyError, DecodeError):
        print("Export failed. Check credentials and OTLP endpoint.")
        return 2
    print("OTLP batch accepted.")
    return int(bool(missing))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--send", action="store_true", help="Submit staging metrics after approval"
    )
    parser.add_argument(
        "--cycles",
        type=int,
        default=1,
        help="Run 1 to 5 foreground checks, one minute apart",
    )
    args = parser.parse_args()
    if not 1 <= args.cycles <= 5:
        parser.error("expected 1 to 5 cycles")
    status = 0
    for i in range(args.cycles):
        if i:
            sleep(60)
        status = max(status, run_once(args.send))
        if status == 2:
            break
    return status


if __name__ == "__main__":
    raise SystemExit(main())
