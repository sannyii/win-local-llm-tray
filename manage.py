#!/usr/bin/env python3
"""Portable Windows Local LLM Manager & Router Controller (llama.cpp).

English by default; switch anytime with `manage lang zh` / `manage lang en` or `--lang zh`.

Commands:
  hardware              Inspect local CPU, RAM, GPU, VRAM, and disk specs
  check [model_id]      Evaluate whether a registered model (or custom size) fits this PC
  list                  List registered models and local download status
  download <model_id>   Download model weights (Hugging Face / ModelScope / HF-Mirror, resumable)
  router                Start multi-model Router Mode server (hot-switch models in Web UI / API)
  run <model_id>        Start llama-server for a single model
  add                   Register a new GGUF model in models.json
  remove <model_id>     Delete local downloaded files for a model (optionally unregister)
  lang [en|zh]          Get or set UI/CLI language (shared with ModelTray.exe)
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8")
        except Exception:
            pass

ROOT = Path(__file__).resolve().parent
REGISTRY_PATH = ROOT / "models.json"
SETTINGS_PATH = ROOT / ".local-settings.json"

I18N: dict[str, dict[str, str]] = {
    "en": {
        "hw_header": "=== Local Hardware Specs ===",
        "hw_cpu": "CPU  : {name} ({cores} cores / {threads} threads)",
        "hw_ram": "RAM  : Total {total} GiB | Free {free} GiB",
        "hw_gpu": "GPU{idx} : {name} | VRAM {total} GiB (Free {free} GiB, Used {used} GiB) | Driver {driver}",
        "hw_no_gpu": "GPU  : No NVIDIA GPU detected (nvidia-smi unavailable; CPU/Vulkan fallback applies)",
        "hw_disk": "Disk : {drive} Free {free} GiB / Total {total} GiB",
        "fit_header": "=== Hardware Compatibility Check: {name} ===",
        "fit_size": "Model Footprint : Core {core:.2f} GiB",
        "fit_engram": " + Engram/PLE {gb:.2f} GiB (SSD/mmap)",
        "fit_mmproj": " + Vision mmproj {gb:.2f} GiB",
        "fit_res": "System Resources: VRAM {vt} GiB (Free {vf} GiB) | RAM {rt} GiB (Free {rf} GiB) | Disk Free {df} GiB",
        "fit_no_disk": "Verdict: [NOT SUITABLE - Insufficient Disk] Needs >= {need} GiB, only {free} GiB free.",
        "fit_full_gpu": "Verdict: [EXCELLENT - Full GPU Offload] Entire model + KV cache fits in VRAM for maximum speed.",
        "fit_moe_hybrid": (
            "Verdict: [RECOMMENDED - Hybrid GPU + RAM Offload (MoE Advantage)] "
            "Single GPU VRAM cannot hold all weights, but MoE activates only a fraction of parameters per token. "
            "Attention & KV cache stay in GPU VRAM while routed experts run from system RAM{engram_note} smoothly."
        ),
        "fit_engram_note": " and Engram offloads via NVMe SSD mmap",
        "fit_dense_hybrid": (
            "Verdict: [MARGINAL - Dense CPU/GPU Split] "
            "Model exceeds VRAM so layers must spill to system RAM, reducing speed significantly. "
            "Consider a smaller model or lower quantization (e.g. IQ4_XS / Q4_K_M)."
        ),
        "fit_close_apps": (
            "Tip: Current free VRAM+RAM ({avail:.1f} GiB) is below core weight size ({core:.1f} GiB). "
            "Close heavy browser tabs or apps before loading."
        ),
        "fit_oom": (
            "Verdict: [NOT SUITABLE - Insufficient Total Memory] Needs ~{need:.1f} GiB, "
            "usable VRAM+RAM ceiling is ~{cap:.1f} GiB. Loading will likely OOM or thrash disk."
        ),
        "list_header": "=== Registered Models ===",
        "list_ready": "READY ({gb} GiB)",
        "list_incomplete": "NOT DOWNLOADED ({present}/{total} files, {gb} GiB)",
        "list_meta": "  Repo: {repo} | Dir: {local_dir} | Alias: {alias}",
        "router_header": "=== Starting Multi-Model Router Server ===",
        "router_models": "Available Models ({n}): {ids}",
        "router_max": "Max Resident     : {n} (auto-unloads previous model on switch to protect VRAM/RAM)",
        "router_webui": "Web UI           : http://{host}:{port}",
        "router_api": "OpenAI / Claude  : http://{host}:{port}/v1",
        "router_preset": "Preset File      : {path}",
        "router_cmd": "Command          :",
        "run_header": "=== Starting Single-Model Server ===",
        "run_model": "Model      : {name}",
        "lang_current": "Current language: {lang} (en = English, zh = 简体中文)",
        "lang_updated": "Language switched to: {lang}",
    },
    "zh": {
        "hw_header": "=== 本机硬件信息 ===",
        "hw_cpu": "CPU  : {name} ({cores} 核 / {threads} 线程)",
        "hw_ram": "内存 : 总计 {total} GiB | 当前空闲 {free} GiB",
        "hw_gpu": "GPU{idx} : {name} | 显存 {total} GiB (空闲 {free} GiB, 已用 {used} GiB) | 驱动 {driver}",
        "hw_no_gpu": "GPU  : 未检测到 NVIDIA GPU (nvidia-smi 不可用)",
        "hw_disk": "磁盘 : {drive} 可用 {free} GiB / 总计 {total} GiB",
        "fit_header": "=== 硬件适配评估: {name} ===",
        "fit_size": "模型体积: 主干 {core:.2f} GiB",
        "fit_engram": " + Engram/PLE {gb:.2f} GiB (SSD/mmap)",
        "fit_mmproj": " + 视觉 mmproj {gb:.2f} GiB",
        "fit_res": "本机资源: 显存 {vt} GiB (当前空闲 {vf} GiB) | 内存 {rt} GiB (当前空闲 {rf} GiB) | 磁盘空闲 {df} GiB",
        "fit_no_disk": "结论: [不适合 - 磁盘空间不足] 需要至少 {need} GiB，当前仅 {free} GiB。",
        "fit_full_gpu": "结论: [非常适合 - 全显存运行] 模型主干 + 上下文可完整装入 GPU 显存，速度最快。",
        "fit_moe_hybrid": (
            "结论: [适合 - GPU + 内存混合卸载 (MoE 优势)] "
            "虽然单卡显存装不下完整主干，但 MoE 仅激活少量参数，"
            "可将注意力与 KV Cache 放 GPU、专家权重放内存{engram_note}，可流畅使用。"
        ),
        "fit_engram_note": "、Engram 放 NVMe SSD mmap",
        "fit_dense_hybrid": (
            "结论: [勉强可用 - 稠密模型 CPU/GPU 混合推理] "
            "显存不足以容纳全部权重，部分层需卸载到内存，稠密模型生成速度会明显下降，"
            "建议优先选择更低量化（如 IQ4_XS / Q4_K_M）或更小尺寸模型。"
        ),
        "fit_close_apps": (
            "提示: 当前空闲显存+内存约 {avail:.1f} GiB，低于主干体积 ({core:.1f} GiB)，"
            "启动前建议关闭占用较大的浏览器或后台程序。"
        ),
        "fit_oom": (
            "结论: [不适合 - 内存与显存总量不足] 主干约需 {need:.1f} GiB，"
            "本机可用显存+内存上限约 {cap:.1f} GiB，强行加载会严重卡顿或 OOM。"
        ),
        "list_header": "=== 已注册模型列表 ===",
        "list_ready": "已就绪 ({gb} GiB)",
        "list_incomplete": "未下载/未完整 ({present}/{total} 文件, {gb} GiB)",
        "list_meta": "  来源: {repo} | 目录: {local_dir} | 显示名: {alias}",
        "router_header": "=== 启动多模型路由服务 (Router Mode) ===",
        "router_models": "可切换模型 ({n}): {ids}",
        "router_max": "同时驻留上限 : {n} 个（网页/API 切换模型时自动卸载旧模型，防爆显存/内存）",
        "router_webui": "Web UI       : http://{host}:{port}",
        "router_api": "OpenAI/Claude: http://{host}:{port}/v1",
        "router_preset": "Preset 文件  : {path}",
        "router_cmd": "命令         :",
        "run_header": "=== 启动单模型推理服务 ===",
        "run_model": "模型     : {name}",
        "lang_current": "当前语言: {lang} (en = English, zh = 简体中文)",
        "lang_updated": "语言已切换为: {lang}",
    },
}


def load_settings() -> dict[str, Any]:
    if SETTINGS_PATH.exists():
        try:
            return json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_settings(data: dict[str, Any]) -> None:
    SETTINGS_PATH.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def get_lang(cli_lang: str | None = None) -> str:
    if cli_lang in ("en", "zh"):
        return cli_lang
    env_lang = os.environ.get("MODELS_LANG", "").strip().lower()
    if env_lang.startswith("zh"):
        return "zh"
    if env_lang.startswith("en"):
        return "en"
    saved = str(load_settings().get("lang", "en")).lower()
    return "zh" if saved.startswith("zh") else "en"


def tr(lang: str, key: str, **kwargs: Any) -> str:
    table = I18N.get(lang, I18N["en"])
    template = table.get(key, I18N["en"].get(key, key))
    return template.format(**kwargs) if kwargs else template


def model_display_name(m: dict[str, Any], lang: str) -> str:
    if lang == "zh" and m.get("name_zh"):
        return m["name_zh"]
    return m["name"]


def load_registry() -> dict[str, Any]:
    if not REGISTRY_PATH.exists():
        raise SystemExit(f"Registry not found: {REGISTRY_PATH}")
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


def save_registry(data: dict[str, Any]) -> None:
    REGISTRY_PATH.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def run_ps_json(script: str) -> Any:
    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
    )
    out = res.stdout.strip()
    if not out:
        return None
    return json.loads(out)


def detect_hardware() -> dict[str, Any]:
    cpu = run_ps_json(
        "Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors | ConvertTo-Json"
    )
    if isinstance(cpu, list):
        cpu = cpu[0]

    os_mem = run_ps_json(
        "Get-CimInstance Win32_OperatingSystem | Select-Object TotalVisibleMemorySize, FreePhysicalMemory | ConvertTo-Json"
    )
    ram_total_gb = round((os_mem or {}).get("TotalVisibleMemorySize", 0) / (1024 * 1024), 2)
    ram_free_gb = round((os_mem or {}).get("FreePhysicalMemory", 0) / (1024 * 1024), 2)

    gpus = []
    nvidia_smi = shutil.which("nvidia-smi")
    if nvidia_smi:
        res = subprocess.run(
            [
                nvidia_smi,
                "--query-gpu=name,memory.total,memory.free,memory.used,driver_version",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        for line in res.stdout.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 5:
                gpus.append(
                    {
                        "name": parts[0],
                        "vram_total_gb": round(float(parts[1]) / 1024, 2),
                        "vram_free_gb": round(float(parts[2]) / 1024, 2),
                        "vram_used_gb": round(float(parts[3]) / 1024, 2),
                        "driver": parts[4],
                    }
                )

    usage = shutil.disk_usage(ROOT)
    disk_free_gb = round(usage.free / (1024**3), 2)
    disk_total_gb = round(usage.total / (1024**3), 2)

    return {
        "cpu": cpu or {},
        "ram_total_gb": ram_total_gb,
        "ram_free_gb": ram_free_gb,
        "gpus": gpus,
        "workspace_drive": str(ROOT.drive or ROOT),
        "disk_free_gb": disk_free_gb,
        "disk_total_gb": disk_total_gb,
    }


def cmd_hardware(args: argparse.Namespace) -> None:
    lang = get_lang(args.lang)
    hw = detect_hardware()
    print(tr(lang, "hw_header"))
    cpu = hw["cpu"]
    print(
        tr(
            lang,
            "hw_cpu",
            name=cpu.get("Name", "Unknown"),
            cores=cpu.get("NumberOfCores", "?"),
            threads=cpu.get("NumberOfLogicalProcessors", "?"),
        )
    )
    print(tr(lang, "hw_ram", total=hw["ram_total_gb"], free=hw["ram_free_gb"]))
    if hw["gpus"]:
        for idx, g in enumerate(hw["gpus"]):
            print(
                tr(
                    lang,
                    "hw_gpu",
                    idx=idx,
                    name=g["name"],
                    total=g["vram_total_gb"],
                    free=g["vram_free_gb"],
                    used=g["vram_used_gb"],
                    driver=g["driver"],
                )
            )
    else:
        print(tr(lang, "hw_no_gpu"))
    print(
        tr(
            lang,
            "hw_disk",
            drive=hw["workspace_drive"],
            free=hw["disk_free_gb"],
            total=hw["disk_total_gb"],
        )
    )


def evaluate_fit(
    lang: str,
    hw: dict[str, Any],
    name: str,
    core_gb: float,
    engram_gb: float = 0.0,
    mmproj_gb: float = 0.0,
    is_moe: bool = False,
) -> None:
    vram_total = hw["gpus"][0]["vram_total_gb"] if hw["gpus"] else 0.0
    vram_free = hw["gpus"][0]["vram_free_gb"] if hw["gpus"] else 0.0
    ram_total = hw["ram_total_gb"]
    ram_free = hw["ram_free_gb"]
    disk_free = hw["disk_free_gb"]

    total_disk_need = round(core_gb + engram_gb + mmproj_gb + 2.0, 2)
    kv_overhead_gb = 2.0
    mem_need_full_gpu = round(core_gb + kv_overhead_gb, 2)
    combined_usable = round(max(vram_total - 1.5, 0) + max(ram_total - 6.0, 0), 2)

    print(tr(lang, "fit_header", name=name))
    size_line = tr(lang, "fit_size", core=core_gb)
    if engram_gb > 0:
        size_line += tr(lang, "fit_engram", gb=engram_gb)
    if mmproj_gb > 0:
        size_line += tr(lang, "fit_mmproj", gb=mmproj_gb)
    print(size_line)
    print(
        tr(
            lang,
            "fit_res",
            vt=vram_total,
            vf=vram_free,
            rt=ram_total,
            rf=ram_free,
            df=disk_free,
        )
    )

    if disk_free < total_disk_need:
        print(tr(lang, "fit_no_disk", need=total_disk_need, free=disk_free))
        return

    if vram_total >= mem_need_full_gpu:
        print(tr(lang, "fit_full_gpu"))
    elif combined_usable >= core_gb + kv_overhead_gb:
        if is_moe:
            engram_note = tr(lang, "fit_engram_note") if engram_gb > 0 else ""
            print(tr(lang, "fit_moe_hybrid", engram_note=engram_note))
        else:
            print(tr(lang, "fit_dense_hybrid"))
        if ram_free + vram_free < core_gb:
            print(tr(lang, "fit_close_apps", avail=ram_free + vram_free, core=core_gb))
    else:
        print(tr(lang, "fit_oom", need=core_gb + kv_overhead_gb, cap=combined_usable))


def cmd_check(args: argparse.Namespace) -> None:
    lang = get_lang(args.lang)
    hw = detect_hardware()
    if args.model_id:
        reg = load_registry()
        m = reg["models"].get(args.model_id)
        if not m:
            raise SystemExit(f"Unknown model_id '{args.model_id}'. Available: {list(reg['models'].keys())}")
        evaluate_fit(
            lang,
            hw,
            name=model_display_name(m, lang),
            core_gb=float(m.get("size_core_gb", 0)),
            engram_gb=float(m.get("size_engram_gb", 0)),
            mmproj_gb=float(m.get("size_mmproj_gb", 0)),
            is_moe="moe" in m.get("architecture", "").lower(),
        )
    else:
        if args.core_gb is None:
            raise SystemExit("Please pass a registered model_id or specify --core-gb <GB>.")
        evaluate_fit(
            lang,
            hw,
            name=args.name or f"Custom Model ({args.core_gb} GiB)",
            core_gb=args.core_gb,
            engram_gb=args.engram_gb,
            mmproj_gb=args.mmproj_gb,
            is_moe=args.moe,
        )


def model_status(m: dict[str, Any]) -> tuple[bool, int, int, float]:
    local_dir = ROOT / m["local_dir"]
    files = m.get("files", [])
    present = 0
    total_bytes = 0
    for rel in files:
        p = local_dir / rel
        if p.exists() and p.stat().st_size > 0:
            present += 1
            total_bytes += p.stat().st_size
    return (
        present == len(files) and len(files) > 0,
        present,
        len(files),
        round(total_bytes / (1024**3), 2),
    )


def cmd_list(args: argparse.Namespace) -> None:
    lang = get_lang(args.lang)
    reg = load_registry()
    print(tr(lang, "list_header"))
    for mid, m in reg["models"].items():
        ready, present, total, gb = model_status(m)
        status = (
            tr(lang, "list_ready", gb=gb)
            if ready
            else tr(lang, "list_incomplete", present=present, total=total, gb=gb)
        )
        print(f"- {mid:20s} | {model_display_name(m, lang)} | {status}")
        print(
            tr(
                lang,
                "list_meta",
                repo=m["repo_id"],
                local_dir=m["local_dir"],
                alias=m.get("alias", mid),
            )
        )


def apply_system_proxy_env() -> None:
    """Propagate Windows system proxy to HTTP(S)_PROXY so hf_xet/httpx use it too."""
    if os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy"):
        return
    proxies = urllib.request.getproxies()
    http_p = proxies.get("http")
    https_p = proxies.get("https") or http_p
    if http_p:
        os.environ.setdefault("HTTP_PROXY", http_p)
    if https_p:
        os.environ.setdefault("HTTPS_PROXY", https_p)


def modelscope_repo_exists(ms_repo: str) -> bool:
    url = f"https://modelscope.cn/api/v1/models/{ms_repo}/repo/files"
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url, timeout=5) as resp:
            return resp.status == 200
    except Exception:
        return False


def cmd_download(args: argparse.Namespace) -> None:
    lang = get_lang(args.lang)
    reg = load_registry()
    m = reg["models"].get(args.model_id)
    if not m:
        raise SystemExit(f"Unknown model_id '{args.model_id}'. Available: {list(reg['models'].keys())}")

    local_dir = ROOT / m["local_dir"]
    local_dir.mkdir(parents=True, exist_ok=True)
    repo_id = m["repo_id"]
    files = m["files"]

    source = args.source
    if args.mirror:
        source = "hf-mirror"

    ms_repo = m.get("modelscope_repo_id") or repo_id
    if source == "auto":
        # When Chinese mode is active (or ModelScope is explicitly mirrored & reachable fast), prefer ModelScope if repo exists
        if lang == "zh" and modelscope_repo_exists(ms_repo):
            source = "modelscope"
        else:
            source = "hf"

    if source == "modelscope":
        curl_exe = shutil.which("curl.exe") or shutil.which("curl")
        if not curl_exe:
            raise SystemExit("curl.exe not found on PATH.")
        print(f"Downloading {model_display_name(m, lang)} from ModelScope ({ms_repo}) -> {local_dir}")
        for rel in files:
            if args.no_vision and "mmproj" in rel.lower():
                print(f"Skipping vision projector: {rel}")
                continue
            dest = local_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            url = f"https://modelscope.cn/models/{ms_repo}/resolve/master/{rel}"
            print(f"\n>>> Fetching (ModelScope CDN): {rel}")
            cmd = [
                curl_exe,
                "-L",
                "--noproxy",
                "*",
                "--retry",
                "5",
                "--retry-delay",
                "3",
                "-C",
                "-",
                "-o",
                str(dest),
                url,
            ]
            res = subprocess.run(cmd, check=False)
            if res.returncode != 0:
                raise SystemExit(
                    f"ModelScope download failed for {rel} (curl exit {res.returncode}). "
                    f"Try `--source hf` or `--source hf-mirror` instead."
                )
            size_gb = dest.stat().st_size / (1024**3)
            print(f"    Saved: {dest} ({size_gb:.2f} GiB)")
        print("\nDownload complete.")
        return

    if source == "hf-mirror":
        os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
        print("Using HF mirror: https://hf-mirror.com")
    else:
        apply_system_proxy_env()
        if os.environ.get("HTTPS_PROXY"):
            print(f"Using proxy: {os.environ['HTTPS_PROXY']}")

    hf_cache = ROOT / "models" / ".hf_cache"
    hf_cache.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("HF_HOME", str(hf_cache))

    try:
        from huggingface_hub import hf_hub_download
    except ImportError as exc:
        raise SystemExit(
            "huggingface_hub is not installed in this Python interpreter. "
            "Run via .\\manage.bat download ..."
        ) from exc

    print(f"Downloading {model_display_name(m, lang)} from Hugging Face ({repo_id}) -> {local_dir}")
    for rel in files:
        if args.no_vision and "mmproj" in rel.lower():
            print(f"Skipping vision projector: {rel}")
            continue
        print(f"\n>>> Fetching (Hugging Face): {rel}")
        out_path = hf_hub_download(
            repo_id=repo_id,
            filename=rel,
            local_dir=str(local_dir),
        )
        size_gb = Path(out_path).stat().st_size / (1024**3)
        print(f"    Saved: {out_path} ({size_gb:.2f} GiB)")

    print("\nDownload complete.")


def build_server_cmd(reg: dict[str, Any], m: dict[str, Any], args: argparse.Namespace) -> list[str]:
    llama_server = ROOT / reg["runtime"]["dir"] / "llama-server.exe"
    if not llama_server.exists():
        raise SystemExit(
            f"llama-server.exe not found at {llama_server}\n"
            "Run start.bat (or scripts\\bootstrap.ps1) to auto-install portable llama.cpp."
        )

    local_dir = ROOT / m["local_dir"]
    model_path = local_dir / m["model_file"]
    if not model_path.exists():
        raise SystemExit(
            f"Model file missing: {model_path}\nRun: .\\manage.bat download {args.model_id}"
        )

    sa = m.get("server_args", {})
    host = args.host or reg.get("default_host", "127.0.0.1")
    port = args.port or reg.get("default_port", 8081)
    ctx_size = args.ctx or sa.get("ctx_size", 32768)

    cmd = [
        str(llama_server),
        "-m",
        str(model_path),
        "--alias",
        m.get("alias", args.model_id),
        "--host",
        str(host),
        "--port",
        str(port),
        "-c",
        str(ctx_size),
        "-ngl",
        str(args.ngl if args.ngl is not None else sa.get("gpu_layers", 999)),
    ]

    mmproj_rel = m.get("mmproj_file")
    if mmproj_rel and not args.no_vision:
        mmproj_path = (local_dir / mmproj_rel).resolve()
        if mmproj_path.exists():
            cmd.extend(["--mmproj", str(mmproj_path)])

    n_cpu_moe = args.n_cpu_moe if args.n_cpu_moe is not None else sa.get("n_cpu_moe")
    if n_cpu_moe is not None:
        cmd.extend(["--n-cpu-moe", str(n_cpu_moe)])
    elif sa.get("cpu_moe"):
        cmd.append("--cpu-moe")

    if sa.get("flash_attn"):
        cmd.extend(["-fa", str(sa["flash_attn"])])
    if sa.get("jinja"):
        cmd.append("--jinja")

    for ot in sa.get("tensor_overrides", []):
        cmd.extend(["-ot", ot])

    if sa.get("cache_type_k"):
        cmd.extend(["-ctk", str(sa["cache_type_k"])])
    if sa.get("cache_type_v"):
        cmd.extend(["-ctv", str(sa["cache_type_v"])])

    for key, flag in [
        ("temp", "--temp"),
        ("top_p", "--top-p"),
        ("top_k", "--top-k"),
        ("min_p", "--min-p"),
    ]:
        if key in sa and sa[key] is not None:
            cmd.extend([flag, str(sa[key])])

    if args.threads:
        cmd.extend(["-t", str(args.threads)])

    for extra in sa.get("extra_args", []):
        if args.no_vision and "mmproj" in extra:
            continue
        cmd.append(extra)

    if args.extra:
        cmd.extend(args.extra)

    return cmd


def write_router_preset(
    reg: dict[str, Any], no_vision: bool = False, ctx_override: int | None = None
) -> tuple[Path, list[str]]:
    """Generate models-preset.ini for all downloaded models in models.json."""
    preset_path = ROOT / "models-preset.ini"
    lines = ["version = 1", ""]
    ready_ids: list[str] = []

    for mid, m in reg["models"].items():
        ready, _, _, _ = model_status(m)
        if not ready:
            continue
        preset_id = m.get("alias") or mid
        ready_ids.append(preset_id)
        local_dir = ROOT / m["local_dir"]
        model_path = (local_dir / m["model_file"]).resolve()
        sa = m.get("server_args", {})

        lines.append(f"[{preset_id}]")
        lines.append(f"model = {model_path}")

        mmproj_rel = m.get("mmproj_file")
        if mmproj_rel and not no_vision:
            mmproj_path = (local_dir / mmproj_rel).resolve()
            if mmproj_path.exists():
                lines.append(f"mmproj = {mmproj_path}")

        lora_rel = m.get("lora_file")
        if lora_rel:
            lora_path = (local_dir / lora_rel).resolve()
            if lora_path.exists():
                lines.append(f"lora = {lora_path}")

        ctx_val = ctx_override or sa.get("ctx_size", 32768)
        lines.append(f"ctx-size = {ctx_val}")
        lines.append(f"gpu-layers = {sa.get('gpu_layers', 999)}")

        if sa.get("n_cpu_moe") is not None:
            lines.append(f"n-cpu-moe = {sa['n_cpu_moe']}")
        elif sa.get("cpu_moe"):
            lines.append("cpu-moe = true")

        if sa.get("flash_attn"):
            lines.append(f"flash-attn = {sa['flash_attn']}")

        if sa.get("tensor_overrides"):
            lines.append(f"override-tensor = {','.join(sa['tensor_overrides'])}")

        if sa.get("cache_type_k"):
            lines.append(f"cache-type-k = {sa['cache_type_k']}")
        if sa.get("cache_type_v"):
            lines.append(f"cache-type-v = {sa['cache_type_v']}")

        for key, ini_key in [
            ("temp", "temp"),
            ("top_p", "top-p"),
            ("top_k", "top-k"),
            ("min_p", "min-p"),
        ]:
            if key in sa and sa[key] is not None:
                lines.append(f"{ini_key} = {sa[key]}")

        lines.append("")

    preset_path.write_text("\n".join(lines), encoding="utf-8")
    return preset_path, ready_ids


def cmd_router(args: argparse.Namespace) -> None:
    lang = get_lang(args.lang)
    reg = load_registry()
    llama_server = ROOT / reg["runtime"]["dir"] / "llama-server.exe"
    if not llama_server.exists():
        raise SystemExit(
            f"llama-server.exe not found at {llama_server}\n"
            "Run start.bat (or scripts\\bootstrap.ps1) to auto-install portable llama.cpp."
        )

    preset_path, ready_ids = write_router_preset(
        reg, no_vision=args.no_vision, ctx_override=args.ctx
    )
    if not ready_ids:
        raise SystemExit(
            "No downloaded models found yet. Run `.\\manage.bat list` and `.\\manage.bat download <model_id>` first."
        )

    host = args.host or reg.get("default_host", "127.0.0.1")
    port = args.port or reg.get("default_port", 8081)

    cmd = [
        str(llama_server),
        "--models-preset",
        str(preset_path),
        "--models-max",
        str(args.max_models),
        "--host",
        str(host),
        "--port",
        str(port),
        "--jinja",
    ]
    if not args.no_vision:
        cmd.append("--no-mmproj-offload")
    if args.idle_sleep and args.idle_sleep > 0:
        cmd.extend(["--sleep-idle-seconds", str(args.idle_sleep)])
    if args.extra:
        cmd.extend(args.extra)

    print(tr(lang, "router_header"))
    print(tr(lang, "router_models", n=len(ready_ids), ids=", ".join(ready_ids)))
    print(tr(lang, "router_max", n=args.max_models))
    print(tr(lang, "router_webui", host=host, port=port))
    print(tr(lang, "router_api", host=host, port=port))
    print(tr(lang, "router_preset", path=preset_path))
    print(tr(lang, "router_cmd"), " ".join(f'"{c}"' if " " in c else c for c in cmd))
    print()

    if args.dry_run:
        return

    try:
        subprocess.run(cmd, check=False)
    except KeyboardInterrupt:
        print("\nRouter server stopped.")


def cmd_run(args: argparse.Namespace) -> None:
    lang = get_lang(args.lang)
    reg = load_registry()
    m = reg["models"].get(args.model_id)
    if not m:
        raise SystemExit(f"Unknown model_id '{args.model_id}'. Available: {list(reg['models'].keys())}")

    cmd = build_server_cmd(reg, m, args)
    host = args.host or reg.get("default_host", "127.0.0.1")
    port = args.port or reg.get("default_port", 8081)

    print(tr(lang, "run_header"))
    print(tr(lang, "run_model", name=model_display_name(m, lang)))
    print(tr(lang, "router_webui", host=host, port=port))
    print(tr(lang, "router_api", host=host, port=port))
    print(tr(lang, "router_cmd"), " ".join(f'"{c}"' if " " in c else c for c in cmd))
    print()

    if args.dry_run:
        return

    try:
        subprocess.run(cmd, check=False)
    except KeyboardInterrupt:
        print("\nServer stopped.")


def cmd_add(args: argparse.Namespace) -> None:
    reg = load_registry()
    mid = args.model_id
    files = list(args.files)
    if args.mmproj and args.mmproj not in files:
        files.append(args.mmproj)

    reg["models"][mid] = {
        "name": args.name or mid,
        "repo_id": args.repo_id,
        "local_dir": f"models/{args.local_name or args.repo_id.split('/')[-1]}",
        "quant": args.quant or "custom",
        "architecture": args.architecture or ("MoE" if args.moe else "Dense"),
        "size_core_gb": args.core_gb,
        "size_engram_gb": args.engram_gb,
        "size_mmproj_gb": args.mmproj_gb,
        "files": files,
        "model_file": files[0],
        "mmproj_file": args.mmproj,
        "alias": args.alias or mid,
        "server_args": {
            "ctx_size": args.ctx,
            "gpu_layers": 999,
            "cpu_moe": args.moe,
            "flash_attn": "on",
            "jinja": True,
            "tensor_overrides": ["per_layer_token_embd=CPU"] if args.engram_gb > 0 else [],
            "cache_type_k": "q8_0",
            "cache_type_v": "q8_0",
            "extra_args": ["--no-mmproj-offload"] if args.mmproj else [],
        },
        "notes": args.notes or "",
    }
    save_registry(reg)
    print(f"Registered model '{mid}' in {REGISTRY_PATH}")


def cmd_remove(args: argparse.Namespace) -> None:
    reg = load_registry()
    m = reg["models"].get(args.model_id)
    if not m:
        raise SystemExit(f"Unknown model_id '{args.model_id}'.")
    local_dir = ROOT / m["local_dir"]
    if local_dir.exists():
        shutil.rmtree(local_dir)
        print(f"Deleted directory: {local_dir}")
    else:
        print(f"Directory does not exist: {local_dir}")
    if args.unregister:
        del reg["models"][args.model_id]
        save_registry(reg)
        print(f"Unregistered '{args.model_id}' from {REGISTRY_PATH}")


def cmd_lang(args: argparse.Namespace) -> None:
    if not args.target_lang:
        cur = get_lang(args.lang)
        print(tr(cur, "lang_current", lang=cur))
        return
    settings = load_settings()
    settings["lang"] = args.target_lang
    save_settings(settings)
    print(tr(args.target_lang, "lang_updated", lang=args.target_lang))


def main() -> None:
    parser = argparse.ArgumentParser(description="Portable Windows Local LLM Manager (llama.cpp)")
    parser.add_argument(
        "--lang",
        choices=["en", "zh"],
        help="Override output language (en = English, zh = Chinese)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_hw = sub.add_parser("hardware", help="Inspect CPU, RAM, GPU, VRAM, and disk")
    p_hw.set_defaults(func=cmd_hardware)

    p_chk = sub.add_parser("check", help="Evaluate if a model fits this PC")
    p_chk.add_argument("model_id", nargs="?", help="Registered model ID")
    p_chk.add_argument("--name", help="Custom model display name")
    p_chk.add_argument("--core-gb", type=float, help="Core GGUF size in GiB")
    p_chk.add_argument("--engram-gb", type=float, default=0.0, help="Engram/SSD table size in GiB")
    p_chk.add_argument("--mmproj-gb", type=float, default=0.0, help="Vision projector size in GiB")
    p_chk.add_argument("--moe", action="store_true", help="Mark as MoE architecture")
    p_chk.set_defaults(func=cmd_check)

    p_ls = sub.add_parser("list", help="List registered models and local download status")
    p_ls.set_defaults(func=cmd_list)

    p_dl = sub.add_parser("download", help="Download a registered model (Hugging Face / ModelScope)")
    p_dl.add_argument("model_id", help="Registered model ID")
    p_dl.add_argument(
        "--source",
        choices=["auto", "hf", "modelscope", "hf-mirror"],
        default="auto",
        help="Download source (default: auto -> HF globally, ModelScope when lang=zh & mirrored)",
    )
    p_dl.add_argument("--mirror", action="store_true", help="Shortcut for --source hf-mirror")
    p_dl.add_argument("--no-vision", action="store_true", help="Skip mmproj download")
    p_dl.set_defaults(func=cmd_download)

    p_router = sub.add_parser(
        "router",
        help="Launch multi-model router server (hot-switch models in Web UI / API with --models-max 1)",
    )
    p_router.add_argument("--host", help="Bind host (default from models.json)")
    p_router.add_argument("--port", type=int, help="Bind port (default 8081)")
    p_router.add_argument("--ctx", type=int, help="Override context size for all presets")
    p_router.add_argument("--max-models", type=int, default=1, help="Max simultaneously loaded models (default: 1)")
    p_router.add_argument("--idle-sleep", type=int, default=0, help="Auto-unload after N idle seconds (0 = disabled)")
    p_router.add_argument("--no-vision", action="store_true", help="Disable multimodal projector")
    p_router.add_argument("--dry-run", action="store_true", help="Generate preset and print command without launching")
    p_router.add_argument("--extra", nargs=argparse.REMAINDER, help="Extra flags passed to llama-server")
    p_router.set_defaults(func=cmd_router)

    p_run = sub.add_parser("run", help="Launch llama-server for a single registered model")
    p_run.add_argument("model_id", help="Registered model ID")
    p_run.add_argument("--host", help="Bind host (default from models.json)")
    p_run.add_argument("--port", type=int, help="Bind port (default 8081)")
    p_run.add_argument("--ctx", type=int, help="Context size override")
    p_run.add_argument("--ngl", type=int, help="GPU layers override")
    p_run.add_argument("--n-cpu-moe", type=int, help="Override number of MoE layers kept on CPU")
    p_run.add_argument("--threads", type=int, help="CPU thread count override")
    p_run.add_argument("--no-vision", action="store_true", help="Disable multimodal projector")
    p_run.add_argument("--dry-run", action="store_true", help="Print command without launching")
    p_run.add_argument("--extra", nargs=argparse.REMAINDER, help="Extra flags passed to llama-server")
    p_run.set_defaults(func=cmd_run)

    p_add = sub.add_parser("add", help="Register a new Hugging Face / ModelScope GGUF model")
    p_add.add_argument("model_id", help="Short ID, e.g. qwen3-8b")
    p_add.add_argument("--repo-id", required=True, help="Repo ID, e.g. unsloth/Qwen3-8B-GGUF")
    p_add.add_argument("--files", nargs="+", required=True, help="GGUF file paths in repo (first is main model)")
    p_add.add_argument("--mmproj", help="Optional mmproj file path in repo")
    p_add.add_argument("--name", help="Display name")
    p_add.add_argument("--alias", help="Router / Web UI display alias (put variant before parameter size, e.g. Qwen4-Custom-35B-A3B)")
    p_add.add_argument("--local-name", help="Folder name under models/")
    p_add.add_argument("--quant", help="Quantization label")
    p_add.add_argument("--architecture", help="Architecture description")
    p_add.add_argument("--core-gb", type=float, required=True, help="Core model size in GiB")
    p_add.add_argument("--engram-gb", type=float, default=0.0, help="Engram size in GiB")
    p_add.add_argument("--mmproj-gb", type=float, default=0.0, help="Vision projector size in GiB")
    p_add.add_argument("--ctx", type=int, default=32768, help="Default context size")
    p_add.add_argument("--moe", action="store_true", help="Enable MoE CPU offload flag")
    p_add.add_argument("--notes", help="Notes")
    p_add.set_defaults(func=cmd_add)

    p_rm = sub.add_parser("remove", help="Delete local downloaded files for a model")
    p_rm.add_argument("model_id", help="Registered model ID")
    p_rm.add_argument("--unregister", action="store_true", help="Also remove from models.json")
    p_rm.set_defaults(func=cmd_remove)

    p_lang = sub.add_parser("lang", help="Get or set default CLI/Tray language (en or zh)")
    p_lang.add_argument("target_lang", nargs="?", choices=["en", "zh"], help="Target language")
    p_lang.set_defaults(func=cmd_lang)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
