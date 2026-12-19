#!/bin/sh
set -eu
umask 077
mkdir -p .secrets
for role in target_admin store_admin observer workload runtime migrator mysql_root mysql_observer mysql_lab; do
  if [ ! -e ".secrets/$role" ]; then
    openssl rand -hex 32 > ".secrets/$role"
  fi
done
