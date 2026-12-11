# Portable Windows Local LLM Manager (`llama.cpp` Router + System Tray)

**English** | [简体中文](./README.zh-CN.md)

A lightweight, **100% self-contained Windows starter template** for downloading, evaluating, hot-switching, and serving open-source GGUF LLMs (including massive 35B MoE + Multimodal Vision models) on consumer PCs — **zero C-drive bloat, zero installer pollution, and a 17 KB Defender-clean native system tray switch**.

![3-Tier Hybrid Offload Architecture](./docs/images/01-three-tier-architecture.jpg)

---

## Why This Template?

- **True Portable Design (Zero C-Drive Bloat)**: Engine (`runtime/llama.cpp`), weights (`models/`), Python `.venv`, Hugging Face cache, and logs stay strictly inside this project folder. Put it on any fast NVMe SSD (`D:\`, external SSD, etc.).
- **Windows Out-of-the-Box (`start.bat`)**: Double-click `start.bat` on a fresh Windows 10/11 PC — it automatically detects your GPU/CUDA version, downloads the matching portable `llama.cpp` release, creates `.venv`, compiles the native tray controller via Windows's built-in `csc.exe`, and launches into the system tray.
- **17 KB Native `.NET` System Tray Switch (`ModelTray.exe`)**:
  - Compiled locally with Microsoft's built-in C# compiler (`csc.exe`) — **no PyInstaller self-extractor, no console window, no antivirus false positives**.
  - One-click **Start**, **Unload Model (free 20+ GB RAM while keeping Web UI online)**, **Stop Service (free 100% VRAM/RAM)**, and **instant English / 中文 toggle**.
- **Web UI Multi-Model Hot-Switching (`Router Mode`)**: Switch between multiple registered GGUF models directly from the built-in `http://127.0.0.1:8081` dropdown (`--models-max 1` automatically unloads the previous model before loading the next so 8 GB VRAM / 32 GB RAM never OOMs).
- **3-Tier MoE Hybrid Offload Ready**: Pre-tuned `--cpu-moe` + `override-tensor` profiles let an **8 GB VRAM GPU + 32 GB DDR5 RAM + NVMe SSD** run **Qwen4-35B-A3B (4-bit + Vision)** at **~28–31 tok/s** while keeping ~1.8 GB VRAM free.
- **Native Multi-Protocol API**: Built-in Web UI + OpenAI (`/v1/chat/completions`) + Anthropic (`/v1/messages` for **Claude Code** offline use) out of the box.

![Why MoE-Aware Offload Is 3x Faster on 8GB VRAM](./docs/images/02-moe-vs-layer-offload.jpg)

---

## Quick Start (Windows 10 / 11)

### Prerequisites
- **Windows 10 / 11 (x64)**
- **Python 3.10+** on `PATH` *(install in one command if missing: `winget install Python.Python.3.12`)*
- *(Recommended)* NVIDIA GPU with up-to-date Game Ready / Studio driver (falls back automatically to Vulkan / CPU if no NVIDIA GPU is present).

### Step 1 — Clone & Double-Click `start.bat`

```powershell
git clone https://github.com/sannyii/win-local-llm-tray.git
cd win-local-llm-tray
.\start.bat
```

On first run, `start.bat` automatically:
1. Creates `.venv` and installs `huggingface_hub` & `requests`;
2. Detects your GPU/CUDA version and downloads portable `llama.cpp` into `runtime\llama.cpp\`;
3. Compiles `ModelTray.exe` (~17 KB) using Windows's built-in `.NET` C# compiler and starts the tray icon.

### Step 2 — Check Hardware Fit & Download a Model

```powershell
# 1. Inspect detected CPU, RAM, GPU VRAM, and free disk space
.\manage.bat hardware

# 2. Check whether a registered (or custom) model fits your PC
.\manage.bat check qwen4-35b-a3b
.\manage.bat check --name "Any-14B-Q4" --core-gb 9.0

# 3. Download model weights (resumable; uses Hugging Face by default)
.\manage.bat download qwen4-35b-a3b --source hf

# Fast domestic CDN alternative for users in Mainland China (ModelScope / HF-Mirror):
.\manage.bat download qwen4-35b-a3b --source modelscope
```

### Step 3 — Start & Chat!

Double-click **`start.bat`** (or **`ModelTray.exe`**, or right-click the tray icon → **`▶ Start Model Service`**):
- **Built-in Chat Web UI (with Vision drag-and-drop)**: `http://127.0.0.1:8081`
- **OpenAI-Compatible Base URL**: `http://127.0.0.1:8081/v1` (API Key: any non-empty string, e.g. `sk-local`)
- **Anthropic-Compatible Base URL (Claude Code)**: `http://127.0.0.1:8081`

---

## System Tray Controller (`ModelTray.exe`)

| Tray Icon | Meaning | Double-Click Action |
| :--- | :--- | :--- |
| ⚪ **Gray Dot** | **Stopped** — `llama-server` exited, 100% VRAM & RAM freed | Starts the Router service |
| 🔵 **Blue Dot** | **Router Standby** — Web UI is online (~0.2 GB RAM, 0 GB model VRAM); loads model on first message | Opens `http://127.0.0.1:8081` |
| 🟢 **Green Dot** | **Model Running** — Active model loaded in VRAM/RAM (hover icon to see which model) | Opens `http://127.0.0.1:8081` |

**Right-Click Menu:**
- `▶ Start Model Service` — Silently launches multi-model router in the background
- `💤 Unload Model (Free RAM, Keep Web UI)` — Evicts heavy weights back to 🔵 Standby without dropping the Web UI
- `■ Stop Service (Free All VRAM/RAM)` — Terminates `llama-server` completely
- `🌐 Open Chat Web UI (127.0.0.1:8081)`
- `📂 Open Project Folder`
- `🌍 语言: 切换到中文` / `🌍 Language: Switch to English` — **Instant live UI language toggle** (shared with `manage.bat`)
- `✕ Exit Tray & Stop Service`

> **Tip**: Create a desktop shortcut to `ModelTray.exe` (append `--autostart` to the shortcut target if you want launching the tray app to also auto-start the router service).

---

## Language Switching (English ↔ 简体中文)

English is the default language out of the box. Switch anytime in either place (both share `.local-settings.json`):

1. **From System Tray**: Right-click the tray icon → click **`🌍 语言: 切换到中文`** (click again to switch back to English).
2. **From Terminal**:
   ```powershell
   .\manage.bat lang zh   # Switch CLI + Tray to Simplified Chinese
   .\manage.bat lang en   # Switch CLI + Tray back to English
   ```

---

## Registering & Managing Any GGUF Model

All models live in [`models.json`](./models.json). You can edit `models.json` directly or use `manage.bat add`:

```powershell
# Example 1: Add a dense 8B GGUF model
.\manage.bat add qwen3-8b `
  --repo-id unsloth/Qwen3-8B-GGUF `
  --files Qwen3-8B-UD-Q4_K_XL.gguf `
  --alias Qwen3-Instruct-8B `
  --core-gb 5.1

# Example 2: Add an MoE + Vision model with CPU expert offload
.\manage.bat add my-moe-model `
  --repo-id <org>/<repo>-GGUF `
  --files <main-weights>.gguf `
  --mmproj <mmproj-BF16>.gguf `
  --alias MyMoE-Variant-35B-A3B `
  --core-gb 19.0 --mmproj-gb 0.84 --moe

# Check fit -> Download -> List -> Run
.\manage.bat check qwen3-8b
.\manage.bat download qwen3-8b --source hf
.\manage.bat list
```

> **Naming Tip for `llama-server` Web UI Dropdown**: Place variant labels **before** the parameter size in `--alias` (e.g. `Qwen4-Official-35B-A3B` and `Qwen4-Cyber-35B-A3B`) so the Web UI badge parser displays distinct names cleanly.

---

## Connecting External Clients & Coding Agents

### 1. OpenAI Python SDK / Cursor / Cherry Studio / Open WebUI
- **Base URL**: `http://127.0.0.1:8081/v1`
- **API Key**: `sk-local` (any non-empty string)
- **Model Name**: Use the `alias` shown in `.\manage.bat list` (e.g. `Qwen4-Official-35B-A3B` or `Qwen4-Cyber-35B-A3B`)

### 2. Claude Code CLI (100% Local & Offline via Native `/v1/messages`)
`llama-server` natively implements the Anthropic Messages API. Point `~/.claude/settings.json` to `http://127.0.0.1:8081` and switch active models anytime with:
```powershell
.\switch-claude-model.ps1 official
.\switch-claude-model.ps1 cyber
```

### 3. Built-in Benchmark & Vision Smoke Test
```powershell
.\.venv\Scripts\python.exe scripts\test-server.py --model Qwen4-Official-35B-A3B
```

---

## Project Structure

```text
.
├── start.bat                  # One-click Windows bootstrap & launcher (double-click!)
├── manage.bat                 # Convenience CLI wrapper around .venv + manage.py
├── manage.py                  # Core hardware checker, downloader, registry & router CLI (EN/ZH)
├── models.json                # Declarative model registry & hardware-tuned server flags
├── tray/
│   ├── ModelTray.cs           # Single-file WinForms NotifyIcon tray app (EN/ZH live toggle)
│   └── build.ps1              # Compiles ModelTray.exe (~17 KB) via built-in Windows csc.exe
├── scripts/
│   ├── bootstrap.ps1          # Auto-installs .venv, portable llama.cpp (CUDA/Vulkan/CPU), & tray
│   └── test-server.py         # Text + multimodal vision benchmark script
├── start-router.ps1           # Launch multi-model router directly in terminal
├── start-qwen4.ps1            # Launch single default model in terminal
├── switch-claude-model.ps1    # Helper to switch local model in ~/.claude/settings.json
├── docs/                      # Architecture diagrams & deep-dive deployment case studies
├── runtime/                   # [gitignored] Auto-installed portable llama.cpp binaries
├── models/                    # [gitignored] Downloaded GGUF weights & local HF cache
└── logs/                      # [gitignored] Server runtime logs
```

### Deep-Dive Case Studies (中文实战文章)
- [Running Qwen4-35B-A3B (+ Vision) at 28.6 tok/s on 8GB VRAM + 32GB DDR5 & Understanding `mmap` Memory](./docs/8g-vram-run-qwen4-35b-a3b-guide.md)
- [Connecting Local Open-Source LLMs to Claude Code / Codex CLI Offline (15x Prompt Speedup Guide)](./docs/claude-code-local-offline-guide.md)

---

## License

Released under the [MIT License](./LICENSE).
