#!/bin/bash
# uninstall.sh — restore the original tool files and remove the wrappers.
#
#   sudo ./uninstall.sh
#
# Restores <file>.phone-orig backups made by apply.sh.  If you upgraded a
# package after apply.sh ran, that package's own file is newer than the
# backup; reinstall the package instead of running this script.

set -uo pipefail
PATCHED=(
  /usr/lib/python3/dist-packages/wifite/tools/airmon.py
  /opt/wifi-pentest/wifiphisher/wifiphisher/common/firewall.py
  /opt/wifi-pentest/wifiphisher/wifiphisher/pywifiphisher.py
  /opt/wifi-pentest/fluxion/fluxion.sh
  /usr/share/fern-wifi-cracker/core/fern.py
)
WRAPPERS=(wifite wifiphisher fluxion kismet wash reaver bully besside
          hcxdumptool bettercap airodump aireplay airbase mdk4)

[ "$(id -u)" -eq 0 ] || { echo "run as root"; exit 1; }

for f in "${PATCHED[@]}"; do
  if [ -e "$f.phone-orig" ]; then
    cp -a "$f.phone-orig" "$f" && echo "[ok] restored $f"
  else
    echo "[--] no backup for $f"
  fi
done

if [ -e /usr/local/bin/airmon-ng.phone-orig ]; then
  cp -a /usr/local/bin/airmon-ng.phone-orig /usr/local/bin/airmon-ng \
    && echo "[ok] restored /usr/local/bin/airmon-ng"
fi

for name in "${WRAPPERS[@]}"; do
  rm -f "/usr/local/bin/${name}-phone"
done
rm -f /usr/local/bin/wifi-tool
rm -rf /usr/local/lib/wifi-radio
echo "[ok] wrappers removed"
