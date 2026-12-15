#!/bin/sh
set -eu
# Hostnames are also validated by production-preflight.py. Defend direct Compose invocation.
valid_host() {
    [ "${#1}" -le 253 ] && [ "$(printf '%s' "$1" | tr -cd 'a-z0-9.-')" = "$1" ] && printf '%s\n' "$1" | grep -Eq '^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$' &&
    ! printf '%s\n' "$1" | grep -Eq '(^|\.)(example\.(com|net|org)|localhost|local|test|invalid|example|onion)$' &&
    ! printf '%s' "$1" | grep -q '[^a-z0-9.-]'
}
valid_host "$NOTES_API_HOST" && valid_host "$NOTES_IDENTITY_HOST" && [ "$NOTES_API_HOST" != "$NOTES_IDENTITY_HOST" ] || { echo 'Invalid production proxy hostnames' >&2; exit 1; }
# Only substitute the two intended environment variables; preserve all NGINX variables.
umask 077
envsubst '${NOTES_API_HOST} ${NOTES_IDENTITY_HOST}' < /etc/nginx/notes/nginx.conf.template > /tmp/notes-nginx.conf
nginx -t -c /tmp/notes-nginx.conf
exec nginx -c /tmp/notes-nginx.conf -g 'daemon off;'
