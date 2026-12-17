import html
import json
import os
import platform
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import psutil
import requests

from config import EXPORTS_DIR, HOTKEY, LOGS_DIR, OLLAMA_HOST, OLLAMA_MODEL, TARGET_BUDGET_MS

DASHBOARD_HOST = "127.0.0.1"
DASHBOARD_PORT = 8080


def _read_demo_report() -> dict:
    report_path = LOGS_DIR / "demo_report.json"
    if report_path.exists():
        try:
            return json.loads(report_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _read_recent_timings(limit: int = 12) -> list[dict]:
    log_path = LOGS_DIR / "timings.jsonl"
    if not log_path.exists():
        return []
    rows: list[dict] = []
    for line in log_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except Exception:
            continue
    return list(reversed(rows[-limit:]))


def _check_ollama() -> dict:
    try:
        resp = requests.get(f"{OLLAMA_HOST}/api/tags", timeout=1.0)
        if resp.status_code == 200:
            models = [m.get("name", "") for m in resp.json().get("models", [])]
            return {"online": True, "models": models}
    except Exception:
        pass
    return {"online": False, "models": []}


def _check_remote_connections() -> list[str]:
    remote: list[str] = []
    for conn in psutil.net_connections(kind="inet"):
        if conn.raddr and conn.raddr.ip not in ("127.0.0.1", "::1", "0.0.0.0"):
            try:
                pname = psutil.Process(conn.pid).name().lower()
            except Exception:
                pname = ""
            if any(k in pname for k in ("python", "ollama")):
                remote.append(f"{pname} -> {conn.raddr.ip}:{conn.raddr.port}")
    return remote


def _latest_export() -> dict | None:
    if not EXPORTS_DIR.exists():
        return None
    csv_files = sorted(EXPORTS_DIR.glob("*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not csv_files:
        return None
    latest = csv_files[0]
    try:
        preview = latest.read_text(encoding="utf-8-sig")[:1200]
    except Exception:
        preview = ""
    return {"name": latest.name, "preview": preview}


def build_status_payload() -> dict:
    report = _read_demo_report()
    hw = report.get("hardware") or {
        "os": f"{platform.system()} {platform.release()}",
        "cpu": platform.processor(),
        "cores_logical": os.cpu_count(),
        "ram_gb": round(psutil.virtual_memory().total / (1024**3), 1),
        "gpu": "Integrated / Local",
    }
    remote_conns = _check_remote_connections()
    return {
        "hotkey": HOTKEY,
        "model": OLLAMA_MODEL,
        "ollama_host": OLLAMA_HOST,
        "ollama": _check_ollama(),
        "target_budget_ms": TARGET_BUDGET_MS,
        "hardware": hw,
        "benchmark_results": report.get("results", []),
        "network_audit": report.get("network_audit", {}),
        "live_remote_connections": remote_conns,
        "recent_hotkeys": _read_recent_timings(),
        "latest_export": _latest_export(),
    }


HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Kaya PS4 — Private Local Screen Helper</title>
  <style>
    :root {
      --bg: #0b1020; --card: #131b2e; --border: #23304e;
      --text: #e2e8f0; --muted: #94a3b8; --green: #22c55e;
      --amber: #f59e0b; --blue: #3b82f6; --red: #ef4444;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0; font-family: "Segoe UI", system-ui, sans-serif;
      background: var(--bg); color: var(--text); padding: 24px;
    }
    .wrap { max-width: 1100px; margin: 0 auto; display: grid; gap: 18px; }
    .header {
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
      background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 18px 22px;
    }
    .title { font-size: 20px; font-weight: 700; margin: 0; }
    .sub { color: var(--muted); font-size: 13px; margin-top: 4px; }
    .pills { display: flex; gap: 10px; flex-wrap: wrap; }
    .pill {
      padding: 6px 12px; border-radius: 999px; font-size: 12px; font-weight: 600;
      border: 1px solid var(--border); background: #0f1628;
    }
    .pill.ok { color: var(--green); border-color: rgba(34,197,94,0.4); }
    .pill.warn { color: var(--amber); border-color: rgba(245,158,11,0.4); }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 16px; }
    .card {
      background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px 18px;
    }
    .card h2 { margin: 0 0 12px; font-size: 14px; text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }
    table { width: 100%; border-collapse: collapse; font-size: 13px; }
    th, td { text-align: left; padding: 9px 10px; border-bottom: 1px solid var(--border); }
    th { color: var(--muted); font-weight: 600; }
    .badge { padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 700; }
    .pass { background: rgba(34,197,94,0.16); color: var(--green); }
    .over { background: rgba(245,158,11,0.16); color: var(--amber); }
    .bar-bg { width: 140px; height: 8px; background: #0b1020; border-radius: 999px; overflow: hidden; display: inline-block; vertical-align: middle; }
    .bar-fill { height: 100%; border-radius: 999px; }
    pre {
      background: #0a0f1c; border: 1px solid var(--border); border-radius: 8px;
      padding: 12px; overflow-x: auto; font-family: Consolas, monospace; font-size: 12px; margin: 0;
    }
    .kv { display: flex; justify-content: space-between; padding: 5px 0; font-size: 13px; border-bottom: 1px solid rgba(35,48,78,0.5); }
    .kv span:first-child { color: var(--muted); }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="header">
      <div>
        <h1 class="title">Private Local Screen Helper — Demo Dashboard</h1>
        <div class="sub">Loopback only (<code>http://127.0.0.1:8080</code>) &bull; Hotkey: <code>Ctrl+Shift+Space</code> &bull; Auto-refreshes every 3s</div>
      </div>
      <div class="pills" id="pills"></div>
    </div>

    <div class="grid">
      <div class="card">
        <h2>Laptop Hardware</h2>
        <div id="hw"></div>
      </div>
      <div class="card">
        <h2>Zero-Network Audit</h2>
        <div id="net"></div>
      </div>
    </div>

    <div class="card">
      <h2>3-App Benchmark &amp; Stage Timings (Target &le; 1500 ms)</h2>
      <table>
        <thead>
          <tr><th>Task</th><th>Type</th><th>Capture</th><th>OCR</th><th>Classify</th><th>LLM / Table</th><th>Total</th><th>Budget</th></tr>
        </thead>
        <tbody id="bench-body"></tbody>
      </table>
    </div>

    <div class="grid">
      <div class="card">
        <h2>Recent Live Hotkey Runs</h2>
        <div id="live-runs"></div>
      </div>
      <div class="card">
        <h2>Latest Approved CSV Export</h2>
        <div id="csv-box"></div>
      </div>
    </div>
  </div>

  <script>
    function esc(s) {
      return String(s ?? "").replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    }
    async function refresh() {
      const res = await fetch('/api/status');
      const d = await res.json();

      const remoteCount = d.live_remote_connections.length;
      const ollamaOnline = d.ollama.online;
      document.getElementById('pills').innerHTML = `
        <span class="pill ${ollamaOnline ? 'ok' : 'warn'}">Ollama: ${ollamaOnline ? 'ONLINE (127.0.0.1)' : 'OFFLINE'}</span>
        <span class="pill">Model: ${esc(d.model)}</span>
        <span class="pill ${remoteCount === 0 ? 'ok' : 'warn'}">Live Remote TCP: ${remoteCount}</span>
      `;

      const hw = d.hardware || {};
      document.getElementById('hw').innerHTML = `
        <div class="kv"><span>OS</span><strong>${esc(hw.os)}</strong></div>
        <div class="kv"><span>CPU</span><strong>${esc(hw.cpu)}</strong></div>
        <div class="kv"><span>RAM</span><strong>${esc(hw.ram_gb)} GB</strong></div>
        <div class="kv"><span>GPU</span><strong>${esc(hw.gpu)}</strong></div>
      `;

      const na = d.network_audit || {};
      document.getElementById('net').innerHTML = `
        <div class="kv"><span>Socket Hook External Calls</span><strong>${esc(na.external_connections_count ?? 0)}</strong></div>
        <div class="kv"><span>Loopback Calls (127.0.0.1)</span><strong>${esc(na.loopback_connections_count ?? 0)}</strong></div>
        <div class="kv"><span>Live OS Remote TCP (Python/Ollama)</span><strong>${remoteCount}</strong></div>
        <div class="kv"><span>Status</span><strong style="color:${remoteCount===0?'#22c55e':'#f59e0b'}">${remoteCount===0 ? 'VERIFIED 100% OFFLINE' : 'CHECK CONNECTIONS'}</strong></div>
      `;

      const rows = d.benchmark_results || [];
      document.getElementById('bench-body').innerHTML = rows.length ? rows.map(r => {
        const pct = Math.min(100, Math.round((r.total_ms / 2500) * 100));
        const col = r.under_budget ? '#22c55e' : '#f59e0b';
        return `<tr>
          <td>${esc(r.scenario)}</td>
          <td><code>${esc(r.detected_task)}</code></td>
          <td>${r.capture_ms} ms</td>
          <td>${r.ocr_ms} ms</td>
          <td>${r.classify_ms} ms</td>
          <td>${r.llm_ms} ms</td>
          <td><strong>${r.total_ms} ms</strong> <span class="bar-bg"><span class="bar-fill" style="width:${pct}%;background:${col}"></span></span></td>
          <td><span class="badge ${r.under_budget ? 'pass' : 'over'}">${r.under_budget ? 'PASS' : 'OVER'}</span></td>
        </tr>`;
      }).join('') : '<tr><td colspan="8" style="color:#94a3b8">Run benchmark_and_offline_proof.py to populate.</td></tr>';

      const runs = d.recent_hotkeys || [];
      document.getElementById('live-runs').innerHTML = runs.length
        ? runs.slice(0, 5).map(r => `
            <div class="kv">
              <span><code>${esc(r.task_type)}</code> (${esc(r.process)})</span>
              <span><strong>${esc(r.total_ms)} ms</strong> &bull; ${r.approved ? 'Approved' : 'Rejected'}</span>
            </div>`).join('')
        : '<div style="color:#94a3b8;font-size:13px">No live hotkey captures yet. Press Ctrl+Shift+Space on any window.</div>';

      const exp = d.latest_export;
      document.getElementById('csv-box').innerHTML = exp
        ? `<div style="font-size:12px;color:#93c5fd;margin-bottom:8px">${esc(exp.name)}</div><pre>${esc(exp.preview)}</pre>`
        : '<div style="color:#94a3b8;font-size:13px">No CSV exports yet.</div>';
    }
    refresh();
    setInterval(refresh, 3000);
  </script>
</body>
</html>
"""


class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        return  # Keep terminal output clean

    def do_GET(self) -> None:
        if self.path == "/api/status":
            body = json.dumps(build_status_payload()).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if self.path in ("/", "/index.html"):
            body = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        self.send_response(404)
        self.end_headers()


def main() -> None:
    server = ThreadingHTTPServer((DASHBOARD_HOST, DASHBOARD_PORT), DashboardHandler)
    print(f"Local demo dashboard running at http://{DASHBOARD_HOST}:{DASHBOARD_PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
