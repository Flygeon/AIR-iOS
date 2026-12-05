#!/usr/bin/env python3
"""图像批量转 WebP（多进程）

用法: python3 to_webp.py <png根目录> <webp输出目录> [workers]
"""

import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

QUALITY = 85
METHOD = 4


def convert(args):
    src, dst = args
    try:
        from PIL import Image

        dst_path = Path(dst)
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        orig = os.path.getsize(src)
        with Image.open(src) as im:
            # 有透明通道的保持 RGBA（立绘），其余转 RGB
            if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
                im = im.convert("RGBA")
            else:
                im = im.convert("RGB")
            im.save(dst_path, "WEBP", quality=QUALITY, method=METHOD)
        return (str(dst_path), orig, os.path.getsize(dst_path))
    except Exception as e:
        return (str(dst), 0, 0, str(e))


def main():
    src_root = Path(sys.argv[1])
    dst_root = Path(sys.argv[2])
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 2

    jobs = []
    for p in src_root.rglob("*.png"):
        rel = p.relative_to(src_root)
        jobs.append((str(p), str(dst_root / rel.with_suffix(".webp"))))

    print(f"待转换: {len(jobs)} 张, workers={workers}", flush=True)
    total_orig = total_new = done = 0
    fails = []

    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(convert, j) for j in jobs]
        for fut in as_completed(futs):
            r = fut.result()
            total_orig += r[1]
            total_new += r[2]
            done += 1
            if len(r) > 3:
                fails.append(r)
            if done % 200 == 0:
                print(f"  {done}/{len(jobs)}  {total_new/1024/1024:.0f}MB", flush=True)

    print(f"\n完成 {done} 张, 失败 {len(fails)}")
    print(f"原始: {total_orig/1024/1024:.0f} MB")
    print(f"WebP: {total_new/1024/1024:.0f} MB")
    if total_orig:
        print(f"压缩率: {total_new/total_orig*100:.1f}%")
    for f in fails[:5]:
        print("  失败:", f)


if __name__ == "__main__":
    main()
