#!/bin/sh
set -eu
umask 077
sh lab/secrets.sh
mkdir -p .secrets/access
if [ ! -s .secrets/mysql_cert ] || [ ! -s .secrets/mysql_key ]; then
  openssl req -x509 -newkey rsa:3072 -nodes -days 365 -subj /CN=mysql \
    -addext subjectAltName=DNS:mysql -keyout .secrets/mysql_key -out .secrets/mysql_cert
fi
