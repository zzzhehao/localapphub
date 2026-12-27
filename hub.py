# after edit, run `launchctl kickstart -k gui/$(id -u)/com.user.apphub` to restart the backgroun
# make sure controller.sh are executable: `chmod +x /path/to/your/app/controller.sh`


import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from flask import Flask, jsonify, render_template, request

app = Flask(__name__)

HUB_PORT = 9000
BASE_DIR = Path.home() / "apphub"
REGISTRY_FILE = BASE_DIR / "registry.json"

# Track last active timestamp for registered apps: {app_id: unix_timestamp}
last_active = {}
registry_lock = threading.Lock()


def load_registry():
    if not REGISTRY_FILE.exists():
        return []
    try:
        with open(REGISTRY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def save_registry(apps):
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    with open(REGISTRY_FILE, "w", encoding="utf-8") as f:
        json.dump(apps, f, indent=2)


def parse_controller_metadata(script_path: str):
    """Reads # @key: value headers from the first 25 lines of controller.sh."""
    meta = {
        "id": str(abs(hash(script_path))),
        "path": script_path,
        "dir": os.path.dirname(script_path),
        "name": os.path.basename(os.path.dirname(script_path)),
        "description": "",
        "category": "General",
        "port": None,
        "idle_timeout": 0,  # 0 = disabled
    }
    try:
        with open(script_path, "r", encoding="utf-8", errors="ignore") as f:
            for _ in range(25):
                line = f.readline()
                if not line:
                    break
                match = re.match(r"^#\s*@(\w+):\s*(.+)$", line.strip())
                if match:
                    key, val = match.group(1).lower(), match.group(2).strip()
                    if key in ("port", "idle_timeout"):
                        try:
                            meta[key] = int(val)
                        except ValueError:
                            pass
                    elif key in ("name", "description", "category"):
                        meta[key] = val
    except Exception as e:
        print(f"[WARN] Could not parse {script_path}: {e}")
    return meta


def scan_controllers():
    """Scans the user's home directory for controller.sh while pruning heavy dirs."""
    cmd = [
        "find",
        str(Path.home()),
        "-maxdepth",
        "10",
        "(",
        "-name", "Library",
        "-o", "-name", ".venv",
        "-o", "-name", "venv",
        "-o", "-name", "node_modules",
        "-o", "-name", ".Trash",
        "-o", "-name", ".git",
        "-o", "-name", "Applications",
        ")",
        "-prune",
        "-o",
        "-name", "controller.sh",
        "-print",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    paths = sorted(set(line.strip() for line in res.stdout.splitlines() if line.strip()))
    apps = [parse_controller_metadata(p) for p in paths]
    with registry_lock:
        save_registry(apps)
    return apps


def get_listening_ports():
    """Uses lsof to find all TCP LISTEN ports on macOS."""
    cmd = ["lsof", "-nP", "-iTCP", "-sTCP:LISTEN"]
    res = subprocess.run(cmd, capture_output=True, text=True)
    ports = {}
    for line in res.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 9:
            continue
        proc_name, pid, addr = parts[0], parts[1], parts[8]
        match = re.search(r":(\d+)$", addr)
        if match:
            port = int(match.group(1))
            if port not in ports:
                ports[port] = {
                    "port": port,
                    "process": proc_name,
                    "pid": pid,
                    "url": f"http://localhost:{port}",
                }
    return ports


def has_active_connection(port: int) -> bool:
    """Checks if a port has any ESTABLISHED TCP connections (e.g. open browser/WebSocket)."""
    cmd = ["lsof", "-nP", f"-iTCP:{port}", "-sTCP:ESTABLISHED"]
    res = subprocess.run(cmd, capture_output=True, text=True)
    lines = res.stdout.splitlines()
    return len(lines) > 1


def run_controller(script_path: str, action: str):
    """Runs bash /path/to/controller.sh <action>."""
    if not os.path.exists(script_path):
        return False, "controller.sh not found"
    try:
        res = subprocess.run(
            ["bash", script_path, action],
            cwd=os.path.dirname(script_path),
            capture_output=True,
            text=True,
            timeout=15,
        )
        return res.returncode == 0, (res.stdout + res.stderr).strip()
    except Exception as e:
        return False, str(e)


def idle_watchdog():
    """Background thread that shuts down idle apps based on @idle_timeout."""
    while True:
        time.sleep(30)
        apps = load_registry()
        listening = get_listening_ports()
        now = time.time()

        for a in apps:
            port = a.get("port")
            timeout = a.get("idle_timeout") or 0
            app_id = a["id"]
            if not port or timeout <= 0:
                continue

            if port in listening:
                # If someone has an open socket/WebSocket, mark as active
                if has_active_connection(port):
                    last_active[app_id] = now
                elif app_id not in last_active:
                    last_active[app_id] = now
                elif (now - last_active[app_id]) > timeout:
                    print(f"[WATCHDOG] Stopping idle app '{a['name']}' (port {port})")
                    run_controller(a["path"], "stop")
                    last_active.pop(app_id, None)
            else:
                last_active.pop(app_id, None)


# --- Routes ---

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/status")
def api_status():
    apps = load_registry()
    listening = get_listening_ports()
    registered_ports = set()
    now = time.time()

    enriched_apps = []
    for a in apps:
        port = a.get("port")
        is_online = port in listening if port else False
        if port:
            registered_ports.add(port)
        idle_secs = None
        if is_online and a["id"] in last_active:
            idle_secs = int(now - last_active[a["id"]])

        enriched_apps.append({
            **a,
            "online": is_online,
            "url": f"http://localhost:{port}" if port else None,
            "pid": listening[port]["pid"] if is_online else None,
            "idle_seconds": idle_secs,
        })

    # Collect unregistered listening ports (excluding the Hub itself)
    unregistered = [
        info for p, info in sorted(listening.items())
        if p not in registered_ports and p != HUB_PORT
    ]

    return jsonify({
        "registered": enriched_apps,
        "unregistered": unregistered,
    })


@app.route("/api/scan", methods=["POST"])
def api_scan():
    apps = scan_controllers()
    return jsonify({"status": "ok", "count": len(apps)})


@app.route("/api/apps/<app_id>/<action>", methods=["POST"])
def api_app_action(app_id, action):
    if action not in ("start", "stop"):
        return jsonify({"error": "Invalid action"}), 400
    apps = load_registry()
    target = next((a for a in apps if a["id"] == app_id), None)
    if not target:
        return jsonify({"error": "App not found"}), 404

    ok, output = run_controller(target["path"], action)
    if action == "start" and ok:
        last_active[app_id] = time.time()
        # Give the app a moment to bind its port
        time.sleep(1.5)
    elif action == "stop":
        last_active.pop(app_id, None)

    return jsonify({"ok": ok, "output": output})


@app.route("/api/apps/<app_id>/touch", methods=["POST"])
def api_touch_app(app_id):
    """Updates last_active timestamp when the user opens an app from the dashboard."""
    last_active[app_id] = time.time()
    return jsonify({"ok": True})


if __name__ == "__main__":
    # Initial scan on first boot if registry is missing
    if not REGISTRY_FILE.exists():
        scan_controllers()
    watchdog_thread = threading.Thread(target=idle_watchdog, daemon=True)
    watchdog_thread.start()
    app.run(host="127.0.0.1", port=HUB_PORT, debug=False, use_reloader=False)