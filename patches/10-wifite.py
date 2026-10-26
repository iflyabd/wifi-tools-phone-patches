#!/usr/bin/env python3
"""wifite: make it understand our in-place monitor mode and stop it from
killing host daemons.

1. `Airmon._parse_airmon_start` only understands the stock airmon-ng layouts.
   Our shim keeps the interface name (no *mon VIF) and prints
   "monitor mode enabled on usbwlan0"; without the extra branch wifite falls
   through to `start_bad_driver`, which works but loses the name.

2. `Airmon.terminate_conflicting_processes` kills whatever `airmon-ng check`
   lists - wpa_supplicant and NetworkManager on this phone.  In the chroot's
   shared PID namespace that takes both radios down, so it must only warn.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import patchlib as P

TARGETS = [
    "/usr/lib/python3/dist-packages/wifite/tools/airmon.py",
]


def run():
    results = []
    for path in TARGETS:
        results.append(P.patch(
            path,
            """        for index, line in enumerate(lines):
            if matches := enabled_re.match(line):
                return matches[1]
            if "monitor mode enabled" in line:
                return re.sub(r'\\s+', ' ', lines[index - 1]).split(' ')[1]
""",
            """        for index, line in enumerate(lines):
            if matches := enabled_re.match(line):
                return matches[1]
            # phone-patch: in-place monitor keeps the interface name, and the
            # shim prints "monitor mode enabled on usbwlan0" with no previous
            # line to steal a name from.
            if match := re.search(r'monitor mode enabled on (\\S+?)\\)?\\s*$', line):
                return match.group(1)
            if "monitor mode enabled" in line:
                return re.sub(r'\\s+', ' ', lines[index - 1]).split(' ')[1]
""",
        ))

        results.append(P.patch(
            path,
            """        if not Configuration.kill_conflicting_processes:
            # Don't kill processes, warn user""",
            """        if True:  # phone-patch: shared PID namespace - never kill host daemons
            # Don't kill processes, warn user""",
        ))
    return P.report("wifite", results)


if __name__ == "__main__":
    sys.exit(run())
