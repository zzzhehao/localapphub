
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
```

Each managed app lives anywhere inside your home directory (up to 10 folders deep) with a `controller.sh` file next to its entry point:

```text
~/projects/my_app/
├── app.py                  # Your Flask / Shiny / Python app
├── controller.sh           # Metadata + start/stop/status contract
├── .venv/                  # (Optional) App-specific virtual environment
├── .app.pid                # (Auto-generated) Active process ID
└── .app.log                # (Auto-generated) App stdout/stderr log
```

---

## Installation & Setup

### 1. Create the AppHub Directory & Virtual Environment

Open Terminal and run:

```bash
mkdir -p ~/apphub/templates
cd ~/apphub
python3 -m venv .venv
source .venv/bin/activate
pip install flask
```

### 2. Place the Application Files

Save the following files in their respective locations:
* `~/apphub/hub.py`
* `~/apphub/templates/index.html`

### 3. Test Manually First

Start AppHub directly to confirm everything loads cleanly:

```bash
~/apphub/.venv/bin/python ~/apphub/hub.py
```

Open `http://localhost:9000` in your browser, bookmark it, and click **↻ Rescan**. Once confirmed, stop the manual process with `Ctrl + C`.

### 4. Configure Always-On Startup (`launchd`)

Create `~/Library/LaunchAgents/com.user.apphub.plist` (replace `YOUR_USERNAME` with your macOS username from `whoami`):

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.user.apphub</string>
  <key>ProgramArguments</key>
  <array>
    <string>/Users/YOUR_USERNAME/apphub/.venv/bin/python</string>
    <string>/Users/YOUR_USERNAME/apphub/hub.py</string>
  </array>
  <key>WorkingDirectory</key>
  <string>/Users/YOUR_USERNAME/apphub</string>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>/Users/YOUR_USERNAME/apphub/hub.log</string>
  <key>StandardErrorPath</key>
  <string>/Users/YOUR_USERNAME/apphub/hub.err.log</string>
</dict>
</plist>
```

Load the LaunchAgent:

```bash
launchctl load ~/Library/LaunchAgents/com.user.apphub.plist
```

### 5. Managing the Background Service

| Action | Command |
| :--- | :--- |
| **Restart** (after editing `hub.py` or `index.html`) | `launchctl kickstart -k gui/$(id -u)/com.user.apphub` |
| **Stop / Unload** | `launchctl unload ~/Library/LaunchAgents/com.user.apphub.plist` |
| **Start / Reload** | `launchctl load ~/Library/LaunchAgents/com.user.apphub.plist` |
| **Check Logs** | `tail -n 50 ~/apphub/hub.err.log` |

> **Important:** Because Flask runs with `debug=False`, Jinja templates (`templates/index.html`) are cached in memory. Always run `launchctl kickstart -k gui/$(id -u)/com.user.apphub` and hard-refresh the browser (`Cmd + Shift + R`) after editing `hub.py` or `index.html`.

---

## Writing `controller.sh` for a New App

Every app you want AppHub to manage must have an executable file named **exactly** `controller.sh`.

### Metadata Header Specification

AppHub scans the **first 25 lines** of each `controller.sh` for comments matching `^#\s*@(\w+):\s*(.+)$`:

| Key | Type | Required | Description | Default |
| :--- | :--- | :--- | :--- | :--- |
| `@name` | string | Recommended | Display title on the dashboard card | Folder name |
| `@description` | string | Optional | Short subtitle shown under the title | `""` |
| `@category` | string | Optional | Category tag (e.g., `Tools`, `Science`) | `General` |
| `@port` | integer | **Yes** (for status & watchdog) | Explicit localhost port the app binds to | `None` |
| `@idle_timeout` | integer | Optional | Seconds of inactivity before auto-stop (`0` = disabled) | `0` |

### Required CLI Actions

AppHub invokes scripts with `bash /path/to/controller.sh <action>` and a 15-second timeout:
* `start` — Starts the app in the background (`nohup ... &`), writes its PID to `.app.pid`, logs output to `.app.log`, and returns exit code `0`.
* `stop` — Kills the process recorded in `.app.pid` and removes the PID file.
* `status` — Prints `running:<port>` if active, or `stopped` otherwise.

### Best Practices for `controller.sh`

1. **Always use full paths to executables inside `nohup`.** Background services under `launchd` have a minimal `PATH` and may not find bare `shiny` or `python` binaries. Always call `"$VENV/bin/python"` or `"$VENV/bin/shiny"` (or the full path from `which shiny`).
2. **Disable framework auto-reloaders.** In Flask, pass `use_reloader=False` to `app.run(...)`. Reloaders spawn a child process that breaks `.app.pid` tracking when stopping the app.
3. **Bind explicitly to a fixed port.** Pass the exact port declared in `@port` via CLI flag (`--port "$PORT"`) or environment variable (`APP_PORT="$PORT"`). Avoid macOS AirPlay's default port `5000`.
4. **Make the script executable:**
   ```bash
   chmod +x /path/to/your/app/controller.sh
   ```

---

### Template A: Flask App (`app.py`)

In `app.py`, read the port from an environment variable and disable the reloader:

```python
if __name__ == "__main__":
    import os
    port = int(os.environ.get("APP_PORT", 5050))
    app.run(debug=True, port=port, use_reloader=False)
```

In `controller.sh`:

```bash
#!/usr/bin/env bash
# @name: My Flask App
# @description: Short description of what it does
# @category: Tools
# @port: 5050
# @idle_timeout: 900

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT=5050
PID_FILE="$DIR/.app.pid"
LOG_FILE="$DIR/.app.log"
VENV="$DIR/.venv"

case "$1" in
  start)
    if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
      echo "Already running on http://localhost:$PORT"
      exit 0
    fi
    APP_PORT="$PORT" nohup "$VENV/bin/python" "$DIR/app.py" > "$LOG_FILE" 2>&1 &
    echo $! > "$PID_FILE"
    echo "http://localhost:$PORT"
    ;;
  stop)
    if [ -f "$PID_FILE" ]; then
      kill "$(cat "$PID_FILE")" 2>/dev/null && rm -f "$PID_FILE"
    fi
    ;;
  status)
    if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
      echo "running:$PORT"
    else
      echo "stopped"
    fi
    ;;
esac
```

---

### Template B: Shiny for Python App (`app.py`)

```bash
#!/usr/bin/env bash
# @name: Lab LIMS
# @description: PCR, Sequencing & Dashboard tracking
# @category: Science
# @port: 8001
# @idle_timeout: 1800

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT=8001
PID_FILE="$DIR/.app.pid"
LOG_FILE="$DIR/.app.log"
VENV="$DIR/.venv" # Or full path to a shared venv

case "$1" in
  start)
    if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
      echo "Already running on http://localhost:$PORT"
      exit 0
    fi
    nohup "$VENV/bin/shiny" run "$DIR/app.py" --host 127.0.0.1 --port "$PORT" > "$LOG_FILE" 2>&1 &
    echo $! > "$PID_FILE"
    echo "http://localhost:$PORT"
    ;;
  stop)
    if [ -f "$PID_FILE" ]; then
      kill "$(cat "$PID_FILE")" 2>/dev/null && rm -f "$PID_FILE"
    fi
    ;;
  status)
    if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
      echo "running:$PORT"
    else
      echo "stopped"
    fi
    ;;
esac
```

---

## API Reference (`hub.py`)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Serves the dashboard UI (`templates/index.html`) |
| `GET` | `/api/status` | Returns JSON containing `registered` apps (with `online`, `url`, `pid`, `idle_seconds`) and `unregistered` active localhost ports |
| `POST` | `/api/scan` | Runs `scan_controllers()`, updates `registry.json`, and returns `{ "status": "ok", "count": <n> }` |
| `POST` | `/api/apps/<app_id>/start` | Executes `bash controller.sh start`, records `last_active`, waits 1.5s, and returns `{ "ok": bool, "output": str }` |
| `POST` | `/api/apps/<app_id>/stop` | Executes `bash controller.sh stop`, clears `last_active`, and returns `{ "ok": bool, "output": str }` |
| `POST` | `/api/apps/<app_id>/touch` | Refreshes `last_active` timestamp when a user opens an app from the dashboard |

---

## Troubleshooting

### App Does Not Appear After Clicking Rescan
* **Check depth or pruned folders:** `hub.py` searches `~` up to `-maxdepth 10` and skips `Library` (including iCloud Drive at `~/Library/Mobile Documents`), `.venv`, `venv`, `node_modules`, `.Trash`, `.git`, and `Applications`. Verify with:
  ```bash
  find ~ -maxdepth 10 -name controller.sh 2>/dev/null
  ```
* **Check exact filename:** Must be `controller.sh` (lowercase, no `.txt` extension).
* **Check `registry.json`:** Inspect `cat ~/apphub/registry.json` to confirm the path and parsed metadata.

### Clicking "Start" Does Nothing / Port Fails to Open
* **Test manually with `bash` and `start`:** Always pass the `start` argument and use `bash` (not `sh`, since `BASH_SOURCE[0]` requires Bash):
  ```bash
  cd /path/to/your/app
  bash controller.sh start
  cat .app.log
  ```
* **`nohup: shiny: No such file or directory`:** Replace bare `shiny` with the full path (`"$VENV/bin/shiny"` or the output of `which shiny`).
* **`ImportError: no pq wrapper available` (psycopg):** Install the binary extra in the exact environment used by `controller.sh`:
  ```bash
  /path/to/venv/bin/pip install "psycopg[binary]"
  ```
* **Stale `.app.pid` file:** If an app crashed previously, remove the stale PID file with `rm -f .app.pid` and retry.

### UI Changes Not Showing After Editing `index.html`
Restart the background service and hard-refresh your browser (`Cmd + Shift + R`):
```bash
launchctl kickstart -k gui/$(id -u)/com.user.apphub
```
