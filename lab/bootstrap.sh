#!/bin/bash
set -eu
# Copy only this container's secrets to private tmpfs before dropping privileges.
for file in /run/secrets/*; do
  install -o postgres -m 400 "$file" "/dev/shm/${file##*/}"
done
exec docker-entrypoint.sh postgres "$@"
