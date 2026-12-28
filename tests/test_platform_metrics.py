import json
import os
import sys
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from dip import platform_metrics as monitor
from dip.adapters import platform_metrics as source

NAMES = [
    "dip_agent_heartbeat_age_seconds",
    "dip_agent_queued_samples",
    "dip_agent_dropped_samples",
    "dip_agent_storage_error",
    "dip_sample_age_seconds",
    "dip_feed_duration_seconds",
    "dip_feed_success",
    "dip_agent_volume_used_bytes",
    "dip_agent_files_allocated_bytes",
    "dip_store_size_bytes",
    "dip_service_cpu_cores",
    "dip_service_memory_bytes",
    "dip_railway_projected_usd",
    "dip_total_projected_usd",
]
NOW = 1800000000


@pytest.fixture(autouse=True)
def sandbox(monkeypatch):
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.setattr(source, "time", lambda: NOW)
    monkeypatch.setattr(monitor, "time", lambda: NOW)
    monkeypatch.setattr(source, "build_opener", MagicMock())
    monkeypatch.setattr(source.subprocess, "run", MagicMock())
    monkeypatch.setattr(source.psycopg, "connect", MagicMock())
    monkeypatch.setattr(monitor, "HTTPSConnection", MagicMock())
    monkeypatch.setattr(sys, "argv", ["metrics"])


def feed(data):
    response = source.build_opener.return_value.open.return_value.__enter__.return_value
    response.status = 200
    response.headers.get_content_type.return_value = "application/json"
    response.read.return_value = json.dumps(data).encode()


def test_dashboard_contract_and_redaction(monkeypatch):
    feed(
        {
            "heartbeat": 3,
            "agent": ["available", 0, 0, False],
            "points": [[7, 1, 2]],
            "private": "canary",
        }
    )
    env = str(uuid4())
    os.environ.update(
        DIP_METRICS_ENVIRONMENT_ID=env,
        DIP_METRICS_STORE_REF="a" * 20,
        DIP_METRICS_WORKSPACE_ID=env,
        DIP_METRICS_DISK_LOG="1",
        DIP_CA_FILE="/test",
        DIP_METRICS_STORE_PASSWORD="canary",
        DIP_OTHER_PROVIDERS_USD="1.75",
        DIP_OTHER_PROVIDERS_AS_OF=str(NOW),
    )
    conn = source.psycopg.connect.return_value.__enter__.return_value
    conn.execute.return_value.fetchone.return_value = (5000,)

    def cli(*args):
        if args[0] == "usage":
            return {
                "workspace": {"id": env},
                "estimatedBillDollars": 7.5,
                "isCurrentPeriod": True,
            }
        data = {"environment": {"name": "staging", "id": env}}
        if args[2].startswith("logs"):
            message = json.dumps(
                {"agent_disk": {"accounted_bytes": 28, "observed": NOW}}
            )
            return data | {
                "rows": {"columns": [{"name": "message"}], "rows": [[message]]}
            }
        data["series"] = {
            "unit": "1" if "cpu" in args[2] else "By",
            "timestamps": [NOW - 60, NOW],
            "series": [
                {"names": {"service": service}, "values": [12, None]}
                for service in [*source.SERVICES, "canary"]
            ],
        }
        return data

    monkeypatch.setattr(source, "cli", cli)
    values, missing = monitor.collect()
    assert not missing and len(values) == 22
    assert values["total_projected_usd", ""] == 9.25
    body = monitor.encode(values)
    assert len(body) < 16384 and b"canary" not in body and env.encode() not in body
    metrics = (
        monitor.ExportMetricsServiceRequest.FromString(body)
        .resource_metrics[0]
        .scope_metrics[0]
        .metrics
    )
    assert {m.name for m in metrics} == set(NAMES)
    for m in metrics:
        for point in m.gauge.data_points:
            labels = {a.key: a.value.string_value for a in point.attributes}
            assert labels.pop("environment") == "staging"
            assert not labels or labels["service"] in source.SERVICES
    assert conn.execute.call_args_list[0].args[0] == "SET TRANSACTION READ ONLY"


def test_missing_never_becomes_zero():
    feed({"heartbeat": None, "agent": None, "points": []})
    values, missing = monitor.collect()
    assert not missing and set(values) == {
        ("feed_success", ""),
        ("feed_duration_seconds", ""),
    }
    feed({"heartbeat": 0, "agent": ["available", 0, 0, "private"], "points": []})
    assert monitor.collect() == ({("feed_success", ""): 0}, ["feed"])


def test_dry_run_and_child_isolation(capsys):
    os.environ.update(
        DIP_OTLP_TOKEN="canary",
        DIP_METRICS_STORE_PASSWORD="canary",
        DIP_METRICS_ENVIRONMENT_ID=str(uuid4()),
        RAILWAY_API_TOKEN="synthetic",
    )
    feed({"heartbeat": None, "agent": None, "points": []})
    source.subprocess.run.return_value.stdout = b'{"environment":{"name":"production"}}'
    assert monitor.main() == 1
    assert "canary" not in capsys.readouterr().out
    assert source.subprocess.run.call_args.kwargs["env"] == {
        "RAILWAY_API_TOKEN": "synthetic"
    }
    monitor.HTTPSConnection.assert_not_called()


@pytest.mark.parametrize(
    "key,value",
    [
        (("raw", ""), 1),
        (("service_cpu_cores", "personal"), 1),
        (("feed_success", ""), float("nan")),
        (("store_size_bytes", ""), -1),
    ],
)
def test_closed_wire(key, value):
    with pytest.raises(ValueError):
        monitor.encode({key: value})


@pytest.mark.parametrize(
    "host",
    [
        "otlp-gateway-prod-test.grafana.net",
        "otlp-gateway-prod-ap-northeast-1.aws-ap-northeast-2-0.grafana.net",
    ],
)
def test_protobuf_transport_and_refusal(host):
    os.environ.update(
        DIP_OTLP_HOST=host,
        DIP_OTLP_INSTANCE="123",
        DIP_OTLP_TOKEN="canary",
    )
    conn = monitor.HTTPSConnection.return_value
    response = conn.getresponse.return_value
    response.status = 200
    response.headers.get_content_type.return_value = "application/x-protobuf"
    response.read.return_value = b""
    body = monitor.encode({("feed_success", ""): 1})
    monitor.send(body)
    assert conn.request.call_args.args[:3] == ("POST", "/otlp/v1/metrics", body)
    rejection = monitor.ExportMetricsServiceResponse()
    rejection.partial_success.rejected_data_points = 1
    response.read.return_value = rejection.SerializeToString()
    with pytest.raises(ValueError):
        monitor.send(body)
    response.status = 302
    with pytest.raises(ValueError):
        monitor.send(body)
    monitor.HTTPSConnection.assert_called_with(host, timeout=8)
    os.environ["DIP_OTLP_HOST"] = "otlp-gateway-prod-test.untrusted.grafana.net"
    with pytest.raises(ValueError):
        monitor.send(body)
    os.environ["DIP_OTLP_HOST"] = host + ".invalid"
    with pytest.raises(ValueError):
        monitor.send(body)
    assert conn.request.call_count == 3


def test_reject_stale_railway_and_wrong_identity(monkeypatch):
    env = str(uuid4())
    os.environ["DIP_METRICS_ENVIRONMENT_ID"] = env
    response = {
        "environment": {"id": env, "name": "staging"},
        "series": {
            "unit": "By",
            "timestamps": [NOW - 500],
            "series": [{"names": {"service": "dip-agent"}, "values": [100]}],
        },
    }
    monkeypatch.setattr(source, "cli", lambda *_: response)
    assert source.railway("service_memory_bytes") == {}
    response["environment"]["id"] = str(uuid4())
    with pytest.raises(ValueError):
        source.railway("service_memory_bytes")


def test_stop_after_rejection(monkeypatch):
    run = MagicMock(side_effect=[0, 2])
    pause = MagicMock()
    monkeypatch.setattr(monitor, "run_once", run)
    monkeypatch.setattr(monitor, "sleep", pause)
    monkeypatch.setattr(sys, "argv", ["metrics", "--send", "--cycles", "5"])
    assert monitor.main() == 2 and run.call_count == 2
    pause.assert_called_once_with(60)
