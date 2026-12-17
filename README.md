# Kaya Hackathon (PS4) — Private Local Screen Helper

A 100% offline, privacy-first AI screen assistant for Windows 10/11. Press one global shortcut (**`Ctrl+Shift+Space`**) on any active window to capture what you are doing, extract text locally, classify the task, generate a useful action using a local LLM (`qwen2.5:0.5b` via Ollama), and show an **Approve / Reject** gate before running any command or writing any file.

- **Zero Cloud / Zero Network:** Everything runs locally (`winocr` + `127.0.0.1:11434` Ollama). Works with Wi-Fi turned off / Airplane Mode enabled.
- **Human-in-the-Loop Safety:** No terminal command runs and no file is created unless you explicitly click **Approve** (`Ctrl+Enter`). Pressing **`Esc`** or closing the popup rejects safely.

---

## How It Works (Pipeline)

```text
Ctrl+Shift+Space
  -> capture.py     (Win32 active window title/process + DPI-aware mss screenshot)
  -> ocr.py         (Offline WinRT OCR via winocr, or RapidOCR ONNX fallback)
  -> classifier.py  (Rule-based router: terminal_error | pdf_table | reply_draft)
  -> llm.py         (Local Ollama 127.0.0.1:11434 + 2D bounding-box CSV parser)
  -> popup.py       (Always-on-top Tkinter Approve / Reject gate with timing breakdown)
  -> actions.py     (Runs ONLY on Approve: PowerShell exec, CSV export, or clipboard)
```

---

## Project Structure (1 File = 1 Stage)

| File | Stage / Responsibility |
|---|---|
| `config.py` | Hotkey (`Ctrl+Shift+Space`), OCR backend/resolution cap, Ollama host/model, `1500 ms` budget |
| `capture.py` | `WindowCapturer` — Win32 (`ctypes` + `psutil`) metadata & `mss` pixel capture |
| `ocr.py` | `OcrEngine` — Offline Windows WinRT OCR (`winocr`) + `rapidocr-onnxruntime` fallback |
| `classifier.py` | `classify_screen` — Deterministic rule-based task classifier (`< 5 ms`) |
| `llm.py` | `LocalLlmClient` (enforces loopback `127.0.0.1`/`localhost`) + `boxes_to_csv` table extractor |
| `popup.py` | `show_approval_popup` — Editable Tkinter Approve (`Ctrl+Enter`) / Reject (`Esc`) overlay |
| `actions.py` | `execute_approved_action` — Executes approved PowerShell command, saves CSV, or copies reply |
| `main.py` | Global hotkey daemon (`pynput`), pipeline runner, and `logs/timings.jsonl` logger |
| `dashboard.py` | Local demo dashboard on `http://127.0.0.1:8080` showing live runs, hardware & offline audit |
| `start_ollama_offline.ps1` | Starts Ollama strictly offline (`OLLAMA_NO_CLOUD=1`) and CPU-tuned (`OLLAMA_VULKAN=0`) |
| `benchmark_and_offline_proof.py` | Runs 3-app timing benchmark + socket-hook & OS TCP connection offline proof |
| `test_pipeline.py` | Unit tests for loopback enforcement, classifier routing, CSV extraction, and safety guards |

---

## Setup on a New Windows 10/11 Laptop

> **OS Note:** The current implementation targets **Windows 10/11** (`ctypes.windll` in `capture.py`, `winocr` in `ocr.py`, `clip.exe`/`powershell` in `actions.py`).

### 1. Prerequisites
- **Python 3.10–3.12** (standard installer with `pip` and `tcl/tk` enabled)
- **Ollama** installed from https://ollama.com (or via `winget install Ollama.Ollama`)

### 2. Clone & Install Python Dependencies
```powershell
git clone https://github.com/tanmay7-gif/KAYA_CUTIES.git
cd KAYA_CUTIES
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Pull the Local Model (One-Time Online Step)
```powershell
ollama pull qwen2.5:0.5b
```
*(After this completes, you can disconnect from the internet completely.)*

---

## How to Run (3 Terminals)

> **Important:** If the Ollama desktop/tray app is already running, quit it from the Windows system tray before running `start_ollama_offline.ps1` so port `11434` is free and `OLLAMA_NO_CLOUD=1` is active.

**Terminal 1 — Start Offline Ollama Server:**
```powershell
cd KAYA_CUTIES
.\start_ollama_offline.ps1
```
Wait until you see `Listening on 127.0.0.1:11434` and GPU/CPU discovery completes (`~15–20 s` on first start).

**Terminal 2 — Start the Screen Helper (`Ctrl+Shift+Space`):**
```powershell
cd KAYA_CUTIES
.\.venv\Scripts\Activate.ps1
python main.py
```
Wait until you see `Ready in ...s (Ollama 'qwen2.5:0.5b' warmed in ... ms).`

**Terminal 3 *(Optional)* — Start the Local Demo Dashboard:**
```powershell
cd KAYA_CUTIES
.\.venv\Scripts\Activate.ps1
python dashboard.py
```
Open **http://127.0.0.1:8080** in your browser. It auto-refreshes every 3 seconds with live hotkey captures, hardware stats, 3-app benchmark timings, CSV exports, and live remote TCP connection counts.

---

## Demo Walkthrough: 3 Tasks Across 3 Apps

Switch to each window and press **`Ctrl+Shift+Space`**:

### 1. Terminal Error Fix (`terminal_error`)
- **App:** Windows Terminal, PowerShell, Command Prompt, or VS Code.
- **Setup:** Trigger a visible error, e.g.:
  ```powershell
  python -c "import pandas"
  ```
- **Action:** Press `Ctrl+Shift+Space`. The popup suggests the fix command (e.g. `pip install pandas`).
- **Approve (`Ctrl+Enter`)** executes it in PowerShell and copies it to the clipboard; **Reject (`Esc`)** cancels safely.

### 2. PDF Table -> CSV (`pdf_table`)
- **App:** Adobe Acrobat, Microsoft Edge, Chrome, or SumatraPDF with a `.pdf` open showing a visible multi-column table.
- **Action:** Press `Ctrl+Shift+Space`. `boxes_to_csv` reconstructs the rows and columns directly from 2D OCR bounding boxes (`~1 ms`, zero number hallucinations).
- **Approve (`Ctrl+Enter`)** saves a timestamped CSV file inside `exports\` and copies the table to your clipboard so you can paste straight into Excel (`Ctrl+V`).

### 3. Reply Draft (`reply_draft`)
- **App:** Microsoft Teams, WhatsApp, Outlook, Slack, Discord, or Gmail in your browser showing an incoming message.
- **Action:** Press `Ctrl+Shift+Space`. The popup drafts a concise 1-sentence reply (editable before approving).
- **Approve (`Ctrl+Enter`)** copies the reply to your clipboard so you can paste (`Ctrl+V`) and send manually.

---

## Proving Zero Network Traffic & Measuring Latency

### Run the Automated Benchmark + Socket Audit
```powershell
.\.venv\Scripts\Activate.ps1
python benchmark_and_offline_proof.py
```
This script:
1. Installs a runtime hook on `socket.socket.connect` that blocks and fails on any non-loopback IP.
2. Runs all 3 app scenarios end-to-end.
3. Scans active OS TCP connections (`psutil.net_connections`) for `python` and `ollama` processes.
4. Writes `logs/demo_report.md` and `logs/demo_report.json`.

### Live OS Network Check (PowerShell)
Run this during the demo to confirm `0` external connections from Python or Ollama (expected output: empty):
```powershell
Get-NetTCPConnection | Where-Object { $_.State -eq 'Established' -and $_.RemoteAddress -notin '127.0.0.1','::1' } | Where-Object { (Get-Process -Id $_.OwningProcess).ProcessName -match 'python|ollama' }
```

### Run Unit Tests
```powershell
.\.venv\Scripts\python.exe test_pipeline.py -v
```

---

## Verified Benchmark Results (Reference Laptop)
Tested on **Windows 11**, **Intel Core i5-8365U @ 1.60GHz (8 logical cores)**, **7.7 GB RAM**, **Intel UHD Graphics 620** (CPU-only):

| Task | Capture | OCR | Classify | LLM / Table | Total | `<= 1500 ms`? |
|---|---:|---:|---:|---:|---:|:---:|
| 1. Terminal Error Fix (`pip install pandas`) | `12.0 ms` | `190.6 ms` | `4.17 ms` | `1113.7 ms` | **1320.6 ms** | **PASS** |
| 2. PDF Table -> CSV | `12.0 ms` | `224.1 ms` | `0.92 ms` | `1.0 ms` | **238.0 ms** | **PASS** |
| 3. Reply Draft | `12.0 ms` | `149.2 ms` | `0.72 ms` | `1855.6 ms` | **2017.6 ms** | **OVER** |

- **Zero-Network Proof:** `0` external socket connections, `3` loopback (`127.0.0.1`) connections, `0` remote OS TCP connections (`VERIFIED 100% OFFLINE`).
- **Note on Dedicated GPUs:** On a laptop with an NVIDIA GPU or Apple Silicon, you can remove `$env:OLLAMA_VULKAN = "0"` in `start_ollama_offline.ps1` and optionally upgrade `OLLAMA_MODEL` in `config.py` (e.g. `qwen2.5:1.5b` or `3b`) while staying well under `1.5 s`.

---

## Troubleshooting
- **`ERROR: Ollama is not running on http://127.0.0.1:11434`:** Start `.\start_ollama_offline.ps1` first and wait ~15–20 seconds for Ollama's device discovery to finish before launching `python main.py`.
- **Port `11434` already in use:** Quit the Ollama icon in the Windows system tray, then run `.\start_ollama_offline.ps1`.
- **`winocr` fails (missing Windows language pack):** Open `config.py` and set `OCR_BACKEND = "rapidocr"` to use the bundled ONNX OCR engine instead.
- **Maximized window or partial OCR misses:** Zoom in slightly on small PDF tables so font strokes stay sharp (`OCR_MAX_SIDE` in `config.py` is set to `1440`).
