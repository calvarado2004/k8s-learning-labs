#!/usr/bin/env python3
"""Golden-image helper for the three K8s Learning Labs platforms.

A golden image is a snapshot of a fully provisioned lab VM (Kubernetes,
worker images, course assets, XFCE) kept so that a later rebuild can boot the
already-provisioned VM in seconds instead of repeating the 15-25 minute
first-boot provisioning.

    ./tools/lab_image.py status      show whether a golden image exists
    ./tools/lab_image.py save        snapshot the current provisioned VM
    ./tools/lab_image.py delete      drop the golden image
    ./tools/lab_image.py autosave    save only if no golden image exists yet

Backed by the same platform dispatch as the web UI: lima (macOS disk copy),
kvm (libvirt qcow2 volume), openshift (CDI DataVolume clone).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.backends import BackendError, make_backend  # noqa: E402


def _print_status(info: dict) -> None:
    if not info.get("available"):
        print("Golden image: not saved")
        return
    print("Golden image: available")
    for key in ("platform", "k8sVersion", "commit", "createdAt", "namespace",
                "volume", "ip", "mac", "name"):
        value = info.get(key)
        if value not in (None, ""):
            print(f"{key}: {value}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lab_image.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["status", "save", "delete", "autosave"])
    args = parser.parse_args(argv)
    try:
        backend = make_backend()
        if args.action == "status":
            _print_status(backend.golden_info())
        elif args.action == "delete":
            backend.delete_golden()
            print("Golden image deleted")
        elif args.action == "save":
            print("Saving golden image (the VM is briefly stopped) ...", flush=True)
            backend.save_golden()
            print("Golden image saved")
            _print_status(backend.golden_info())
        elif args.action == "autosave":
            import os
            if os.environ.get("K8S_LAB_AUTOSAVE", "1") == "0":
                return 0
            if backend.has_golden():
                return 0
            print("Saving golden image (one-time; future rebuilds will be fast) ...", flush=True)
            backend.save_golden()
            print("Golden image saved")
        return 0
    except BackendError as exc:
        print(f"lab_image.py: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
