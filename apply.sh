#!/bin/bash
# apply.sh — patch every installed Wi-Fi pentest tool for the two USB radios.
#
#   sudo ./apply.sh              apply everything
#
# Idempotent: re-running is a no-op.  Originals are saved as <file>.phone-orig
# the first time a file is touched.

set -uo pipefail
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
fail=0
say() { printf '%s\n' "$*"; }

[ "$(id -u)" -eq 0 ] || { say "run as root"; exit 1; }

# ---------------------------------------------------------------- libraries
say ""
say "== libraries and wrappers =="
install -d -m 755 /usr/local/lib/wifi-radio
install -m 755 "$HERE/lib/wifi-radio" /usr/local/lib/wifi-radio/wifi-radio \
  && say "[ok] /usr/local/lib/wifi-radio/wifi-radio" || fail=1
install -m 755 "$HERE/lib/patchlib.py" /usr/local/lib/wifi-radio/patchlib.py \
  && say "[ok] /usr/local/lib/wifi-radio/patchlib.py" || fail=1

install -m 755 "$HERE/bin/wifi-tool" /usr/local/bin/wifi-tool \
  && say "[ok] /usr/local/bin/wifi-tool" || fail=1

for name in wifite wifiphisher fluxion kismet wash reaver bully besside \
            hcxdumptool bettercap airodump aireplay airbase mdk4 mdk3 \
            airventriloquist airtun airserv; do
  ln -sf /usr/local/bin/wifi-tool "/usr/local/bin/${name}-phone"
done
say "[ok] 18 *-phone wrappers -> wifi-tool"

# airmon-ng shim: every tool that shells out to airmon-ng goes through it.
if [ -x /usr/local/bin/airmon-ng ] && grep -q "airmon-ng-shim-v4" /usr/local/bin/airmon-ng; then
  say "[ok] airmon-ng shim v4 already installed"
else
  [ -e /usr/local/bin/airmon-ng ] && cp -a /usr/local/bin/airmon-ng /usr/local/bin/airmon-ng.phone-orig
  install -m 755 "$HERE/lib/airmon-ng" /usr/local/bin/airmon-ng \
    && say "[ok] airmon-ng shim v4 installed" || fail=1
fi

# ------------------------------------------------------------------ patches
say ""
say "== tool patches =="
for patcher in "$HERE"/patches/*.py; do
  [ -e "$patcher" ] || continue
  python3 "$patcher" || fail=1
done

# --------------------------------------------------------------- sanity
say ""
say "== syntax checks =="
python3 -m py_compile \
  /usr/lib/python3/dist-packages/wifite/tools/airmon.py \
  /opt/wifi-pentest/wifiphisher/wifiphisher/common/firewall.py \
  /opt/wifi-pentest/wifiphisher/wifiphisher/pywifiphisher.py \
  /usr/share/fern-wifi-cracker/core/fern.py \
  && say "[ok] patched python files compile" || fail=1
bash -n /opt/wifi-pentest/fluxion/fluxion.sh \
  && say "[ok] fluxion.sh parses" || fail=1

say ""
if [ "$fail" = "0" ]; then
  say "All patches applied. Verify with: ./verify.sh"
else
  say "Some steps failed - see above."
fi
exit $fail
