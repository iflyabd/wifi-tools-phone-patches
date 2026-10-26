#!/usr/bin/env python3
"""fluxion: keep it from killing the phone's Wi-Fi stack and from trying to
modprobe a driver that is loaded from /root/wlan.

Fluxion itself is fine with our hardware: it renames the interface, switches
it to monitor in place (`iw dev X set type monitor`) and creates its own AP
VIF.  The two dangerous bits are:

* `-k/--killer` (implied by `--auto`) runs `airmon-ng check` and `killall`s
  every process it lists - wpa_supplicant and NetworkManager included.  In
  this chroot that is the phone's own Wi-Fi stack.
* `-r/--reloader` runs `modprobe <driver>`; 88x2bu is not in
  /lib/modules, it is insmod'ed from /root/wlan/kosN.

Roles: `fluxion-phone` passes `--ap-interface <DWA> --jammer-interface <MT>`
so the deauth frames leave the MT7601U and the AP VIF stays on the DWA.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import patchlib as P

TARGET = "/opt/wifi-pentest/fluxion/fluxion.sh"


def run():
    results = []

    results.append(P.patch(
        TARGET,
        """        killall "$program" &>> $FLUXIONOutputDevice""",
        """        # phone-patch: shared PID namespace - killing wpa_supplicant or
        # NetworkManager here takes the phone's own Wi-Fi down.
        echo "phone-patch: not killing $program" &>> $FLUXIONOutputDevice""",
    ))

    results.append(P.patch(
        TARGET,
        """      modprobe "$driver" &>> $FLUXIONOutputDevice""",
        """      # phone-patch: the USB drivers are insmod'ed from /root/wlan/kosN,
      # not installed in /lib/modules, so modprobe cannot work here.
      echo "phone-patch: skipping modprobe $driver (use usbwlan reload-wifi2)" \\
        &>> $FLUXIONOutputDevice""",
    ))

    return P.report("fluxion", results)


if __name__ == "__main__":
    sys.exit(run())
