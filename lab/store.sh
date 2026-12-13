#!/bin/bash
set -euo pipefail
cat /dev/shm/migrator /dev/shm/migrator /dev/shm/runtime /dev/shm/runtime |
  psql -X -U postgres -d postgres -f /deploy/store.sql
