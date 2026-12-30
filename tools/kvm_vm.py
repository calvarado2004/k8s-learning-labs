#!/usr/bin/env python3
"""Small CLI front-end for the local Linux KVM backend.

``lab.sh`` (platform ``kvm``) uses this for VM lifecycle and guest command
execution; it is also useful on its own:

    ./tools/kvm_vm.py ensure              create/boot/provision the libvirt VM
    ./tools/kvm_vm.py state               running / stopped / absent
    ./tools/kvm_vm.py ssh -- kubectl get nodes
    ./tools/kvm_vm.py ssh                 interactive candidate shell

It only needs the Python standard library plus ``virsh``, ``qemu-img``,
``cloud-localds`` and a cloud image (the backend downloads that).
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.backends import BackendError, KvmBackend  # noqa: E402  (path setup above)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="kvm_vm.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    ensure = sub.add_parser("ensure", help="create/boot/provision the KVM VM")
    ensure.add_argument("--timeout", type=int, default=1800)

    start = sub.add_parser("start", help="start the VM and wait for SSH")
    start.add_argument("--timeout", type=int, default=600)

    stop = sub.add_parser("stop", help="gracefully stop the VM")
    delete = sub.add_parser("delete", help="undefine the VM and remove its disk")
    sub.add_parser("exists", help="exit 0 if the domain exists")
    sub.add_parser("state", help="print the VM state")
    sub.add_parser("ip", help="print the VM IPv4 address")
    sub.add_parser("sync", help="copy this checkout to /lab inside the VM")

    ssh = sub.add_parser("ssh", help="run a guest command, or open a login shell")
    ssh.add_argument("remote_command", nargs=argparse.REMAINDER)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    backend = KvmBackend()
    try:
        if args.command == "ensure":
            backend.ensure_vm(timeout=args.timeout)
        elif args.command == "start":
            backend.start(timeout=args.timeout)
        elif args.command == "stop":
            backend.stop()
        elif args.command == "delete":
            backend.delete()
        elif args.command == "exists":
            return 0 if backend.exists() else 1
        elif args.command == "state":
            print(backend.state())
        elif args.command == "ip":
            ip = backend.guest_ip(refresh=True)
            if not ip:
                print("no IP address (is the VM running?)", file=sys.stderr)
                return 1
            print(ip)
        elif args.command == "sync":
            backend.sync_repo()
        elif args.command == "ssh":
            command = list(args.remote_command)
            if command and command[0] == "--":
                command = command[1:]
            if command:
                proc = backend.run(command, timeout=3600)
                sys.stdout.write(proc.stdout or "")
                sys.stderr.write(proc.stderr or "")
                return proc.returncode
            terminal = backend.terminal_command()
            os.execvp(terminal[0], terminal)
        return 0
    except BackendError as exc:
        print(f"kvm_vm.py: {exc}", file=sys.stderr)
        return 1
    except subprocess.TimeoutExpired as exc:
        print(f"kvm_vm.py: timed out: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
