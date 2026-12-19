FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
RUN --mount=type=secret,id=ca,mode=0444,target=/etc/ssl/certs/ca-certificates.crt sed -i s,http:,https:,g /etc/apt/sources.list.d/debian.sources && apt-get update && apt-get install -y --no-install-recommends sysbench=1.0.20+ds-5 && rm -rf /var/lib/apt/lists/*
USER 10001
ENTRYPOINT ["sysbench"]
