# Localhost AppHub

A lightweight, always-on macOS dashboard for discovering, launching, stopping, and monitoring local web applications (Flask, Shiny for Python, FastAPI, Streamlit, etc.) from a single bookmarked page at `http://localhost:9000`.

Instead of opening Terminal, activating virtual environments, and remembering port numbers for each project, AppHub scans your home directory for standardized `controller.sh` scripts, reads their metadata headers, monitors active TCP ports via `lsof`, and automatically shuts down idle apps.

---

## Features

* **Auto-Discovery (`controller.sh` Scanning):** One-click rescan of your home directory (`~`, up to depth 10) for `controller.sh` files, automatically pruning heavy/system folders (`Library`, `.venv`, `venv`, `node_modules`, `.Trash`, `.git`, `Applications`).
* **Zero-Config Metadata Parsing:** Extracts app name, description, category, port, and idle timeout directly from `# @key: value` comments in the first 25 lines of each `controller.sh`.
* **Live Port Monitoring:** Uses `lsof` to detect which registered apps are online and lists all other active background `localhost` TCP ports in a separate section.
* **One-Click Start / Stop:** Executes `bash controller.sh start` or `bash controller.sh stop` with inline loading feedback.
* **Automatic Idle Shutdown:** Background watchdog thread runs every 30 seconds, checks for active `ESTABLISHED` TCP/WebSocket connections via `lsof`, and stops apps that stay idle longer than their configured `@idle_timeout`.
* **Always-On Background Service:** Managed by macOS `launchd` so AppHub starts automatically at login and stays alive.
* **Compact Responsive UI:** Built-in light (parchment & pine) and dark (deep fjord & slate) themes with a top-right toggle and saved preference.

---

## Architecture & Directory Structure

```text
~/apphub/
├── hub.py                  # Flask backend, scanner, lsof monitor, idle watchdog
├── templates/
│   └── index.html          # Single-page dashboard UI (light/dark themes, spinners)
├── registry.json           # Auto-generated list of discovered controller.sh apps
├── hub.log                 # Standard output log (when managed by launchd)
├── hub.err.log             # Standard error log (when managed by launchd)
└── .venv/                  # Python virtual environment for AppHub (Flask)

~/Library/LaunchAgents/
└── com.user.apphub.plist   # macOS LaunchAgent config for always-on execution