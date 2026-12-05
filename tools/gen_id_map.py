#!/usr/bin/env python3
"""从 PAK 索引生成权威的 图片ID → 文件名 映射

PAK 的 entry 自带 id 字段，这是引擎实际使用的编号，
比按文件名排序推断可靠得多。
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

PAK_NAMES = [
    "BGCG", "CHARCG", "EVENTCG", "OTHCG", "MANUAL", "MANUAL_DECK",
    "PARTS", "SYSCG", "SYSCG2",
]


def list_pak(lucksystem: Path, pak_path: Path) -> list[tuple[int, str]]:
    """调用 lucksystem 列出 PAK，返回 [(id, name)]"""
    cmd = [str(lucksystem), "pak", "-i", str(pak_path), "-o", "/dev/null",
           "-s", str(pak_path), "-L"]
    out = subprocess.run(cmd, capture_output=True, text=True).stdout
    rows = []
    for line in out.splitlines():
        if line.startswith("index,"):
            continue
        parts = line.split(",")
        if len(parts) < 5:
            continue
        try:
            entry_id = int(parts[1])
        except ValueError:
            continue
        name = parts[4]
        rows.append((entry_id, name))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", required=True, help="原始 files/ 目录")
    ap.add_argument("--lucksystem", required=True)
    ap.add_argument("--out", required=True, help="输出 JSON")
    args = ap.parse_args()

    files_dir = Path(args.files)
    ls = Path(args.lucksystem)
    mapping: dict[str, dict] = {}

    for pkg in PAK_NAMES:
        pak = files_dir / "image" / f"{pkg}.PAK"
        if not pak.exists():
            continue
        rows = list_pak(ls, pak)
        mapping[pkg] = {str(i): n for i, n in rows}
        print(f"{pkg}: {len(rows)} 条")

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(mapping, f, ensure_ascii=False, indent=1)
    total = sum(len(v) for v in mapping.values())
    print(f"总计 {total} 条 -> {args.out}")


if __name__ == "__main__":
    main()
