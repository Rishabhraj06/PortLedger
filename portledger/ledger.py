"""Workspace port declaration discovery, collision checks, and .portledger.json export."""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from portledger.scanner import PortBinding

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv", "venv", "node_modules", "dist", "build"}

ENV_PORT_RE = re.compile(r"^\s*(?:export\s+)?([A-Z0-9_]*PORT[A-Z0-9_]*)\s*=\s*(\d{2,5})\b", re.MULTILINE)
COMPOSE_PORT_RE = re.compile(r"""['"]?(\d{2,5}):\d{2,5}['"]?""")
URL_PORT_RE = re.compile(r"""(?:localhost|127\.0\.0\.1|0\.0\.0\.0):(\d{2,5})\b""")
CLI_PORT_RE = re.compile(r"""(?:--port|-p)\s+(\d{2,5})\b""")


@dataclass
class DeclaredPort:
    project: str
    port: int
    source_file: str
    detail: str


@dataclass
class PortConflict:
    port: int
    kind: str       # "LIVE_COLLISION" | "WORKSPACE_DUPLICATE"
    severity: str   # "HIGH" | "MEDIUM"
    projects: List[str]
    message: str
    recommendation: str


@dataclass
class LedgerReport:
    workspace: str
    live_bindings: List[PortBinding]
    declared_ports: List[DeclaredPort]
    conflicts: List[PortConflict]
    free_suggestions: List[int] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "workspace": self.workspace,
            "live_bindings": [b.to_dict() for b in self.live_bindings],
            "declared_ports": [asdict(d) for d in self.declared_ports],
            "conflicts": [asdict(c) for c in self.conflicts],
            "free_suggestions": self.free_suggestions,
        }


class PortLedgerManager:
    """Scans local project manifests for port declarations and detects conflicts."""

    def __init__(self, workspace: Path):
        self.workspace = Path(workspace).resolve()

    def scan_declared_ports(self) -> List[DeclaredPort]:
        declared: List[DeclaredPort] = []
        seen = set()

        for root, dirs, files in os.walk(self.workspace):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for fname in files:
                low = fname.lower()
                if not (
                    low.startswith(".env")
                    or low.startswith("docker-compose")
                    or low in {"package.json", "procfile", "dockerfile"}
                ):
                    continue
                fpath = Path(root) / fname
                rel = fpath.relative_to(self.workspace).as_posix()
                project = rel.split("/", 1)[0] if "/" in rel else self.workspace.name
                try:
                    text = fpath.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue

                candidates: List[tuple[int, str]] = []
                if low.startswith(".env"):
                    for key, val in ENV_PORT_RE.findall(text):
                        candidates.append((int(val), key))
                elif low.startswith("docker-compose"):
                    for val in COMPOSE_PORT_RE.findall(text):
                        candidates.append((int(val), "docker-compose host mapping"))
                elif low == "package.json":
                    try:
                        pkg = json.loads(text)
                        for s_name, s_cmd in (pkg.get("scripts") or {}).items():
                            for val in CLI_PORT_RE.findall(str(s_cmd)):
                                candidates.append((int(val), f"npm script '{s_name}'"))
                    except json.JSONDecodeError:
                        continue
                else:
                    for val in CLI_PORT_RE.findall(text):
                        candidates.append((int(val), fname))

                for port, detail in candidates:
                    if not (1024 <= port <= 65535):
                        continue
                    key = (project, port, rel)
                    if key not in seen:
                        seen.add(key)
                        declared.append(DeclaredPort(project=project, port=port, source_file=rel, detail=detail))

        declared.sort(key=lambda d: (d.port, d.project))
        return declared

    def analyze(self, live_bindings: List[PortBinding], free_suggestions: Optional[List[int]] = None) -> LedgerReport:
        declared = self.scan_declared_ports()
        conflicts: List[PortConflict] = []

        # 1. Workspace duplicate reservations (multiple projects claiming same port)
        by_port: Dict[int, List[DeclaredPort]] = {}
        for d in declared:
            by_port.setdefault(d.port, []).append(d)

        for port, items in sorted(by_port.items()):
            projects = sorted({i.project for i in items})
            if len(projects) > 1:
                conflicts.append(
                    PortConflict(
                        port=port,
                        kind="WORKSPACE_DUPLICATE",
                        severity="MEDIUM",
                        projects=projects,
                        message=f"Port {port} is declared by multiple projects: {', '.join(projects)}.",
                        recommendation="Assign unique per-service dev ports in .env or docker-compose.yml.",
                    )
                )

        # 2. Live collisions (declared port already occupied by a running process)
        live_by_port: Dict[int, List[PortBinding]] = {}
        for b in live_bindings:
            live_by_port.setdefault(b.port, []).append(b)

        for port, items in sorted(by_port.items()):
            if port not in live_by_port:
                continue
            owners = live_by_port[port]
            declared_projs = sorted({i.project for i in items})
            owner_desc = ", ".join(
                f"{o.process_name} (PID {o.pid}" + (f", repo={o.git_repo})" if o.git_repo else ")")
                for o in owners
            )
            # Only flag collision if running process repo differs or is unknown
            mismatch = any(o.git_repo is None or o.git_repo not in declared_projs for o in owners)
            if mismatch:
                conflicts.append(
                    PortConflict(
                        port=port,
                        kind="LIVE_COLLISION",
                        severity="HIGH",
                        projects=declared_projs,
                        message=f"Declared port {port} (for {', '.join(declared_projs)}) is currently held by {owner_desc}.",
                        recommendation=f"Run `portledger free {port} --confirm` or launch on another port.",
                    )
                )

        return LedgerReport(
            workspace=self.workspace.as_posix(),
            live_bindings=live_bindings,
            declared_ports=declared,
            conflicts=conflicts,
            free_suggestions=free_suggestions or [],
        )
