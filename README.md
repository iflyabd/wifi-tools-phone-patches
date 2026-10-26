# wifi-tools-phone-patches

Make every installed Wi-Fi pentest tool work with the **two USB radios** of a
OnePlus 11R running Parrot in a chroot — the same way
[airgeddon-phone](https://github.com/iflyabd/airgeddon-phone) was patched.

```
usbwlan0  rtl88x2bu   DWA-185    2.4 + 5 GHz   AP, monitor, broadcast TX
usbwlan1  mt7601u     MT7601U    2.4 GHz       client, AP, monitor, full unicast TX
```

Tools covered: **wifite, wifiphisher, fluxion, fern-wifi-cracker, kismet,
wash, reaver, bully, besside-ng, hcxdumptool, bettercap, airodump-ng,
aireplay-ng, airbase-ng, airtun-ng, airventriloquist-ng, airserv-ng, mdk4,
mdk3** — plus the shared `airmon-ng` shim that airgeddon, wifite, fern and
fluxion all parse.

> Authorized testing only. Everything here was validated on our own hardware.

## Why patches are needed at all

Three hardware facts break stock tools on this phone:

1. **Monitor mode must be switched in place.** A `*mon` VIF on the rtl88x2bu
   phy kills injection, and the MT7601U does not need one. Stock `airmon-ng`
   creates VIFs and prints `(monitor mode enabled)` for drivers without
   interface combinations — airgeddon then thinks the interface is called
   `enabled`, wifite falls back to a different code path, fern gives up
   looking for `mon0`.

2. **This chroot shares the PID namespace with Android.** `airmon-ng check
   kill`, `wifite --kill`, `fluxion --killer`, wifiphisher's
   `kill_interfering_procs()` and fern's `killConflictProcesses()` all kill
   `wpa_supplicant` and `NetworkManager` — which is the phone's own Wi-Fi
   stack. Both radios go `unavailable` and stay that way.

3. **The Android filter table is unusable.** The ruleset contains `xt_quota2`
   matches whose userspace library is missing, so `iptables -F` aborts
   half-way and deletes netd's firewall rules; `iptables -X` deletes netd's
   chains; the `FORWARD` chain does not exist at all. Only the **nat** table
   is safe.

## What each patch changes

| Tool | File | Change |
|---|---|---|
| airmon-ng | `/usr/local/bin/airmon-ng` | shim v4: blocks `check kill`, switches monitor **in place**, emits both the mac80211 and the plain output formats, sets a channel |
| wifite | `wifite/tools/airmon.py` | understands `monitor mode enabled on usbwlan0`; never kills conflicting processes |
| wifiphisher | `common/firewall.py` | rewritten: nat-only, two private chains (`WIFIPHISHER_PRE/POST`), no `-F`, no `-X`, no filter table |
| wifiphisher | `pywifiphisher.py` | `kill_interfering_procs()` is a no-op; AP/deauth interfaces chosen **by driver** (AP=DWA, deauth=MT), no AP+monitor VIF |
| fluxion | `fluxion.sh` | no `killall` of host daemons, no `modprobe` (drivers live in `/root/wlan/kosN`) |
| fern | `core/fern.py` | `killConflictProcesses()` is a no-op; accepts an in-place monitor interface instead of `monN` |
| everything else | wrapper | `*-phone` picks the right radio by driver, sets monitor/channel, restores managed mode on exit |

No patch is needed for wash/reaver/bully/besside-ng/hcxdumptool/bettercap/
airodump/aireplay/airbase/airtun/airventriloquist/airserv/mdk3/mdk4
themselves: they take a monitor interface and work once they are handed the
right one. That is what the wrappers do.

## Install

```sh
git clone https://github.com/iflyabd/wifi-tools-phone-patches.git
cd wifi-tools-phone-patches
sudo ./apply.sh
sudo ./verify.sh
```

`apply.sh` is idempotent. The first time it touches a file it saves the
original next to it as `<file>.phone-orig`.

Rollback:

```sh
sudo ./uninstall.sh          # restores .phone-orig backups, removes wrappers
```

## Use

```sh
wifi-tool status             # which radio is which, and what it is good for
wifite-phone                 # scan + attack, monitor radio chosen for you
wifiphisher-phone -p firmware-upgrade
fluxion-phone
kismet-phone
wash-phone -c 6
reaver-phone -b AA:BB:CC:DD:EE:FF -c 6 -vv
hcxdumptool-phone -o /root/pmkid.pcapng --enable_status=1
bettercap-phone -eval "net.probe on"
mdk4-phone d -c 6
```

Every wrapper accepts `--wifi-channel N` and honours `WIFI_CHANNEL`,
`WIFI_IFACE` and `WIFI_NO_RESTORE=1`.  `WIFI_DRY_RUN=1` prints the exact
command instead of running it, so you can check the role assignment with no
hardware attached.

Full per-tool walkthroughs: **[USAGE.md](USAGE.md)**.
Patch-by-patch rationale and the hardware rules: **[docs/TOOLS.md](docs/TOOLS.md)**.

## Repo layout

```
apply.sh              install wrappers + shim, run every patcher
verify.sh             read-only check (no hardware needed)
uninstall.sh          restore backups
lib/wifi-radio        driver-based radio helpers (sourced by wifi-tool)
lib/patchlib.py       idempotent string patcher
lib/airmon-ng         shim v4
bin/wifi-tool         one dispatcher; *-phone are symlinks to it
patches/10-wifite.py
patches/20-wifiphisher.py
patches/30-fluxion.py
patches/40-fern.py
docs/TOOLS.md
```

## Related

* [airgeddon-phone](https://github.com/iflyabd/airgeddon-phone) — patched
  airgeddon with the same radio rules.
* [android-usb-radio-toolkit](https://github.com/iflyabd/android-usb-radio-toolkit)
  — drivers, firmware, `usbwlan`, tray icons, boot layer.
