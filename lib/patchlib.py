#!/usr/bin/env python3
"""Small, idempotent patch helper shared by every patcher in this repo.

Every patch is applied as an exact string replacement, guarded by a marker
comment so re-running is a no-op.  Before the first change to a file the
original is copied to <file>.phone-orig (once).
"""

import os
import shutil
import sys

MARK = "phone-patch"


def _backup(path):
    bak = path + ".phone-orig"
    if not os.path.exists(bak):
        shutil.copy2(path, bak)
        return bak
    return None


def patch(path, old, new, marker=None, required=True, skip_if=None):
    """Replace `old` with `new` once.

    `skip_if` is an extra idempotency guard: when that string is already in
    the file the hunk is considered applied, even if `new` changed since the
    first run.

    Returns "patched", "already" or "missing".
    """
    marker = marker or MARK
    if not os.path.exists(path):
        if required:
            print("  !! missing file: %s" % path)
            return "missing"
        return "skipped"

    src = open(path, encoding="utf-8", errors="surrogateescape").read()

    if skip_if and skip_if in src:
        return "already"
    if marker in new and marker in src and new in src:
        return "already"
    if old not in src:
        if new in src:
            return "already"
        if required:
            print("  !! pattern not found in %s" % path)
            return "missing"
        return "skipped"

    _backup(path)
    src = src.replace(old, new, 1)
    tmp = path + ".tmp-phone"
    with open(tmp, "w", encoding="utf-8", errors="surrogateescape") as fh:
        fh.write(src)
    shutil.copymode(path, tmp)
    os.replace(tmp, path)
    return "patched"


def write_file(path, content, mode=0o755):
    """Install a file, backing up whatever was there before."""
    if os.path.exists(path):
        cur = open(path, encoding="utf-8", errors="surrogateescape").read()
        if cur == content:
            return "already"
        _backup(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", errors="surrogateescape") as fh:
        fh.write(content)
    os.chmod(path, mode)
    return "patched"


def report(name, results):
    bad = [r for r in results if r in ("missing", "skipped")]
    state = "FAIL" if bad else "ok"
    print("[%s] %-22s %s" % (state, name, ", ".join(results) or "nothing to do"))
    return 0 if not bad else 1


def main_wrapper(fn):
    sys.exit(fn())
