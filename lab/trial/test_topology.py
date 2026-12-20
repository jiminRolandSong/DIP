import json
from unittest.mock import patch

import pytest

from lab.trial.topology import check


def test_internal_bridges_only():
    name = "dip-resume-abcd12345678"
    members = {
        "a": ["lab", "live-a"],
        "b": ["mysql", "live-b"],
        "uplink-a": ["live-a", "receiver"],
        "uplink-b": ["live-b", "receiver"],
        "store": ["telemetry", "receiver"],
    }
    networks = [
        {
            "Name": f"{name}-{key}",
            "Internal": True,
            "Driver": "bridge",
            "Containers": {c: {"Name": f"{name}-{c}"} for c in group},
        }
        for key, group in members.items()
    ]
    with patch("lab.trial.topology.subprocess.check_output") as inspect:
        inspect.return_value = json.dumps(networks)
        check(name)
        networks[0]["Internal"] = False
        inspect.return_value = json.dumps(networks)
        with pytest.raises(ValueError):
            check(name)
        networks[0]["Internal"] = True
        networks[0]["Containers"]["unexpected"] = {"Name": name + "-receiver"}
        inspect.return_value = json.dumps(networks)
        with pytest.raises(ValueError):
            check(name)
