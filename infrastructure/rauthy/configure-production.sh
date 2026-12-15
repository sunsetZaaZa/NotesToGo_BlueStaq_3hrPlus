#!/usr/bin/env bash
set -euo pipefail
umask 077
read_hex() {
  local value
  value=$(cat "/run/secrets/$1")
  [[ "$value" =~ ^[0-9a-f]{64}$ ]] || { echo 'Invalid Rauthy secret' >&2; exit 1; }
  printf '%s' "$value"
}
pg=$(read_hex rauthy_db_password)
raft=$(read_hex rauthy_raft_secret)
api=$(read_hex rauthy_api_secret)
enc=$(cat /run/secrets/rauthy_encryption_key)
[[ "$enc" =~ ^[A-Za-z0-9+/]{43}=$ ]] || { echo 'Invalid Rauthy encryption key' >&2; exit 1; }
# Production values are rendered only after strict validation. TOML literal strings
# must not contain apostrophes or control characters. Do not echo secrets.
export LC_ALL=C
host_re='^[a-z0-9]([a-z0-9.-]*[a-z0-9])?\.[a-z]{2,63}$'
email_re='^[A-Za-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,63}$'
[[ ${NOTES_IDENTITY_HOST:-} =~ $host_re ]] || { echo 'Invalid production hostname' >&2; exit 1; }
[[ ${NOTES_ADMIN_EMAIL:-} =~ $email_re ]] || { echo 'Invalid admin login identifier' >&2; exit 1; }
if [[ -f /config/config.toml ]] && ! grep -Fxq "pub_url = '$NOTES_IDENTITY_HOST'" /config/config.toml; then
  echo 'Identity hostname changed; existing issuer must not be changed in place.' >&2; exit 1
fi
# Persistent encryption key is supplied by the operator; do not regenerate on restart.
# Refuse to replace a different existing encryption key accidentally.
if [[ -f /config/config.toml ]] && ! grep -Fq "keys = ['notesdev/$enc']" /config/config.toml; then
  echo 'Rauthy encryption key changed; restore the original secret or perform documented rotation.' >&2
  exit 1
fi
file=$(mktemp /config/.config.XXXXXX)
trap 'rm -f "$file"' EXIT
cat > "$file" <<TOML
[cluster]
node_id = 1
nodes = ['1 localhost:8100 localhost:8200']
listen_addr_api = '127.0.0.1'
listen_addr_raft = '127.0.0.1'
data_dir = '/app/data'
secret_raft = '$raft'
secret_api = '$api'
[database]
hiqlite = false
pg_host = 'postgres'
pg_user = 'rauthy_service'
pg_password = '$pg'
pg_db_name = 'rauthy'
pg_tls = 'disable'
[server]
scheme = 'http'
port_http = 8080
pub_url = '$NOTES_IDENTITY_HOST'
proxy_mode = true
trusted_proxies = ['172.30.219.2/32']
http_workers = 2
[encryption]
keys = ['notesdev/$enc']
key_active = 'notesdev'
[webauthn]
rp_id = '$NOTES_IDENTITY_HOST'
rp_origin = 'https://$NOTES_IDENTITY_HOST'
rp_name = 'Notes Service'
[bootstrap]
bootstrap_dir = '/app/bootstrap'
admin_email = '$NOTES_ADMIN_EMAIL'
[user_registration]
enable = true
domain_restriction = ['notes.invalid']
danger_reg_acc_init_immediate = true
reject_plus_subaddressing = true
[user_values]
self_service_email_change_deny = true
[dynamic_clients]
enable = false
[ephemeral_clients]
enable = false
[email]
smtp_conn_mode = 'test'
TOML
chown 10001:10001 "$file" /data
chmod 0700 /data
chmod 0400 "$file"
mv -f "$file" /config/config.toml
# The read-only mounted config directory itself needs traversal by UID 10001.
chmod 0755 /config
printf 'Rauthy production configuration prepared.\n'
