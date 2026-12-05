#!/usr/bin/env python3
"""生成 Ren'Py 的 image 声明（基于 PAK 权威 ID 映射）

输入 id_map.json: {包名: {id: 文件名}}
输出 .rpy: image img_<id> = "images/<包>/<文件名>.webp"
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", required=True, help="id_map.json")
    ap.add_argument("--out", required=True, help="输出 .rpy")
    ap.add_argument("--ext", default="webp")
    ap.add_argument("--only", default=None, help="只用这些 ID（逗号分隔，可选）")
    args = ap.parse_args()

    mapping = json.loads(Path(args.map).read_text(encoding="utf-8"))
    only = set(args.only.split(",")) if args.only else None

    lines = [
        "## 自动生成 —— 请勿手改",
        "## 由 gen_image_defs.py 根据 PAK 权威 ID 生成",
        "",
    ]
    count = 0
    for pkg, entries in mapping.items():
        for air_id, name in sorted(entries.items(), key=lambda kv: int(kv[0])):
            if only is not None and air_id not in only:
                continue
            lines.append(f'image img_{air_id} = "images/{pkg}/{name}.{args.ext}"')
            count += 1

    lines.append("")
    Path(args.out).write_text("\n".join(lines), encoding="utf-8")
    print(f"生成 {count} 条 image 定义 -> {args.out}")


if __name__ == "__main__":
    main()
