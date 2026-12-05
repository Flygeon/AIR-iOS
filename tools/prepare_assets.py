#!/usr/bin/env python3
"""AIR iOS 资源压缩管线

将解包后的原始资源转换为适合 iOS 的格式:
  PNG  -> WebP (有 alpha 用 RGBA，无 alpha 用 RGB)
  Ogg  -> Ogg Vorbis 重编码 (降码率)
  WebM -> HEVC MP4

用法:
  python3 prepare_assets.py --src <原始目录> --dst <输出目录> [--jobs N]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

# ── 编码参数（实测得出的最优权衡）──────────────────────────────
WEBP_QUALITY = 85          # 背景/立绘: 保留观感
WEBP_METHOD = 4            # 速度/体积平衡
VORBIS_QUALITY = "0"       # 语音: 44.1k 单声道已足够
BGM_VORBIS_QUALITY = "4"   # BGM: 保留音乐细节
SAMPLE_RATE = "44100"
HEVC_CRF = "23"


def convert_image(src: Path, dst: Path) -> tuple[str, int, int]:
    """PNG -> WebP"""
    from PIL import Image
    dst.parent.mkdir(parents=True, exist_ok=True)
    orig = src.stat().st_size
    with Image.open(src) as im:
        has_alpha = im.mode in ("RGBA", "LA", "P") and (
            "transparency" in im.info or im.mode in ("RGBA", "LA")
        )
        im = im.convert("RGBA" if has_alpha else "RGB")
        im.save(dst, "WEBP", quality=WEBP_QUALITY, method=WEBP_METHOD)
    return (str(dst), orig, dst.stat().st_size)


def convert_audio(src: Path, dst: Path, quality: str, mono: bool) -> tuple[str, int, int]:
    """Ogg -> Ogg (重编码降码率)"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    orig = src.stat().st_size
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src),
           "-c:a", "libvorbis", "-q:a", quality, "-ar", SAMPLE_RATE]
    if mono:
        cmd += ["-ac", "1"]
    cmd.append(str(dst))
    subprocess.run(cmd, check=True, capture_output=True)
    return (str(dst), orig, dst.stat().st_size if dst.exists() else 0)


def convert_video(src: Path, dst: Path) -> tuple[str, int, int]:
    """WebM (VP9) -> MP4 (HEVC)"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    orig = src.stat().st_size
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src),
           "-c:v", "libx265", "-crf", HEVC_CRF, "-preset", "medium",
           "-tag:v", "hvc1",                       # iOS 兼容标记
           "-c:a", "aac", "-b:a", "128k",
           "-movflags", "+faststart", str(dst)]
    subprocess.run(cmd, check=True, capture_output=True)
    return (str(dst), orig, dst.stat().st_size if dst.exists() else 0)


def _image_job(args):
    src, dst = args
    try:
        return convert_image(Path(src), Path(dst))
    except Exception:
        return (str(dst), 0, 0)


def _audio_job(args):
    src, dst, q, mono = args
    try:
        return convert_audio(Path(src), Path(dst), q, mono)
    except Exception:
        return (str(dst), 0, 0)


def _video_job(args):
    src, dst = args
    try:
        return convert_video(Path(src), Path(dst))
    except Exception:
        return (str(dst), 0, 0)


def collect_jobs(src_root: Path, dst_root: Path):
    img_jobs, audio_jobs, video_jobs = [], [], []

    # 图像: png/ 下所有 PNG
    for p in (src_root / "png").rglob("*.png"):
        rel = p.relative_to(src_root / "png")
        img_jobs.append((str(p), str(dst_root / "images" / rel.with_suffix(".webp"))))

    # 语音: voice/ 全部单声道
    for p in (src_root / "voice").glob("*"):
        if p.is_file():
            audio_jobs.append((str(p), str(dst_root / "voice" / f"{p.name}.ogg"),
                               VORBIS_QUALITY, True))

    # BGM: 立体声
    for p in (src_root / "music").glob("*"):
        if p.is_file():
            audio_jobs.append((str(p), str(dst_root / "music" / f"{p.name}.ogg"),
                               BGM_VORBIS_QUALITY, False))

    # SE
    for p in (src_root / "se").glob("*"):
        if p.is_file():
            audio_jobs.append((str(p), str(dst_root / "se" / f"{p.name}.ogg"),
                               BGM_VORBIS_QUALITY, False))

    # 影片
    for p in (src_root / "movie").glob("*.webm"):
        video_jobs.append((str(p), str(dst_root / "movie" / f"{p.stem}.mp4")))

    return img_jobs, audio_jobs, video_jobs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="解包后的原始资源目录")
    ap.add_argument("--dst", required=True, help="输出目录")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--manifest", default="assets_manifest.json")
    args = ap.parse_args()

    src_root = Path(args.src)
    dst_root = Path(args.dst)
    img_jobs, audio_jobs, video_jobs = collect_jobs(src_root, dst_root)

    print(f"图像: {len(img_jobs)}  音频: {len(audio_jobs)}  影片: {len(video_jobs)}")
    total_orig = total_new = 0
    manifest = {"images": [], "audio": [], "video": []}

    def run(jobs, fn, key, label):
        nonlocal total_orig, total_new
        done = 0
        with ProcessPoolExecutor(max_workers=args.jobs) as ex:
            futs = {ex.submit(fn, j): j for j in jobs}
            for fut in as_completed(futs):
                path, o, n = fut.result()
                total_orig += o
                total_new += n
                manifest[key].append({"path": path, "orig": o, "new": n})
                done += 1
                if done % 200 == 0:
                    print(f"  {label}: {done}/{len(jobs)}", flush=True)
        print(f"  {label} 完成: {done}", flush=True)

    if img_jobs:
        run(img_jobs, _image_job, "images", "图像")
    if audio_jobs:
        run(audio_jobs, _audio_job, "audio", "音频")
    if video_jobs:
        run(video_jobs, _video_job, "video", "影片")

    with open(dst_root / args.manifest, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)

    print(f"\n原始总计: {total_orig:,} bytes ({total_orig/1024/1024:.0f} MB)")
    print(f"压缩总计: {total_new:,} bytes ({total_new/1024/1024:.0f} MB)")
    if total_orig:
        print(f"压缩率:   {total_new/total_orig*100:.1f}%")


if __name__ == "__main__":
    main()
