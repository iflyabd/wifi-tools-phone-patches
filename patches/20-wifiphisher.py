#!/usr/bin/env python3
"""wifiphisher: make it usable on the phone with two USB radios.

1. `common/firewall.py` flushes both iptables tables on start and on exit and
   adds a filter-table FORWARD rule.  On Android that is destructive (the
   ruleset has xt_quota2 matches with no userspace library, so `iptables -F`
   aborts half-way) and the FORWARD chain does not exist at all.  Rewritten to
   use two private nat chains and nothing else.

2. `kill_interfering_procs()` stops NetworkManager/avahi and SIGKILLs every
   wpa_supplicant it can see.  This chroot shares the PID namespace with
   Android, so that kills the phone's Wi-Fi.  It becomes a no-op.

3. Interface roles are picked by driver: AP on the DWA-185 (2.4 + 5 GHz),
   deauth/monitor on the MT7601U.  No monitor VIF is created on the AP phy
   (a VIF there kills rtl88x2bu injection).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import patchlib as P

ROOT = "/opt/wifi-pentest/wifiphisher"
FIREWALL = os.path.join(ROOT, "wifiphisher/common/firewall.py")
MAIN = os.path.join(ROOT, "wifiphisher/pywifiphisher.py")

FIREWALL_SRC = '''"""Serves as an abstraction layer in front of iptables.

phone-patch for the OnePlus 11R chroot
--------------------------------------
The Android filter table must not be touched here:

* the ruleset contains xt_quota2 matches whose userspace library is missing,
  so ``iptables -F`` aborts half-way and takes netd's firewall rules with it;
* ``iptables -X`` would delete netd's own chains;
* the FORWARD chain does not exist, and its default policy is ACCEPT, which is
  all that internet sharing needs.

This build only touches the nat table, and only through two private chains
(WIFIPHISHER_PRE / WIFIPHISHER_POST).  Creating and removing them is idempotent
and cannot disturb Android's own nat rules.
"""

from __future__ import (absolute_import, division, print_function,
                        unicode_literals)

import subprocess

from wifiphisher.common.constants import NETWORK_GW_IP, PORT, SSL_PORT

PRE_CHAIN = "WIFIPHISHER_PRE"
POST_CHAIN = "WIFIPHISHER_POST"


def _ipt(*args):
    """Run iptables and return its exit status; never raise."""
    try:
        return subprocess.call(
            ["iptables"] + [str(arg) for arg in args],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return 1


def _ensure_chain(chain):
    if _ipt("-t", "nat", "-n", "-L", chain) != 0:
        _ipt("-t", "nat", "-N", chain)


def _ensure_jump(builtin, chain):
    if _ipt("-t", "nat", "-C", builtin, "-j", chain) != 0:
        _ipt("-t", "nat", "-A", builtin, "-j", chain)


def _drop_chain(builtin, chain):
    while _ipt("-t", "nat", "-C", builtin, "-j", chain) == 0:
        _ipt("-t", "nat", "-D", builtin, "-j", chain)
    _ipt("-t", "nat", "-F", chain)
    _ipt("-t", "nat", "-X", chain)


class Fw():
    """Handles all iptables operations (nat table only)."""

    @staticmethod
    def nat(internal_interface, external_interface):
        # type: (str, str) -> None
        """Masquerade the rogue AP subnet behind the internet interface."""
        _ensure_chain(POST_CHAIN)
        _ipt("-t", "nat", "-F", POST_CHAIN)
        _ipt("-t", "nat", "-A", POST_CHAIN,
             "-o", external_interface, "-j", "MASQUERADE")
        _ensure_jump("POSTROUTING", POST_CHAIN)

    @staticmethod
    def clear_rules():
        # type: () -> None
        """Remove only the rules this tool created."""
        _drop_chain("PREROUTING", PRE_CHAIN)
        _drop_chain("POSTROUTING", POST_CHAIN)

    @staticmethod
    def redirect_requests_localhost():
        # type: () -> None
        """Redirect HTTP, HTTPS and DNS to the rogue AP gateway."""
        _ensure_chain(PRE_CHAIN)
        _ipt("-t", "nat", "-F", PRE_CHAIN)
        for proto, dport, dest_port in (("tcp", 80, PORT),
                                        ("udp", 53, 53),
                                        ("tcp", 53, 53),
                                        ("tcp", 443, SSL_PORT)):
            _ipt("-t", "nat", "-A", PRE_CHAIN, "-p", proto,
                 "--dport", dport, "-j", "DNAT",
                 "--to-destination", "{}:{}".format(NETWORK_GW_IP, dest_port))
        _ensure_jump("PREROUTING", PRE_CHAIN)

    def on_exit(self):
        # type: () -> None
        """Start the clean up."""
        self.clear_rules()
'''

RADIO_HELPERS = '''
# ---------------------------------------------------------------------------
# phone-patch: driver-based radio roles
# ---------------------------------------------------------------------------
_PHONE_DWA_DRIVERS = ("88x2bu", "rtl88x2bu", "rtl8812bu")
_PHONE_MT_DRIVERS = ("mt7601u",)


def _phone_driver(iface):
    """Return the kernel driver bound to an interface, or ''."""
    path = "/sys/class/net/{}/device/driver".format(iface)
    if not os.path.exists(path):
        return ""
    return os.path.basename(os.path.realpath(path))


def _phone_find(drivers):
    """Return the first interface bound to one of `drivers`, or None."""
    try:
        names = sorted(os.listdir("/sys/class/net"))
    except OSError:
        return None
    for name in names:
        if _phone_driver(name) in drivers:
            return name
    return None


def _phone_pick_radios(args):
    """Assign AP and extensions interfaces by driver, not by user guess.

    DWA-185 (rtl88x2bu): AP, 2.4 + 5 GHz.
    MT7601U (mt7601u)  : deauth / capture, full unicast management TX.

    Two separate phys mean no AP+monitor VIF is needed, which is what keeps
    rtl88x2bu injection alive.
    """
    dwa = _phone_find(_PHONE_DWA_DRIVERS)
    mt = _phone_find(_PHONE_MT_DRIVERS)
    if not dwa and not mt:
        return args

    if getattr(args, "noextensions", False):
        if not args.apinterface:
            args.apinterface = dwa or mt
            print("[phone-patch] AP interface: {} ({})".format(
                args.apinterface, _phone_driver(args.apinterface)))
        return args

    # Honour an explicit pair, otherwise build one.
    if args.apinterface and args.extensionsinterface:
        if args.apinterface == args.extensionsinterface:
            other = mt if args.apinterface == dwa else dwa
            if other:
                args.extensionsinterface = other
        return args

    ap = args.apinterface or dwa or mt
    if args.extensionsinterface:
        mon = args.extensionsinterface
    elif ap == dwa and mt:
        mon = mt
    elif ap == mt and dwa:
        mon = dwa
    else:
        mon = ap

    if args.interface:
        print("[phone-patch] two radios found: ignoring -i {} and using "
              "{} for the AP, {} for deauth/capture".format(
                  args.interface, ap, mon))
        args.interface = None

    if ap == mon:
        print("[phone-patch] only one radio: {} must run AP and monitor at "
              "the same time.  Neither USB driver advertises interface\n"
              "              combinations, so this may fail.  Plug the second "
              "radio, or use -nE for an AP-only\n"
              "              portal without deauth.".format(ap))

    args.apinterface = ap
    args.extensionsinterface = mon
    print("[phone-patch] AP interface: {} ({})".format(ap, _phone_driver(ap)))
    print("[phone-patch] deauth/capture interface: {} ({})".format(
        mon, _phone_driver(mon)))
    return args


'''


def run():
    results = []

    results.append(P.write_file(FIREWALL, FIREWALL_SRC))

    results.append(P.patch(
        MAIN,
        """    ..note: The interfering processes are referenced by airmon-zc.
    \"\"\"

    # stop the NetworkManager related services""",
        """    ..note: The interfering processes are referenced by airmon-zc.
    \"\"\"

    # phone-patch: this chroot shares the PID namespace with Android, so the
    # processes listed by 'airmon-ng check' (wpa_supplicant, NetworkManager)
    # are the phone's own Wi-Fi stack.  Killing them takes both radios down.
    return

    # stop the NetworkManager related services""",
    ))

    results.append(P.patch(
        MAIN,
        """class WifiphisherEngine:""",
        RADIO_HELPERS + """class WifiphisherEngine:""",
        skip_if="_phone_pick_radios",
    ))

    results.append(P.patch(
        MAIN,
        """        # Initialize the operation mode manager
        self.opmode.initialize(args)""",
        """        # phone-patch: choose the two USB radios by driver.
        args = _phone_pick_radios(args)

        # Initialize the operation mode manager
        self.opmode.initialize(args)""",
        skip_if="args = _phone_pick_radios(args)",
    ))

    return P.report("wifiphisher", results)


if __name__ == "__main__":
    sys.exit(run())
