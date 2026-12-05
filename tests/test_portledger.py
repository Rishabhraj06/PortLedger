"""Real-socket and cross-platform tests for PortLedger."""

import json
import socket
from pathlib import Path

from portledger.cli import main as cli_main
from portledger.ledger import PortLedgerManager
from portledger.scanner import PortBinding, PortScanner, parse_netstat_output, parse_ss_output


def test_parse_windows_netstat_and_linux_ss():
    win_out = (
        "  Proto  Local Address          Foreign Address        State           PID\n"
        "  TCP    0.0.0.0:8000           0.0.0.0:0              LISTENING       4321\n"
        "  TCP    127.0.0.1:5432         127.0.0.1:50120        ESTABLISHED     4321\n"
        "  UDP    0.0.0.0:5353           *:*                                    1200\n"
    )
    rows = parse_netstat_output(win_out)
    assert ("TCP", "0.0.0.0", 8000, 4321) in rows
    assert ("UDP", "0.0.0.0", 5353, 1200) in rows
    assert all(port != 5432 for _, _, port, _ in rows)

    lin_out = 'tcp   LISTEN 0  128  127.0.0.1:3000  0.0.0.0:*  users:(("node",pid=9981,fd=21))\n'
    srows = parse_ss_output(lin_out)
    assert srows == [("TCP", "127.0.0.1", 3000, 9981, "node")]


def test_workspace_conflict_and_real_live_socket_collision(tmp_path: Path):
    # Two projects reserving port 8000 + one matching a real bound socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    live_port = sock.getsockname()[1]

    try:
        (tmp_path / "svc_a").mkdir()
        (tmp_path / "svc_a" / ".env.example").write_text(f"API_PORT={live_port}\n", encoding="utf-8")
        (tmp_path / "svc_b").mkdir()
        (tmp_path / "svc_b" / "docker-compose.yml").write_text(
            f"services:\n  web:\n    ports:\n      - '{live_port}:8000'\n", encoding="utf-8"
        )

        scanner = PortScanner()
        assert scanner.is_port_free(live_port) is False
        assert all(p != live_port for p in scanner.find_free_ports(start=live_port, count=3))

        fake_live = [
            PortBinding("TCP", "127.0.0.1", live_port, 99999, "python.exe", "python app.py", is_dev_server=True)
        ]
        report = PortLedgerManager(tmp_path).analyze(fake_live, free_suggestions=[live_port + 1])
        kinds = {c.kind for c in report.conflicts}
        assert "WORKSPACE_DUPLICATE" in kinds
        assert "LIVE_COLLISION" in kinds
    finally:
        sock.close()


def test_terminate_port_blocks_protected_process_and_requires_confirm(monkeypatch):
    scanner = PortScanner(system_name="Windows")
    monkeypatch.setattr(
        scanner,
        "scan_ports",
        lambda dev_only=False: [
            PortBinding("TCP", "0.0.0.0", 445, 4, "System", is_protected=True),
            PortBinding("TCP", "127.0.0.1", 8080, 7777, "node.exe", is_dev_server=True),
        ],
    )
    ok1, msg1 = scanner.terminate_port(8080, confirm=False)
    assert not ok1 and "--confirm" in msg1

    ok2, msg2 = scanner.terminate_port(445, confirm=True)
    assert not ok2 and "protected" in msg2.lower()


def test_cli_scan_json_html_and_export(tmp_path: Path, monkeypatch, capsys):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "package.json").write_text(
        json.dumps({"name": "app", "scripts": {"dev": "vite --port 5173"}}), encoding="utf-8"
    )
    monkeypatch.setattr(PortScanner, "scan_ports", lambda self, dev_only=False: [])
    monkeypatch.setattr(PortScanner, "find_free_ports", lambda self, start=8000, count=4: [8000, 8001])

    html_out = tmp_path / "ports.html"
    json_out = tmp_path / ".portledger.json"
    monkeypatch.setattr(
        "sys.argv",
        ["portledger", "scan", str(tmp_path), "--html", str(html_out), "--export", str(json_out), "--json"],
    )
    rc = cli_main()
    payload = json.loads(capsys.readouterr().out)

    assert rc == 0
    assert any(d["port"] == 5173 for d in payload["declared_ports"])
    assert html_out.exists() and "<svg" in html_out.read_text(encoding="utf-8")
    assert json_out.exists()
