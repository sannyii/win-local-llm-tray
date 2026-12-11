#!/usr/bin/env python3
"""Quick text + multimodal health & speed test for the local llama-server."""

import argparse
import base64
import json
import struct
import time
import zlib

import requests


def make_solid_png(width: int, height: int, rgb: tuple[int, int, int]) -> bytes:
    raw = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark local llama-server")
    parser.add_argument("--url", default="http://127.0.0.1:8081/v1/chat/completions")
    parser.add_argument("--model", default="qwen4-35b-a3b")
    parser.add_argument("--no-vision", action="store_true")
    args = parser.parse_args()

    print("=== TEST 1: Text & Coding Generation ===")
    t0 = time.perf_counter()
    r = requests.post(
        args.url,
        json={
            "model": args.model,
            "messages": [
                {
                    "role": "user",
                    "content": "用简洁的中文解释什么是 MoE 混合专家模型，并给一段 5 行以内的 Python 快速排序代码。",
                }
            ],
            "max_tokens": 300,
            "chat_template_kwargs": {"enable_thinking": False},
        },
        timeout=180,
    )
    r.raise_for_status()
    d = r.json()
    dt = time.perf_counter() - t0
    msg = d["choices"][0]["message"]
    print("Reply:\n", msg.get("content", ""))
    timings = d.get("timings", {})
    print(
        f"\n[Text Stats] prompt: {timings.get('prompt_n')} tok @ {timings.get('prompt_per_second', 0):.1f} tok/s | "
        f"gen: {timings.get('predicted_n')} tok @ {timings.get('predicted_per_second', 0):.1f} tok/s | "
        f"wall: {dt:.2f}s\n"
    )

    if args.no_vision:
        return

    print("=== TEST 2: Multimodal Vision (64x64 red PNG) ===")
    b64 = base64.b64encode(make_solid_png(64, 64, (220, 20, 20))).decode()
    t1 = time.perf_counter()
    r2 = requests.post(
        args.url,
        json={
            "model": args.model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "这张图片主要是什么颜色？用一句话回答。"},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                    ],
                }
            ],
            "max_tokens": 80,
            "chat_template_kwargs": {"enable_thinking": False},
        },
        timeout=180,
    )
    r2.raise_for_status()
    d2 = r2.json()
    dt2 = time.perf_counter() - t1
    print("Vision Reply:\n", d2["choices"][0]["message"].get("content", ""))
    t2 = d2.get("timings", {})
    print(
        f"\n[Vision Stats] prompt: {t2.get('prompt_n')} tok @ {t2.get('prompt_per_second', 0):.1f} tok/s | "
        f"gen: {t2.get('predicted_n')} tok @ {t2.get('predicted_per_second', 0):.1f} tok/s | "
        f"wall: {dt2:.2f}s"
    )


if __name__ == "__main__":
    main()
