#!/bin/bash
set -eu
for key in mysql_root mysql_observer mysql_lab mysql_key mysql_cert; do
    install -o mysql -m 400 "/run/secrets/$key" "/dev/shm/$key"
done
if [[ -f /run/secrets/mysql_benchmark ]]; then
    install -o mysql -m 400 /run/secrets/mysql_benchmark /dev/shm/mysql_benchmark
fi
exec /usr/local/bin/docker-entrypoint.sh mysqld --require-secure-transport=ON --ssl-cert=/dev/shm/mysql_cert --ssl-key=/dev/shm/mysql_key
