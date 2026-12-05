"""Cross-platform listening port & process ownership inspector."""

from __future__ import annotations

import json
import os
import platform
import re
import socket
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

DEV_RUNTIME_NAMES = {
    "python", "python3", "pythonw", "uvicorn", "gunicorn", "fastapi", "flask", "streamlit",
    "node", "nodejs", "npm", "npx", "pnpm", "yarn", "bun", "deno", "vite", "next",
    "ruby", "rails", "go", "cargo", "java", "gradle", "mvn", "php", "docker-proxy",
    "com.docker.backend", "nginx", "caddy", "postgres", "redis-server", "mongod",
}

SYSTEM_PROTECTED_NAMES = {
    "system", "svchost", "lsass", "services", "wininit", "csrss", "smss",
    "init", "systemd", "launchd", "kernel_task",
}

NETSTAT_LINE_RE = re.compile(
    r"^\s*(TCP|UDP)\s+(\S+):(\d+)\s+\S+\s+(?:(LISTENING)\s+)?(\d+)\s*$",
    re.IGNORECASE,
)
SS_LINE_RE = re.compile(
    r"^(tcp|udp)\s+LISTEN\s+\d+\s+\d+\s+(\S+):(\d+)\s+\S+\s+.*?(?:users:\(\(\"([^\"]+)\",pid=(\d+))?",
    re.IGNORECASE,
)
LSOF_NAME_RE = re.compile(r"^(\S+)\s+(\d+)\s+.*?(TCP|UDP)\s+(\S+):(\d+)\s+\(LISTEN\)", re.IGNORECASE)


@dataclass
class PortBinding:
    protocol: str
    address: str
    port: int
    pid: int
    process_name: str = "unknown"
    command_line: str = ""
    git_repo: Optional[str] = None
    is_dev_server: bool = False
    is_protected: bool = False
    kill_command: str = ""

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


def _infer_git_repo_from_text(command_line: str) -> Optional[str]:
    """Walk path tokens inside a command line to identify owning git repository name."""
    if not command_line:
        return None
    for token in re.findall(r"[A-Za-z]:\\[^\s\"']+|[A-Za-z]:/[^\s\"']+|/[^\s\"']+", command_line):
        p = Path(token.rstrip(",;"))
        for parent in [p, *p.parents]:
            try:
                if parent.is_dir() and (parent / ".git").exists():
                    return parent.name
            except OSError:
                break
    return None


def parse_netstat_output(output: str) -> List[Tuple[str, str, int, int]]:
    """Parse Windows `netstat -ano` output into (protocol, address, port, pid) for listening sockets."""
    rows: List[Tuple[str, str, int, int]] = []
    seen = set()
    for line in output.splitlines():
        m = NETSTAT_LINE_RE.match(line)
        if not m:
            continue
        proto = m.group(1).upper()
        addr = m.group(2)
        port = int(m.group(3))
        state = (m.group(4) or "").upper()
        pid = int(m.group(5))
        if proto == "TCP" and state != "LISTENING":
            continue
        if pid <= 0:
            continue
        key = (proto, addr, port, pid)
        if key not in seen:
            seen.add(key)
            rows.append(key)
    return rows


def parse_ss_output(output: str) -> List[Tuple[str, str, int, int, str]]:
    """Parse Linux `ss -tulpn` output into (protocol, address, port, pid, process_name)."""
    rows: List[Tuple[str, str, int, int, str]] = []
    seen = set()
    for line in output.splitlines():
        m = SS_LINE_RE.match(line.strip())
        if not m:
            continue
        proto = m.group(1).upper()
        addr = m.group(2)
        port = int(m.group(3))
        proc = m.group(4) or "unknown"
        pid = int(m.group(5) or 0)
        key = (proto, addr, port, pid)
        if key not in seen:
            seen.add(key)
            rows.append((proto, addr, port, pid, proc))
    return rows


class PortScanner:
    """Inspects live listening ports, maps owning processes & repos, and finds free ports."""

    def __init__(self, system_name: Optional[str] = None):
        self.system_name = system_name or platform.system()

    def scan_ports(self, dev_only: bool = False) -> List[PortBinding]:
        if self.system_name == "Windows":
            bindings = self._scan_windows()
        else:
            bindings = self._scan_posix()

        bindings.sort(key=lambda b: (b.port, b.pid))
        if dev_only:
            return [b for b in bindings if b.is_dev_server]
        return bindings

    def _scan_windows(self) -> List[PortBinding]:
        proc = subprocess.run(
            ["netstat", "-ano"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
        )
        raw_rows = parse_netstat_output(proc.stdout)
        pids = sorted({pid for _, _, _, pid in raw_rows})
        proc_meta = self._fetch_windows_process_map(pids)

        bindings: List[PortBinding] = []
        for proto, addr, port, pid in raw_rows:
            name, cmdline = proc_meta.get(pid, ("unknown", ""))
            stem = Path(name).stem.lower()
            is_prot = stem in SYSTEM_PROTECTED_NAMES or pid in (0, 4)
            is_dev = (stem in DEV_RUNTIME_NAMES) or (not is_prot and 3000 <= port <= 9999)
            bindings.append(
                PortBinding(
                    protocol=proto,
                    address=addr,
                    port=port,
                    pid=pid,
                    process_name=name,
                    command_line=cmdline,
                    git_repo=_infer_git_repo_from_text(cmdline),
                    is_dev_server=is_dev,
                    is_protected=is_prot,
                    kill_command=f"taskkill /PID {pid} /T /F",
                )
            )
        return bindings

    @staticmethod
    def _fetch_windows_process_map(pids: List[int]) -> Dict[int, Tuple[str, str]]:
        if not pids:
            return {}
        ps_cmd = (
            "Get-CimInstance Win32_Process | Select-Object ProcessId,Name,CommandLine | ConvertTo-Json -Compress"
        )
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
        )
        mapping: Dict[int, Tuple[str, str]] = {}
        if proc.returncode != 0 or not proc.stdout.strip():
            return mapping
        try:
            data = json.loads(proc.stdout)
            items = data if isinstance(data, list) else [data]
            pid_set = set(pids)
            for item in items:
                pid = int(item.get("ProcessId") or 0)
                if pid in pid_set:
                    mapping[pid] = (
                        str(item.get("Name") or "unknown"),
                        str(item.get("CommandLine") or ""),
                    )
        except (json.JSONDecodeError, ValueError, TypeError):
            return mapping
        return mapping

    def _scan_posix(self) -> List[PortBinding]:
        bindings: List[PortBinding] = []
        ss_proc = subprocess.run(
            ["ss", "-tulpn"], capture_output=True, text=True, timeout=10, check=False
        )
        if ss_proc.returncode == 0 and ss_proc.stdout:
            for proto, addr, port, pid, name in parse_ss_output(ss_proc.stdout):
                cmdline = self._read_posix_cmdline(pid)
                stem = Path(name).stem.lower()
                is_prot = stem in SYSTEM_PROTECTED_NAMES or pid == 1
                is_dev = (stem in DEV_RUNTIME_NAMES) or (not is_prot and 3000 <= port <= 9999)
                bindings.append(
                    PortBinding(
                        protocol=proto,
                        address=addr,
                        port=port,
                        pid=pid,
                        process_name=name,
                        command_line=cmdline,
                        git_repo=_infer_git_repo_from_text(cmdline),
                        is_dev_server=is_dev,
                        is_protected=is_prot,
                        kill_command=f"kill -TERM {pid}",
                    )
                )
            return bindings

        lsof_proc = subprocess.run(
            ["lsof", "-i", "-P", "-n", "-sTCP:LISTEN"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if lsof_proc.returncode == 0:
            for line in lsof_proc.stdout.splitlines():
                m = LSOF_NAME_RE.match(line.strip())
                if not m:
                    continue
                name, pid_s, proto, addr, port_s = m.groups()
                pid, port = int(pid_s), int(port_s)
                cmdline = self._read_posix_cmdline(pid)
                stem = Path(name).stem.lower()
                is_prot = stem in SYSTEM_PROTECTED_NAMES or pid == 1
                is_dev = (stem in DEV_RUNTIME_NAMES) or (not is_prot and 3000 <= port <= 9999)
                bindings.append(
                    PortBinding(
                        protocol=proto.upper(),
                        address=addr,
                        port=port,
                        pid=pid,
                        process_name=name,
                        command_line=cmdline,
                        git_repo=_infer_git_repo_from_text(cmdline),
                        is_dev_server=is_dev,
                        is_protected=is_prot,
                        kill_command=f"kill -TERM {pid}",
                    )
                )
        return bindings

    @staticmethod
    def _read_posix_cmdline(pid: int) -> str:
        if pid <= 0:
            return ""
        proc_cmd = Path(f"/proc/{pid}/cmdline")
        if proc_cmd.exists():
            try:
                return proc_cmd.read_bytes().replace(b"\x00", b" ").decode("utf-8", errors="replace").strip()
            except OSError:
                return ""
        p = subprocess.run(["ps", "-p", str(pid), "-o", "args="], capture_output=True, text=True, check=False)
        return p.stdout.strip() if p.returncode == 0 else ""

    @staticmethod
    def is_port_free(port: int, host: str = "127.0.0.1") -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.3)
            return sock.connect_ex((host, port)) != 0

    def find_free_ports(self, start: int = 8000, count: int = 5) -> List[int]:
        free: List[int] = []
        active_ports = {b.port for b in self.scan_ports()}
        cand = max(1024, start)
        while len(free) < count and cand <= 65535:
            if cand not in active_ports and self.is_port_free(cand):
                free.append(cand)
            cand += 1
        return free

    def terminate_port(self, port: int, confirm: bool = False, force_protected: bool = False) -> Tuple[bool, str]:
        matches = [b for b in self.scan_ports() if b.port == port]
        if not matches:
            return False, f"No active listener found on port {port}."
        if not confirm:
            pids = ", ".join(f"{m.process_name}(PID {m.pid})" for m in matches)
            return False, f"Dry-check: port {port} owned by {pids}. Re-run with --confirm to terminate."

        killed: List[str] = []
        for m in matches:
            if m.is_protected and not force_protected:
                return False, f"Blocked: port {port} belongs to protected OS process '{m.process_name}' (PID {m.pid})."
            if self.system_name == "Windows":
                p = subprocess.run(["taskkill", "/PID", str(m.pid), "/T", "/F"], capture_output=True, text=True, check=False)
            else:
                p = subprocess.run(["kill", "-TERM", str(m.pid)], capture_output=True, text=True, check=False)
            if p.returncode != 0:
                return False, f"Failed to stop PID {m.pid}: {(p.stderr or p.stdout).strip()}"
            killed.append(f"{m.process_name} (PID {m.pid})")
        return True, f"Freed port {port} by stopping: {', '.join(killed)}"
