"""Private Workspace connector. Validate isolation, then become cloudflared.

The route comes from the remotely managed tunnel. This process pins only the
public CA that the route references. It never sees a database credential.
"""

import os
import re
import ssl
from pathlib import Path

TRUST = Path("/run/dip-trust/workspace-ca.pem")
CLOUDFLARED = (
    "/usr/local/bin/cloudflared",
    "tunnel",
    "--no-autoupdate",
    "--loglevel",
    "warn",  # Debug output would include request headers.
    "--metrics",
    "127.0.0.1:20241",
    "--management-diagnostics=false",
    "--grace-period",
    "5s",
    "run",
)
# Supplied by the image or by Railway. Anything else is refused by name.
OWN = {"TUNNEL_TOKEN", "DIP_WORKSPACE_CA_PEM"}
FORBIDDEN = re.compile(
    r"DIP_|STORE_|TARGET_|PG|OBSERVER_|SUPABASE_|CLOUDFLARE_|CF_|TUNNEL_|DATABASE_URL$"
    r"|.*(_PASSWORD|_KEY_PEM)$|RAILWAY_(PUBLIC_DOMAIN|TCP_PROXY_DOMAIN|TOKEN|API_TOKEN)$"
)


def configure(env) -> tuple[str, str]:
    token = env.get("TUNNEL_TOKEN", "")
    pem = env.get("DIP_WORKSPACE_CA_PEM", "")
    if (
        env.get("RAILWAY_ENVIRONMENT_NAME") != "staging"
        or env.get("RAILWAY_SERVICE_NAME") != "dip-tunnel"
        or not re.fullmatch(r"[A-Za-z0-9+/_=-]{40,1024}", token)
        or any(key not in OWN and FORBIDDEN.match(key) for key in env)
    ):
        raise ValueError("Expected an isolated private staging connector")
    if "PRIVATE KEY" in pem or "-----BEGIN CERTIFICATE-----" not in pem:
        raise ValueError("Expected the public Workspace CA")
    try:
        ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).load_verify_locations(cadata=pem)
    except (ValueError, ssl.SSLError):
        raise ValueError("Expected the public Workspace CA") from None
    return token, pem


def main() -> None:
    token, pem = configure(os.environ)
    TRUST.write_text(pem, encoding="ascii")
    # Replace this process, so that no interpreter stays resident.
    os.execve(
        CLOUDFLARED[0],
        CLOUDFLARED,
        {
            "PATH": "/usr/bin:/bin",
            "HOME": "/tmp",
            "SSL_CERT_FILE": "/etc/ssl/certs/ca-certificates.crt",
            "TUNNEL_TOKEN": token,
        },
    )


if __name__ == "__main__":
    main()
