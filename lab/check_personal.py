"""Exercise only a fresh private pair of test containers."""

import hashlib
import json
import os
import re
import secrets
import ssl
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx2

URL = "https://localhost:8444"


def check(root):
    context = ssl.create_default_context(cafile=root / "web/server.crt")

    def client():
        return httpx2.Client(
            base_url=URL, headers={"Origin": URL}, verify=context, trust_env=False
        )

    def sql(query):
        return subprocess.check_output(
            [
                "docker",
                "exec",
                "-i",
                root.joinpath("name").read_text().strip() + "-store",
                "psql",
                "-XqAt",
                "-v",
                "ON_ERROR_STOP=1",
                "-U",
                "postgres",
                "-d",
                "telemetry",
            ],
            input=query,
            text=True,
        ).strip()

    def post(browser, path, status, **data):
        r = browser.post("/" + path, data=data)
        assert r.status_code == status, (path, r.status_code)
        return r.text

    def secret(body):
        return re.search(r'value="([\w-]{43})"', body)[1]

    password = secrets.token_urlsafe()

    def signup(browser, code, handle, status):
        post(
            browser, "signup", status, handle=handle, password=password, invitation=code
        )

    owner, viewer, other = client(), client(), client()
    assert owner.get("/api/v1/me").status_code == 401
    post(owner, "signup", 400, handle="owner", password=password, organization="bypass")
    initial = root.joinpath("bootstrap").read_text().strip()
    signup(owner, initial, "owner", 303)
    signup(other, initial, "other", 401)
    post(owner, "team", 303, action="rename", value="Sales & Orders")

    def invite():
        return secret(post(owner, "team", 200, action="invite"))

    code = invite()
    page = owner.get("/").text
    assert code not in page and "Sales &amp; Orders" in page
    invitation = re.search(r'name="value" value="([a-f0-9-]{36})"', page)[1]
    post(owner, "team", 303, action="cancel", value=invitation)
    signup(other, code, "other", 401)
    code = invite()
    sql("UPDATE tenancy.invitation SET expires=now() WHERE closed IS NULL")
    signup(other, code, "other", 401)
    code = invite()
    signup(viewer, code, "owner", 401)

    def join(i):
        return (
            client()
            .post(
                "/signup",
                data={"invitation": code, "handle": f"user{i}", "password": password},
            )
            .status_code
        )

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(join, range(2))) == [303, 401]
    signup(viewer, invite(), "viewer", 303)
    for path in ("team", "installations", "alerts"):
        post(viewer, path, 403, action="invite")
    digest = hashlib.sha256(viewer.cookies["__Host-dip-workspace"].encode()).hexdigest()
    assert (
        sql(f"""SET ROLE workspace;
    SELECT NOT has_function_privilege(current_user,'tenancy.register(text,text,text)','EXECUTE')
    AND NOT has_function_privilege(current_user,'tenancy.owner_manage(text,text,text,uuid,uuid,text)','EXECUTE')
    AND NOT has_table_privilege(current_user,'tenancy.invitation','SELECT')
    AND NOT tenancy.team_action('{digest}','rename','unsafe')
    AND tenancy.manage('{digest}','register','unsafe',NULL,NULL,repeat('a',64)) IS NULL;""")
        == "t"
    )
    token = secret(post(owner, "installations", 200, action="register", label="shop"))
    page = owner.get("/").text
    assert "Waiting for agent" in page and token not in page
    source = re.search(r'name="installation" value="([a-f0-9-]{36})"', page)[1]
    second = secrets.token_urlsafe(32)
    sql(
        f"INSERT INTO tenancy.invitation(digest) VALUES ('{hashlib.sha256(second.encode()).hexdigest()}')"
    )
    signup(other, second, "other", 303)
    assert "<h3>shop<" not in other.get("/").text
    assert other.get(f"/history/{source}").status_code == 404
    assert other.get(f"/health/{source}").status_code == 404
    assert other.get(f"/sessions/{source}").status_code == 404
    assert other.get(f"/api/v2/installations/{source}/sessions").status_code == 404
    assert other.get(f"/api/v2/installations/{source}/health").status_code == 404
    post(other, "team", 409, action="disable", value="viewer")
    subprocess.run(["./dip-workspace", "order"], check=True)
    subprocess.run(
        ["./dip-workspace", "connect"], input=token + "\n", text=True, check=True
    )
    page = viewer.get("/").text
    assert "Recent" in page and "Manage token" not in page
    assert viewer.get(f"/history/{source}").status_code == 200
    post(owner, "team", 303, action="disable", value="viewer")
    assert viewer.get("/api/v1/me").status_code == 401
    post(viewer, "login", 401, handle="viewer", password=password)
    post(owner, "logout", 303)
    post(owner, "login", 303, handle="owner", password=password)
    return password, source


def ready(server, root):
    for _ in range(180):
        if server.poll() is not None:
            raise RuntimeError("Workspace startup failed")
        if (root / "ready").exists():
            try:
                if (
                    httpx2.get(
                        URL,
                        verify=ssl.create_default_context(
                            cafile=root / "web/server.crt"
                        ),
                        trust_env=False,
                    ).status_code
                    == 200
                ):
                    return
            except httpx2.TransportError:
                pass
        time.sleep(1)
    raise TimeoutError


def resume(root, password, source):
    with httpx2.Client(
        base_url=URL,
        headers={"Origin": URL},
        verify=ssl.create_default_context(cafile=root / "web/server.crt"),
        trust_env=False,
    ) as client:
        assert (
            client.post(
                "/login", data={"handle": "owner", "password": password}
            ).status_code
            == 303
        )
        path = f"/api/v2/installations/{source}/metrics"
        before = client.get(path).json()["items"]
        assert len(before) == 1
        agent = subprocess.Popen(["./dip-workspace", "run"])
        try:
            for _ in range(45):
                time.sleep(1)
                assert agent.poll() is None
                if len(client.get(path).json()["items"]) >= 3:
                    break
            else:
                raise TimeoutError("Expected two additional samples")
            items = client.get(f"/api/v2/installations/{source}/health").json()["items"]
            assert items[1]["size_bytes"] > 0 and items[2]["size_bytes"] is None
            assert items[1]["tps"] is None and items[2]["tps"] is not None
            assert items[2]["deadlocks"] == 0
            assert "Transactions / s" in client.get(f"/health/{source}").text
            state = json.loads(subprocess.check_output(["./dip-workspace", "status"]))
            assert (
                state["dropped"] == state["queued"] == 0 and not state["storage_error"]
            )
        finally:
            agent.terminate()
            agent.wait(timeout=15)
    print("Personal workspace and restart passed")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "home"
        os.environ["DIP_PERSONAL_HOME"] = str(root)
        os.environ.pop("PG_MAJOR", None)
        with open(Path(tmp) / "log", "w") as log:
            server = subprocess.Popen(
                ["./dip-workspace", "start"], stdout=log, stderr=log
            )
            try:
                ready(server, root)
                password, source = check(root)
                server.terminate()
                server.wait(timeout=15)
                subprocess.run(["./dip-workspace", "stop"], check=True)
                server = subprocess.Popen(
                    ["./dip-workspace", "start"], stdout=log, stderr=log
                )
                ready(server, root)
                resume(root, password, source)
            finally:
                server.terminate()
                server.wait(timeout=15)
                if (root / "name").exists():
                    name = (root / "name").read_text().strip()
                    assert re.fullmatch("dip-personal-[0-9a-f]{16}", name)
                    subprocess.run(
                        ["docker", "rm", "-fv", name + "-shop", name + "-store"],
                        check=True,
                    )


if __name__ == "__main__":
    main()
