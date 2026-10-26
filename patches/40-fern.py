#!/usr/bin/env python3
"""fern-wifi-cracker: two fixes.

1. `killConflictProcesses()` kills every PID printed by `airmon-ng check`.
   That is wpa_supplicant and NetworkManager - the phone's own Wi-Fi stack in
   this shared PID namespace.

2. `set_monitor_thread()` insists on finding a `monN` / `wlanNmon` VIF after
   `airmon-ng start`, and aborts with "Monitor Mode not enabled" when it does
   not.  Our monitor mode is switched in place, so the card keeps its name.
   Fall back to the card name instead of failing.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import patchlib as P

TARGET = "/usr/share/fern-wifi-cracker/core/fern.py"


def run():
    results = []

    results.append(P.patch(
        TARGET,
        """    def killConflictProcesses(self):
        process = subprocess.getstatusoutput("airmon-ng check")""",
        """    def killConflictProcesses(self):
        # phone-patch: this chroot shares the PID namespace with Android, so
        # the PIDs from 'airmon-ng check' include the phone's own
        # wpa_supplicant and NetworkManager.  Never kill them.
        return

        process = subprocess.getstatusoutput("airmon-ng check")""",
    ))

    results.append(P.patch(
        TARGET,
        """            if len(interfaces) == 0:
            \tregex = re.compile("wlan\\dmon", re.IGNORECASE)
            \tinterfaces = regex.findall(monitor_interface_process)

            \tif len(interfaces) == 0:
            \t\tself.monitor_failed_signal.emit()
            \t\treturn""",
        """            if len(interfaces) == 0:
            \t# phone-patch: monitor mode is switched in place, the card keeps
            \t# its name (usbwlan0/usbwlan1) and no monN VIF is created.
            \tinterfaces = [monitor_card]""",
    ))

    return P.report("fern", results)


if __name__ == "__main__":
    sys.exit(run())
