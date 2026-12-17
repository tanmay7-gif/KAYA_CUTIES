# Kaya Hackathon Demo Report — Private Local Screen Helper

## Laptop Hardware
- **OS:** Windows 11 (10.0.26300)
- **CPU:** Intel(R) Core(TM) i5-8365U CPU @ 1.60GHz (8 logical cores)
- **RAM:** 7.7 GB
- **GPU:** Intel(R) UHD Graphics 620
- **Local LLM:** `qwen2.5:0.5b` via Ollama (`http://127.0.0.1:11434`)

## Task Timing Report (3 Apps)
| Task | Detected Type | Capture (ms) | OCR (ms) | Classify (ms) | LLM (ms) | Total (ms) | <= 1500 ms? |
|---|---|---:|---:|---:|---:|---:|:---:|
| 1. Terminal Error Fix | `terminal_error` | 12.0 | 190.6 | 4.17 | 1113.7 | **1320.6** | PASS |
| 2. PDF Table -> CSV | `pdf_table` | 12.0 | 224.1 | 0.92 | 1.0 | **238.0** | PASS |
| 3. Reply Draft | `reply_draft` | 12.0 | 149.2 | 0.72 | 1855.6 | **2017.6** | OVER |

## Zero-Network Proof
- **Socket hook external connections:** `0`
- **Loopback connections (`127.0.0.1` only):** `3`
- **OS TCP connections (`python` / `ollama` remote):** `0`
- **Status:** `VERIFIED 100% OFFLINE`

## Sample Outputs
### 1. Terminal Error Fix
- **Action:** Copied command to clipboard (dry-run mode).
```text
pip install pandas
```
### 2. PDF Table -> CSV
- **Action:** Saved CSV to q3_revenue_report_20261217_130033.csv and copied table to clipboard.
```text
Quarter,Region,Revenue,Growth
QI 2026,North,"$142,000",
Q2 2026,Europe,"$198,500",+ 18%
Q3 2026,APAC,"$231,400",+24%
Q4 2026,LATAM,"$115,200",
```
### 3. Reply Draft
- **Action:** Copied approved draft to clipboard (press Ctrl+V to paste).
```text
4:30 PM works! I will send the slides shortly.
```