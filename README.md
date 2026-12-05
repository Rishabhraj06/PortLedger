# PortLedger

> **Cross-Platform Dev Port, Zombie Server & Local Service Conflict Resolver**  
> *Map live listening sockets to PIDs and git repositories, catch `.env` / `docker-compose` port collisions, and safely free stuck dev ports.*

<div align="center">
  <img src="assets/demo.gif" width="100%" alt="PortLedger Live Demo"/>
</div>

---

## Why PortLedger?

Multi-service developers hit `Address already in use` (`EADDRINUSE` / `WinError 10048`) daily:
- **Mystery Listeners:** Something is holding port `8000` or `3000`, and `netstat`/`lsof` doesn't tell you which git repository or command started it.
- **Cross-Project Collisions:** Multiple repos declare `PORT=8000` in `.env.example`, `docker-compose.yml`, or `package.json` scripts.
- **Accidental Kills:** Blindly killing PIDs risks terminating critical OS processes.

**PortLedger** runs zero-dependency Python 3.9+ standard library (`0` third-party runtime dependencies) across Windows (`netstat` + CIM process metadata) and Linux/macOS (`ss` / `lsof` + `/proc`).

---

## Key Capabilities

- **Live Port → PID → Git Repo Mapping (`portledger scan`):** Links listening ports directly to `process_name`, `command_line`, and owning `.git` repository.
- **Workspace Manifest Conflict Detector:** Scans `.env*`, `docker-compose*.yml`, and `package.json` scripts for duplicate reservations and live collisions.
- **Safe Port Cleanup Gate (`portledger free <port> --confirm`):** Refuses to stop protected OS processes unless `--force-protected` is explicitly supplied.
- **Free Port Finder & Interactive HTML Map (`portledger find-free`, `--html`, `--export`, `--json`):** Finds consecutive free ports and exports a self-contained HTML port map + `.portledger.json`.

---

## Installation & Quickstart

```bash
git clone https://github.com/Rishabhraj06/PortLedger.git
cd PortLedger
pip install -e .
```

### Usage

```bash
# Scan live dev servers & workspace port conflicts
portledger scan . --dev-only --html portledger-report.html

# Inspect what owns port 8000 (dry-check), then safely free it
portledger free 8000
portledger free 8000 --confirm

# Find 5 consecutive free ports starting from 8000
portledger find-free --from 8000 --count 5
```

---

## Verification

```bash
python -m pytest tests -v
# 4 passed
```

---

## Author & License

- **Author:** Rishabh Raj ([@Rishabhraj06](https://github.com/Rishabhraj06))
- **License:** MIT
