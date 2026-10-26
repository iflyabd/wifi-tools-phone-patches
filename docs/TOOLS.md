# Patch notes — what broke, what changed, how to test

Everything below was derived from live runs on the OnePlus 11R (Parrot 7.4
aarch64 chroot, kernel `5.10.236-android12-OP-WILD`) with a DWA-185
(`rtl88x2bu`) and an MT7601U (`mt7601u`).

## 1. Hardware rules that decide everything

| Task | DWA-185 | MT7601U |
|---|---|---|
| AP 2.4 GHz | yes | yes |
| AP 5 GHz | yes | no |
| Monitor / capture | yes | yes |
| Broadcast TX (beacons, broadcast deauth) | yes | yes |
| Unicast management TX (auth, assoc, directed deauth) | **no** | yes |
| Client (associate to an AP) | **no** | yes |
| AP + monitor VIF on the same phy | works, but **kills injection** | not needed |

Consequences:

* **Never create a monitor VIF on the phy that is injecting.** This is why
  every tool here runs two separate phys: AP on the DWA, deauth/capture on the
  MT.
* The DWA cannot be a client (`CTRL-EVENT-ASSOC-REJECT status_code=1`): the
  driver never transmits the unicast auth frame. The MT is the client radio.
* `aireplay-ng --test` only counts probe responses and `mdk4 d` sends nothing
  until it sees client traffic. The only real injection test is
  `usbwlan verify-tx wifi1|wifi2 <ch> <secs>`.

## 2. airmon-ng shim v4

Path: `/usr/local/bin/airmon-ng` (beats `/usr/sbin` in `PATH`).

Why it exists: four different parsers consume `airmon-ng` output.

| Parser | What it looks for |
|---|---|
| airgeddon | `airmon-ng start IF \| grep monitor`, keeps the **last word** |
| wifite | `\(mac80211 monitor mode (vif )?enabled (for X )?on \[phyN\](\w+)\)` |
| fern | substring `monitor mode enabled`, then `mon\d` / `wlan\dmon` |
| fluxion (`--airmon-ng` mode) | `grep -oP "wl[a-zA-Z0-9]+mon\|mon[0-9]+\|prism[0-9]+"` |

Stock airmon-ng prints `(monitor mode enabled)` for the DWA (no interface
combinations), which made airgeddon select an interface called `enabled`.
The shim therefore prints, on `start`:

```
		(mac80211 monitor mode vif enabled for [phy1]usbwlan0 on [phy1]usbwlan0)
monitor mode enabled on usbwlan0
```

and on `stop`:

```
		(mac80211 monitor mode vif disabled for [phy1]usbwlan0)
		(mac80211 station mode vif enabled on [phy1]usbwlan0)
station mode enabled on usbwlan0
```

`check kill` is blocked with a notice on stderr and exit 0, so tools that call
it unconditionally keep working without touching host daemons.

Note: fluxion's `--airmon-ng` mode still cannot work, because it insists on a
`*mon` name. Use fluxion in its default mode (it renames the interface itself
and switches mode with `iw`).

## 3. wifite 2.7.0

`/usr/lib/python3/dist-packages/wifite/tools/airmon.py`

* `_parse_airmon_start()`: added a branch for `monitor mode enabled on <if>`.
  Without it wifite falls through to `start_bad_driver()`; that path happens to
  work, but it loses the name and re-runs `iw` behind airmon-ng's back.
* `terminate_conflicting_processes()`: the `--kill` branch is neutralised.
  `airmon-ng check` lists `wpa_supplicant` and `NetworkManager`; killing them
  in this PID namespace takes the phone's Wi-Fi down.

Test: `wifite-phone -i usbwlan1` — the interface must stay named `usbwlan1`
after wifite enables monitor mode.

## 4. wifiphisher 1.4

`/opt/wifi-pentest/wifiphisher/`

### 4.1 `common/firewall.py` — rewritten

Stock behaviour:

```python
execute_commands(["iptables -F", "iptables -X", "iptables -t nat -F", "iptables -t nat -X"])
execute_commands(["iptables -A FORWARD -i ... -o ... -j ACCEPT"])
```

On this phone:

* `iptables -F` aborts on the first `xt_quota2` rule (`Can't find library for
  match 'quota2'`) after deleting part of netd's ruleset;
* `iptables -X` would delete netd's own chains;
* the `FORWARD` chain does not exist (`iptables: No chain/target/match by that
  name`), its policy is `ACCEPT`, which is all internet sharing needs.

The replacement only touches the nat table, through two private chains:

```
PREROUTING  -> WIFIPHISHER_PRE   (DNAT 80/443/53 -> 10.0.0.1)
POSTROUTING -> WIFIPHISHER_POST  (MASQUERADE -o <internet iface>)
```

`on_exit()` removes exactly those two jumps and chains. Adding twice is a
no-op, so a crashed run does not leave duplicates.

### 4.2 `pywifiphisher.py`

* `kill_interfering_procs()` returns immediately. Stock version runs
  `service network-manager stop` and SIGKILLs every PID matching
  `wpa_supplicant`, `NetworkManager`, `dhclient`, `avahi-daemon`, ...
* `_phone_pick_radios()` assigns the roles by driver before the operation
  mode is chosen:
  * both radios → `-aI <DWA> -eI <MT>`, and `-i` is dropped (two-card mode,
    no AP+monitor VIF);
  * only one radio → AP and extensions share it (2.4 GHz only);
  * `-nE` (AP only) → AP on the DWA, `-i` untouched.

Test:

```sh
wifiphisher-phone -p firmware-upgrade
# expect:
# [phone-patch] AP interface: usbwlan0 (rtl88x2bu)
# [phone-patch] deauth/capture interface: usbwlan1 (mt7601u)
```

### 4.3 Known limits

* Wifiphisher wants `-iI` (internet interface) for its "internet sharing"
  modes. Use `-iI rmnet_data1` or omit it; the captive portal itself does not
  need internet.
* `set_ip_fwd()` and `set_route_localnet()` use `sysctl -w`; both work in this
  chroot (`/proc/sys` is writable).

## 5. fluxion

`/opt/wifi-pentest/fluxion/fluxion.sh`

* `-k/--killer` (implied by `--auto`) ran `killall` on everything
  `airmon-ng check` listed → replaced with a log line.
* `-r/--reloader` ran `modprobe <driver>`; `88x2bu` is insmod'ed from
  `/root/wlan/kosN`, not installed under `/lib/modules` → replaced with a log
  line pointing at `usbwlan reload-wifi2`.

Fluxion's own interface handling is compatible: it detects wireless cards via
`DEVTYPE=wlan`, renames them to `fluxwlN`, switches mode with
`iw dev X set type monitor`, and creates the AP VIF itself.

Roles: `fluxion-phone` passes `--ap-interface <DWA> --jammer-interface <MT>`.

Fallback if the DWA's AP VIF misbehaves (the phy also carries a monitor VIF):
swap the roles.

```sh
fluxion-phone --ap-interface usbwlan1 --jammer-interface usbwlan0
```

Fluxion renames interfaces and renames them back on a clean exit. After a
crash:

```sh
usbwlan heal-wifi1
usbwlan heal-wifi2
```

## 6. fern-wifi-cracker

`/usr/share/fern-wifi-cracker/core/fern.py`

* `killConflictProcesses()` killed every PID from `airmon-ng check` → no-op.
* `set_monitor_thread()` required a `monN`/`wlanNmon` name and emitted
  `monitor_failed_signal` when it found none → now falls back to the card name,
  which is correct for in-place monitor mode.

Fern's GUI also runs `killall airmon-ng` and `killall airodump-ng` on refresh.
That only kills helper processes, never host daemons.

## 7. Tools that only needed a wrapper

| Tool | Interface argument | Notes |
|---|---|---|
| wash | `-i` | WPS scan; needs a monitor iface |
| reaver | `-i` | add `-c <ch>`; `-K 1` for pixie dust |
| bully | positional (last) | `bully <opts> <iface>` |
| besside-ng | positional (last) | WPA handshake hunter |
| hcxdumptool | `-i` | PMKID/handshake; `--enable_status=1` |
| bettercap | `-iface` | needs monitor; proxy/sslstrip modules |
| airodump-ng | positional (last) | `--band abg`, `-c <ch>` |
| aireplay-ng | positional (last) | deauth: `-0 0 -a <BSSID>` |
| airbase-ng | positional (last) | fake AP, broadcast TX only on DWA |
| mdk4 | **first** positional | `mdk4 <iface> d -c <ch>` |
| mdk3 | **first** positional | legacy mdk; same call shape as mdk4 |
| airventriloquist-ng | `-i` | WPA/TKIP injection toolkit |
| airtun-ng | positional (last) | WEP tunnel |
| airserv-ng | `-d` | exports the radio over TCP |

`wifi-tool` encodes exactly these argument positions.

## 8. Still to validate live

These need the hub plugged back in (bus 2 was gone during this work):

1. `wifite-phone -i usbwlan1` end-to-end scan on 2.4 GHz.
2. `wifiphisher-phone` AP + deauth with both radios.
3. `fluxion-phone` captive portal with the AP VIF on the DWA.
4. `fern-wifi-cracker` monitor mode from the GUI.
5. `kismet-phone` source lock on `usbwlan1`.
6. `wash-phone` / `reaver-phone` against a WPS AP.
7. `mdk4-phone d` packet counters (expect 0 without client traffic).

Everything else in `verify.sh` is hardware-independent.
