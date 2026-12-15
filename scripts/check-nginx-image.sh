#!/bin/sh
# Validate the exact production image and full ACME-enabled config without issuing certificates.
set -eu
cd "$(dirname "$0")/.."
image=nginx:1.30.9-alpine
docker run --rm --network none --user 101:101 --read-only --cap-drop ALL \
  --security-opt no-new-privileges --sysctl net.ipv4.ip_unprivileged_port_start=0 \
  --tmpfs /tmp:uid=101,gid=101,mode=0700 \
  --tmpfs /var/cache/nginx/acme:uid=101,gid=101,mode=0700 \
  --mount "type=bind,src=$(pwd)/infrastructure/nginx,dst=/etc/nginx/notes,readonly" \
  -e NOTES_API_HOST=api.staging-demo.net -e NOTES_IDENTITY_HOST=id.staging-demo.net \
  --entrypoint /bin/sh "$image" -ec '
    nginx -V 2>&1 | grep -- --with-http_v3_module
    envsubst '\''${NOTES_API_HOST} ${NOTES_IDENTITY_HOST}'\'' < /etc/nginx/notes/nginx.conf.template > /tmp/notes-nginx.conf
    nginx -t -c /tmp/notes-nginx.conf
  '
