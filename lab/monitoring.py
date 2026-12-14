"""Exercise the provisioned dashboard and actual rules through Grafana as a viewer."""

import json
import sys
import time
from urllib.parse import urlencode
from urllib.request import urlopen


def read(base: str, path: str) -> dict:
    with urlopen(base + path, timeout=8) as response:
        return json.load(response)


def check(address: str, phase: str) -> None:
    host, port = address.split(":")
    if host != "127.0.0.1" or not port.isdecimal():
        raise ValueError("loopback only")
    base = "http://" + address
    dashboard = read(base, "/api/dashboards/uid/dip-collector")
    assert not dashboard["meta"]["canEdit"]
    panels = dashboard["dashboard"]["panels"]
    assert len(panels) == 7
    proxy = "/api/datasources/proxy/uid/dip-prom/api/v1/"

    def query(expr: str) -> list:
        return read(base, proxy + "query?" + urlencode({"query": expr}))["data"][
            "result"
        ]

    started = time.monotonic()
    while time.monotonic() - started < 150:
        groups = read(base, proxy + "rules")["data"]["groups"]
        if not groups:
            time.sleep(3)
            continue
        rule = groups[0]["rules"][0]
        assert rule["name"] == "DIPCollectorUnavailable" and rule["health"] != "err"
        state = rule["state"]
        rows = query('{job="dip",__name__=~"dip_collector_.*|up"}')
        metrics = {}
        for row in rows:
            assert set(row["metric"]) == {"__name__", "job", "instance"}
            metrics[row["metric"]["__name__"]] = float(row["value"][1])
        assert len(rows) == len(metrics) <= 5
        up = metrics.get("up")
        fresh = metrics.get("dip_collector_fresh")
        failures = metrics.get("dip_collector_failures_total", 0)
        if phase == "down":
            ok = up == 0 and state == "firing"
        elif phase == "stale":
            ok = up == 1 and fresh == 0 and state == "firing" and failures > 0
        else:
            ok = up == fresh == 1 and state == "inactive" and len(rows) == 5
            if phase == "recovered":
                ok = ok and failures > 0
        if ok:
            if phase == "ready":
                for panel in panels[:6]:
                    assert len(query(panel["targets"][0]["expr"])) == 1
            print(
                phase, state, round(time.monotonic() - started, 1), "seconds", metrics
            )
            return
        time.sleep(3)
    raise TimeoutError((phase, state, metrics))


if __name__ == "__main__":
    check(*sys.argv[1:])
