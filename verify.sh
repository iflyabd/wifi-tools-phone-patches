#!/bin/bash
# verify.sh — read-only check that every patch is in place.
#
#   sudo ./verify.sh
#
# Exit code 0 = everything patched.  Hardware is NOT required; a missing
# dongle is reported as a warning, not a failure.

set -uo pipefail
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
fail=0
warn=0

ok()   { printf '[ok]   %s\n' "$*"; }
bad()  { printf '[FAIL] %s\n' "$*"; fail=1; }
note() { printf '[warn] %s\n' "$*"; warn=1; }

say() { printf '\n%s\n' "$*"; }

say "== files =="
for f in /usr/local/lib/wifi-radio/wifi-radio \
         /usr/local/lib/wifi-radio/patchlib.py \
         /usr/local/bin/wifi-tool \
         /usr/local/bin/airmon-ng; do
  [ -x "$f" ] && ok "$f" || bad "missing or not executable: $f"
done
for name in wifite wifiphisher fluxion kismet wash reaver bully besside \
            hcxdumptool bettercap airodump aireplay airbase mdk4 mdk3 \
            airventriloquist airtun airserv; do
  [ -L "/usr/local/bin/${name}-phone" ] || [ -x "/usr/local/bin/${name}-phone" ] \
    && ok "/usr/local/bin/${name}-phone" || bad "missing wrapper: ${name}-phone"
done

say "== airmon-ng shim =="
if grep -q "airmon-ng-shim-v4" /usr/local/bin/airmon-ng 2>/dev/null; then
  ok "shim v4 installed"
  grep -q "monitor mode vif enabled for" /usr/local/bin/airmon-ng \
    && ok "emits wifite/fern format" || bad "missing mac80211 line"
  grep -q "monitor mode enabled on" /usr/local/bin/airmon-ng \
    && ok "emits airgeddon/plain format" || bad "missing plain line"
else
  bad "airmon-ng shim v4 not installed"
fi

say "== patch markers =="
check_marker() { grep -q "phone-patch" "$1" 2>/dev/null && ok "$1" || bad "not patched: $1"; }
check_marker /usr/lib/python3/dist-packages/wifite/tools/airmon.py
check_marker /opt/wifi-pentest/wifiphisher/wifiphisher/common/firewall.py
check_marker /opt/wifi-pentest/wifiphisher/wifiphisher/pywifiphisher.py
check_marker /opt/wifi-pentest/fluxion/fluxion.sh
check_marker /usr/share/fern-wifi-cracker/core/fern.py

say "== dangerous calls gone =="
grep -q "iptables -F\"" /opt/wifi-pentest/wifiphisher/wifiphisher/common/firewall.py \
  && bad "firewall.py still flushes iptables" || ok "firewall.py never flushes"
grep -q "WIFIPHISHER_PRE" /opt/wifi-pentest/wifiphisher/wifiphisher/common/firewall.py \
  && ok "firewall.py uses its own nat chains" || bad "private nat chains missing"
grep -q 'killall "$program"' /opt/wifi-pentest/fluxion/fluxion.sh \
  && bad "fluxion still killall's processes" || ok "fluxion never killall's"
grep -q "os.kill(pid, signal.SIGKILL)" /opt/wifi-pentest/wifiphisher/wifiphisher/pywifiphisher.py \
  && note "os.kill still present (dead code after the early return)" \
  || ok "wifiphisher cannot reach the SIGKILL loop"

say "== syntax =="
python3 -m py_compile \
  /usr/lib/python3/dist-packages/wifite/tools/airmon.py \
  /opt/wifi-pentest/wifiphisher/wifiphisher/common/firewall.py \
  /opt/wifi-pentest/wifiphisher/wifiphisher/pywifiphisher.py \
  /usr/share/fern-wifi-cracker/core/fern.py 2>/dev/null \
  && ok "python files compile" || bad "python syntax error"
bash -n /opt/wifi-pentest/fluxion/fluxion.sh && ok "fluxion.sh parses" || bad "fluxion.sh syntax"
bash -n /usr/local/bin/wifi-tool && ok "wifi-tool parses" || bad "wifi-tool syntax"

say "== hardware (optional) =="
if /usr/local/bin/wifi-tool status 2>/dev/null | grep -q usbwlan; then
  /usr/local/bin/wifi-tool status | sed 's/^/       /'
  ok "USB radios present"
else
  note "no USB radio on the bus (replug the hub to test live)"
fi

say ""
if [ "$fail" = "0" ]; then
  echo "PASS${warn:+ (with warnings)}"
else
  echo "FAIL"
fi
exit $fail
