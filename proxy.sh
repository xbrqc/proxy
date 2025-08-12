
#!/usr/bin/env bash
set -euo pipefail

# Usage examples:
#   curl -fsSL https://raw.githubusercontent.com/xbrqc/proxy/master/proxy.sh | bash
#   curl -fsSL https://raw.githubusercontent.com/xbrqc/proxy/master/proxy.sh | bash -s -- -n 200 -o proxies.txt -u -c ru,us

COUNT=100
OUTFILE="proxies.txt"
UNKNOWN=false
COUNTRIES="ru,by,ua,us"
RAW_BASE="https://raw.githubusercontent.com/xbrqc/proxy/master"

usage() {
  cat <<USAGE
Usage: $0 [-n COUNT] [-o FILE] [-u] [-c LIST]
  -n, --num COUNT       Number of proxies to output (default: 100)
  -o, --out FILE        Output file path (default: proxies.txt; use '-' for stdout)
  -u, --unknown         Include unknown country list sources
  -c, --countries LIST  Comma-separated countries (default: ru,by,ua,us)
  -h, --help            Show this help
USAGE
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -n|--num) COUNT="$2"; shift 2;;
    -o|--out) OUTFILE="$2"; shift 2;;
    -u|--unknown) UNKNOWN=true; shift;;
    -c|--countries) COUNTRIES="$2"; shift 2;;
    -h|--help) usage; exit 0;;
    *) echo "Unknown arg: $1" >&2; usage; exit 1;;
  esac
done

# Pick python
if command -v python3 >/dev/null 2>&1; then PY=python3; elif command -v python >/dev/null 2>&1; then PY=python; else echo "python not found" >&2; exit 1; fi

ORIG_DIR="$(pwd)"
TMP_DIR="$(mktemp -d)"
cleanup() { rm -rf "$TMP_DIR" || true; }
trap cleanup EXIT
cd "$TMP_DIR"

# Download python source and user agents
curl -fsSL "$RAW_BASE/proxy.py" -o proxy.py
# Prefer remote UA gist; keep local fallback logic in proxy.py as well
curl -fsSL "https://gist.githubusercontent.com/xbrqc/794100872048496b09f0d5e0bf677d91/raw/59b388be672786f12dad734765e263fd3c105f95/uagents.txt" -o uagents.txt || true

# Minimal venv (best effort)
if "$PY" -m venv .venv >/dev/null 2>&1; then
  # shellcheck disable=SC1091
  source .venv/bin/activate || true
  PIP=pip
else
  PIP="$PY -m pip"
fi

$PIP -q install --upgrade pip >/dev/null 2>&1 || true
$PIP -q install requests beautifulsoup4 >/dev/null 2>&1

# Runner
RUN_OUT="$TMP_DIR/_out.txt"
"$PY" - "$COUNT" "$UNKNOWN" "$COUNTRIES" "$RUN_OUT" <<'PY'
import sys
from pathlib import Path
from proxy import Proxy

COUNT = int(sys.argv[1])
UNKNOWN = sys.argv[2].lower() == 'true'
COUNTRIES = [c.strip().lower() for c in sys.argv[3].split(',') if c.strip()]
OUT = Path(sys.argv[4])

p = Proxy(country=COUNTRIES, unknown=UNKNOWN, timeout=15)
p.fetch()
flat = p.get_flat()
lines = []
for item in flat:
    ip = item.get('ip'); port = item.get('port')
    if ip and port:
        lines.append(f"{ip}:{port}")

lines = list(dict.fromkeys(lines))  # dedup while preserving order
OUT.write_text("\n".join(lines[:COUNT]) + ("\n" if lines and COUNT else ""), encoding='utf-8')
PY

# Output
if [[ "$OUTFILE" = "-" ]]; then
  cat "$RUN_OUT"
else
  mkdir -p "$(dirname "$OUTFILE")" 2>/dev/null || true
  cp "$RUN_OUT" "$ORIG_DIR/$OUTFILE"
  echo "Saved $COUNT proxies to $OUTFILE"
fi

