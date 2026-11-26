"""
Financial Forensics – Desktop-Launcher.

Beim Doppelklick:
  1. Startet sich selbst mit dem Argument "--server" als versteckten
     Kindprozess; dieser betreibt den Streamlit-Server auf 127.0.0.1 an einem
     freien Port.
  2. Öffnet ein eigenes Fenster (Edge WebView2, pywebview) und lädt das
     Dashboard, sobald der Server bereit ist.
  3. Beendet den Server, wenn das Fenster geschlossen wird. Endet der
     Hauptprozess unerwartet, bemerkt der Server das und beendet sich selbst.

Funktioniert auch in der Entwicklungsumgebung:
    .venv\\Scripts\\python desktop\\launcher.py
"""

from __future__ import annotations

import multiprocessing
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

APP_TITLE = "Financial Forensics Dashboard"
FROZEN = getattr(sys, "frozen", False)

if FROZEN:
    BUNDLE = Path(sys._MEIPASS)                      # PyInstaller-Ordner _internal
else:
    BUNDLE = Path(__file__).resolve().parent.parent  # Projektwurzel

DASHBOARD_DIR = BUNDLE / "dashboard"
SAMPLE_DATA_DIR = BUNDLE / "data" / "raw"
LOG_DIR = Path(os.getenv("LOCALAPPDATA", Path.home())) / "FinForensics" / "logs"


# --------------------------------------------------------------------------
# Serverprozess
# --------------------------------------------------------------------------

def _watch_parent(parent_pid: int) -> None:
    """Server beenden, sobald der Fensterprozess endet (Windows)."""
    import ctypes
    SYNCHRONIZE, INFINITE = 0x00100000, 0xFFFFFFFF
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(SYNCHRONIZE, False, parent_pid)
    if not handle:
        os._exit(0)
    kernel32.WaitForSingleObject(handle, INFINITE)
    os._exit(0)


def run_server(port: int, parent_pid: int) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log = open(LOG_DIR / "server.log", "a", encoding="utf-8", buffering=1)
    # Eine Fenster-EXE (ohne Konsole) hat kein stdout/stderr; in die Logdatei umleiten
    sys.stdout = sys.stderr = log
    print(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} server start, port {port}")

    threading.Thread(target=_watch_parent, args=(parent_pid,), daemon=True).start()

    os.environ.setdefault("FINFORENSICS_DATA_DIR", str(SAMPLE_DATA_DIR))
    sys.path.insert(0, str(DASHBOARD_DIR))

    from streamlit.web import cli as stcli

    sys.argv = [
        "streamlit", "run", str(DASHBOARD_DIR / "app.py"),
        "--global.developmentMode=false",
        "--server.headless=true",
        "--server.address=127.0.0.1",
        f"--server.port={port}",
        "--server.fileWatcherType=none",
        "--server.runOnSave=false",
        "--browser.gatherUsageStats=false",
        "--client.toolbarMode=minimal",
        "--theme.base=light",
    ]
    sys.exit(stcli.main())


# --------------------------------------------------------------------------
# Fensterprozess
# --------------------------------------------------------------------------

LOADING_HTML = """
<html lang="de"><body style="font-family:Segoe UI,sans-serif;display:flex;height:100vh;
margin:0;align-items:center;justify-content:center;color:#444;background:#fff">
<div style="text-align:center">
  <div style="font-size:42px">🔎</div>
  <h2 style="font-weight:600;margin:.4em 0">Financial Forensics Dashboard</h2>
  <p>Wird gestartet …</p>
</div></body></html>
"""

ERROR_HTML = """
<html lang="de"><body style="font-family:Segoe UI,sans-serif;padding:40px;color:#444">
<h2>Das Dashboard konnte nicht gestartet werden</h2>
<p>{reason}</p>
<p>Details in der Logdatei:<br><code>{log}</code></p>
</body></html>
"""


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _port_open(port: int) -> bool:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
        return True
    except OSError:
        return False


def run_gui() -> None:
    import webview

    port = _free_port()
    me = [sys.executable] if FROZEN else [sys.executable, str(Path(__file__).resolve())]
    proc = subprocess.Popen(
        me + ["--server", str(port), str(os.getpid())],
        creationflags=subprocess.CREATE_NO_WINDOW,
    )

    window = webview.create_window(
        APP_TITLE, html=LOADING_HTML, width=1440, height=920, min_size=(1000, 680))

    def wait_and_load() -> None:
        deadline = time.time() + 120
        while time.time() < deadline:
            if proc.poll() is not None:
                window.load_html(ERROR_HTML.format(
                    reason="Der Serverprozess wurde unerwartet beendet.",
                    log=LOG_DIR / "server.log"))
                return
            if _port_open(port):
                window.load_url(f"http://127.0.0.1:{port}")
                return
            time.sleep(0.3)
        window.load_html(ERROR_HTML.format(
            reason="Der Server hat innerhalb von 2 Minuten nicht geantwortet.", log=LOG_DIR / "server.log"))

    try:
        webview.start(wait_and_load)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def main() -> None:
    multiprocessing.freeze_support()
    if len(sys.argv) >= 4 and sys.argv[1] == "--server":
        run_server(int(sys.argv[2]), int(sys.argv[3]))
    else:
        run_gui()


if __name__ == "__main__":
    main()
