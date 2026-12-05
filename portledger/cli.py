"""Command-line interface for PortLedger."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from portledger import __version__
from portledger.html_report import render_html_report
from portledger.ledger import LedgerReport, PortLedgerManager
from portledger.scanner import PortScanner

CYAN = "\033[96m"
YELLOW = "\033[93m"
RED = "\033[91m"
GREEN = "\033[92m"
BOLD = "\033[1m"
RESET = "\033[0m"


def _print_report(report: LedgerReport) -> None:
    print(f"{BOLD}PortLedger v{__version__}{RESET} — {report.workspace}")
    print(
        f"Listening: {len(report.live_bindings)} | Declared: {len(report.declared_ports)} | "
        f"Conflicts: {(RED if report.conflicts else GREEN)}{BOLD}{len(report.conflicts)}{RESET}\n"
    )

    dev_rows = [b for b in report.live_bindings if b.is_dev_server]
    if dev_rows:
        print(f"{BOLD}Active Dev Listeners ({len(dev_rows)}):{RESET}")
        for b in dev_rows[:15]:
            repo_tag = f" repo={CYAN}{b.git_repo}{RESET}" if b.git_repo else ""
            print(f"  :{b.port:<5} {b.protocol:<3} PID {b.pid:<6} {b.process_name}{repo_tag}")
        print()

    if report.conflicts:
        print(f"{RED}{BOLD}Port Conflicts ({len(report.conflicts)}):{RESET}")
        for idx, c in enumerate(report.conflicts, start=1):
            col = RED if c.severity == "HIGH" else YELLOW
            print(f"{idx}. {col}[{c.severity}] {c.kind}{RESET} :{c.port} — {c.message}")
            print(f"   Fix: {c.recommendation}")
        print()
    else:
        print(f"{GREEN}No live or workspace port conflicts detected.{RESET}\n")

    if report.free_suggestions:
        print(f"{BOLD}Next free ports:{RESET} {', '.join(map(str, report.free_suggestions))}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="portledger",
        description="Cross-platform dev port, zombie server, and local workspace port conflict resolver",
    )
    parser.add_argument("-v", "--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command")

    p_scan = sub.add_parser("scan", help="Inspect listening ports and detect workspace conflicts")
    p_scan.add_argument("workspace", nargs="?", default=".", help="Workspace root to inspect for port declarations")
    p_scan.add_argument("--dev-only", action="store_true", help="Show only dev server bindings")
    p_scan.add_argument("--html", metavar="FILE", help="Write interactive HTML port map report")
    p_scan.add_argument("--export", metavar="FILE", help="Export .portledger.json snapshot")
    p_scan.add_argument("--json", action="store_true", help="Print machine-readable JSON")
    p_scan.add_argument("--fail-on-conflict", action="store_true", help="Exit 1 if conflicts exist")

    p_free = sub.add_parser("free", help="Safely inspect or stop a listening process owning a port")
    p_free.add_argument("port", type=int, help="Port number to inspect/free")
    p_free.add_argument("--confirm", action="store_true", help="Required flag to terminate the process")
    p_free.add_argument("--force-protected", action="store_true", help="Allow stopping protected OS processes")

    p_next = sub.add_parser("find-free", help="Suggest next N free local TCP ports")
    p_next.add_argument("--from", dest="start", type=int, default=8000, help="Starting port (default: 8000)")
    p_next.add_argument("--count", type=int, default=5, help="How many free ports to return")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        return 0

    scanner = PortScanner()

    if args.command == "find-free":
        ports = scanner.find_free_ports(start=args.start, count=args.count)
        print(" ".join(map(str, ports)))
        return 0

    if args.command == "free":
        ok, msg = scanner.terminate_port(args.port, confirm=args.confirm, force_protected=args.force_protected)
        print(msg)
        return 0 if ok else 1

    bindings = scanner.scan_ports(dev_only=args.dev_only)
    free_ports = scanner.find_free_ports(start=8000, count=4)
    mgr = PortLedgerManager(Path(args.workspace))
    report = mgr.analyze(bindings, free_suggestions=free_ports)

    if args.html:
        Path(args.html).write_text(render_html_report(report), encoding="utf-8")
    if args.export:
        Path(args.export).write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")

    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        _print_report(report)

    if args.fail_on_conflict and report.conflicts:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
