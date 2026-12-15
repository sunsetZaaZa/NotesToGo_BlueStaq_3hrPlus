#!/usr/bin/env bash
# Use only on a disposable Compose installation. Scan exact installed image IDs.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
if [[ $# != 2 || ! $1 =~ ^[a-z0-9][a-z0-9_-]{0,62}$ ]]; then
  echo 'Usage: bash scripts/qualify-security.sh COMPOSE_PROJECT NEW_EVIDENCE_DIR' >&2; exit 2
fi
project=$1
out=$2
compose=(docker compose -p "$project")
services=(api postgres rauthy)
if [[ $project == notes-prod-* ]]; then
  python3 scripts/production-preflight.py --project "$project"
  compose=(docker compose --env-file .env.production -f compose.production.yaml -p "$project")
  services=(api postgres rauthy nginx)
fi
[[ ! -e "$out" && ! -L "$out" ]] || { echo 'Evidence directory must be new' >&2; exit 1; }
mkdir -m 700 -- "$out"
# No scans with incomplete dependency resolution; no release gate bypass.
test -f Cargo.lock && git ls-files --error-unmatch Cargo.lock >/dev/null || { echo 'Blocked: generate, review and commit Cargo.lock' >&2; exit 1; }
{
  date -u +%FT%TZ
  git rev-parse HEAD
  rustc --version
  cargo --version
  cargo audit --version
  trivy --version
  docker version --format '{{.Server.Version}}'
  docker compose version
  uname -sm
} >"$out/tool-versions.txt"
# Raw evidence stays private. Failed commands are not counted as passed.
cargo metadata --locked --format-version 1 >"$out/cargo-metadata.json"
# License expressions and repository coordinates need manual review; no project license selected.
python3 - "$out" <<'PY'
import json,sys,pathlib
p=pathlib.Path(sys.argv[1]); meta=json.loads((p/'cargo-metadata.json').read_text()); rows=[{k:x.get(k) for k in ('name','version','license','license_file','source','repository')} for x in meta['packages']];(p/'dependency-licenses.json').write_text(json.dumps(rows,indent=2)+'\n')
PY
# Run all scans, retaining failures. A scan error also fails the gate.
failed=0
if ! cargo audit --json >"$out/cargo-audit.json" 2>"$out/cargo-audit.stderr"; then failed=1; fi
for service in "${services[@]}"; do
  container=$("${compose[@]}" ps -a -q "$service")
  [[ -n "$container" && "$container" != *$'\n'* ]] || { echo "Missing unique $service container" >&2; exit 1; }
  image=$(docker inspect --format '{{.Image}}' "$container")
  printf '%s\n' "$image" >"$out/$service-image.txt"
  if ! trivy image --scanners vuln --severity HIGH,CRITICAL --exit-code 1 --format json --output "$out/$service-trivy.json" "$image" >"$out/$service-trivy.stdout" 2>"$out/$service-trivy.stderr"; then failed=1; fi
  if ! trivy image --format cyclonedx --output "$out/$service-sbom.json" "$image" >"$out/$service-sbom.stdout" 2>"$out/$service-sbom.stderr"; then failed=1; fi
done
if (( failed )); then echo 'FAIL or blocked: dependency/image scan; inspect private evidence'; exit 1; fi
echo 'Scan commands succeeded; manual advisory, license, SBOM and deployment review still required.'
