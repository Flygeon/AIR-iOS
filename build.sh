#!/usr/bin/env bash
# AIR iOS 一键构建
#
# 用法: ./build.sh [--skip-assets]
#
# 前提: 正版 Steam 数据已解包到 extract/AIR-P2P/files/
#       解包方法见 docs/BUILD.md

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

TOOLS="$ROOT/tools"
FILES="$ROOT/extract/AIR-P2P/files"
GAME="$ROOT/game"
LUCKSYSTEM="$TOOLS/lucksystem"

log() { echo -e "\033[1;36m[build]\033[0m $*"; }
die() { echo -e "\033[1;31m[error]\033[0m $*" >&2; exit 1; }

# ── 前置检查 ───────────────────────────────────────────────
[ -x "$LUCKSYSTEM" ] || die "lucksystem 未构建。先执行: cd tools/LuckSystem && go build -o ../lucksystem ."
[ -d "$FILES" ] || die "未找到游戏数据: $FILES"

SKIP_ASSETS=0
[ "${1:-}" = "--skip-assets" ] && SKIP_ASSETS=1

# ── 1. 反编译脚本 ──────────────────────────────────────────
log "1/5 反编译脚本"
mkdir -p "$TOOLS/out/script"
cp -f "$FILES/SCRIPT.PAK" "$TOOLS/out/script/SCRIPT.PAK"
rm -rf "$TOOLS/out/script/final"
"$LUCKSYSTEM" script decompile \
    -s "$TOOLS/out/script/SCRIPT.PAK" \
    -p "$TOOLS/LuckSystem/data/AIR_VOICE.py" \
    -O "$TOOLS/LuckSystem/data/AIR.txt" \
    -o "$TOOLS/out/script/final" \
    -c UTF-8 --game AIR 2>&1 | grep -iE "error|exception" && die "反编译失败" || true
log "    解出 $(ls "$TOOLS/out/script/final/SCRIPT.PAK" | wc -l) 个脚本"

# ── 2. 转译为 Ren'Py ───────────────────────────────────────
log "2/5 转译脚本 → .rpy"
rm -rf "$GAME/script" && mkdir -p "$GAME/script"
python3 "$TOOLS/script2rpy.py" "$TOOLS/out/script/final/SCRIPT.PAK" "$GAME/script" jp

# ── 3. 资产 ────────────────────────────────────────────────
if [ "$SKIP_ASSETS" -eq 0 ]; then
    log "3/5 解包与转换资产（耗时较长）"

    # 3a. 图像 PAK → CZ → PNG → WebP
    if [ ! -d "$TOOLS/out/assets/webp/BGCG" ]; then
        log "    解包图像..."
        for p in BGCG CHARCG EVENTCG OTHCG MANUAL MANUAL_DECK PARTS SYSCG SYSCG2; do
            [ -f "$FILES/image/$p.PAK" ] || continue
            "$LUCKSYSTEM" pak extract -i "$FILES/image/$p.PAK" -o /dev/null -a "$TOOLS/out/assets/img/$p" >/dev/null 2>&1
        done
        log "    CZ → PNG..."
        mkdir -p "$TOOLS/out/assets/png"
        for d in "$TOOLS"/out/assets/img/*; do
            pkg=$(basename "$d")
            mkdir -p "$TOOLS/out/assets/png/$pkg"
            for f in "$d"/*; do
                b=$(basename "$f")
                [ -s "$TOOLS/out/assets/png/$pkg/$b.png" ] && continue
                "$LUCKSYSTEM" image export -i "$f" -o "$TOOLS/out/assets/png/$pkg/$b.png" >/dev/null 2>&1 || true
            done
        done
        log "    PNG → WebP..."
        python3 "$TOOLS/to_webp.py" "$TOOLS/out/assets/png" "$TOOLS/out/assets/webp" 2
    fi
    cp -rn "$TOOLS/out/assets/webp/"* "$GAME/images/" 2>/dev/null || true

    # 3b. 音频（原始 Ogg 直接可用，无需转码）
    log "    复制音频..."
    mkdir -p "$GAME/voice" "$GAME/music" "$GAME/se"
    "$LUCKSYSTEM" pak extract -i "$FILES/voice/VOICE.PAK"  -o /dev/null -a "$TOOLS/out/voice_full" >/dev/null 2>&1
    "$LUCKSYSTEM" pak extract -i "$FILES/voice/VOICE1.PAK" -o /dev/null -a "$TOOLS/out/voice1"     >/dev/null 2>&1
    "$LUCKSYSTEM" pak extract -i "$FILES/music/MUSIC.PAK"   -o /dev/null -a "$TOOLS/out/music"      >/dev/null 2>&1
    "$LUCKSYSTEM" pak extract -i "$FILES/se/SE.PAK"         -o /dev/null -a "$TOOLS/out/se"         >/dev/null 2>&1

    # 用 PAK 的权威 id 重命名（引擎按 id 引用）
    # 关键：必须"移动/重命名"而非"新建别名"，否则原始文件名与数字名各留一份，
    # 打包成 ipa 时同一份数据会被压缩两次，体积直接翻倍。
    python3 - "$TOOLS" "$GAME" "$FILES" <<'PY'
import os, shutil, subprocess, sys
tools, game, files = sys.argv[1:4]
ls = os.path.join(tools, "lucksystem")

def ids(pak):
    out = subprocess.run([ls,"pak","-i",pak,"-o","/dev/null","-s",pak,"-L"],
                         capture_output=True, text=True).stdout
    rows = []
    for line in out.splitlines():
        p = line.split(",")
        if len(p) >= 5 and p[0].isdigit():
            rows.append((int(p[1]), p[4]))
    return sorted(rows)

def place(src, dst):
    """把 src 放到 dst，并确保 src 不再单独存在（避免重复打包）"""
    if not os.path.exists(src):
        return False
    if os.path.exists(dst):
        os.unlink(src)
        return True
    try:
        os.rename(src, dst)
    except OSError:
        shutil.copy2(src, dst)
        os.unlink(src)
    return True

# 语音: VOICE.PAK id 1..25099 —— 重命名为 <id>.ogg
for vid, name in ids(os.path.join(files,"voice","VOICE.PAK")):
    place(os.path.join(tools,"out","voice_full",name),
          os.path.join(game,"voice",f"{vid}.ogg"))

for vid, name in ids(os.path.join(files,"voice","VOICE1.PAK")):
    place(os.path.join(tools,"out","voice1",name),
          os.path.join(game,"voice",f"{vid}.ogg"))

# BGM / SE: 脚本用连续 id，按顺序映射
for pak, sub, outdir in [("MUSIC.PAK","music","music"), ("SE.PAK","se","se")]:
    for i,(pid,name) in enumerate(ids(os.path.join(files,sub,pak))):
        place(os.path.join(tools,"out",outdir,name),
              os.path.join(game,outdir,f"raw_{i:03d}.ogg"))

print("音频重命名完成")
PY

    # 兜底：清掉任何非 <数字>.ogg / raw_<数字>.ogg 的残留，防止重复打包
    find "$GAME/voice" -maxdepth 1 -type f ! -name '[0-9]*.ogg' -delete 2>/dev/null || true
    find "$GAME/music" -maxdepth 1 -type f ! -name '[0-9]*.ogg' -delete 2>/dev/null || true
    find "$GAME/se"    -maxdepth 1 -type f ! -name '[0-9]*.ogg' -delete 2>/dev/null || true

    # 3c. 音频重编码（原盘码率虚高：语音 160kbps 单声道、BGM/SE 320kbps）
    #     实测可压到 ~37% / ~43%，音质对人耳无感差异
    if [ "${SKIP_AUDIO_ENCODE:-0}" != "1" ]; then
        log "    重编码音频（耗时较长，可用 SKIP_AUDIO_ENCODE=1 跳过）..."
        enc_voice() {
            f="$1"; out="$2/$(basename "$1")"
            # Opus 24k 单声道：比 Vorbis q0 再省 55%，低码率下人声质量更好
            [ -s "$out" ] || ffmpeg -v error -y -i "$f" -c:a libopus -b:a 24k \
                -ar 48000 -ac 1 "$out" 2>/dev/null
        }
        enc_stereo() {
            f="$1"; out="$2/$(basename "$1")"
            [ -s "$out" ] || ffmpeg -v error -y -i "$f" -c:a libvorbis -q:a 4 \
                -ar 44100 "$out" 2>/dev/null
        }
        export -f enc_voice enc_stereo
        mkdir -p "$TOOLS/out/enc/voice" "$TOOLS/out/enc/music" "$TOOLS/out/enc/se"

        JOBS=$(nproc 2>/dev/null || echo 2)
        ls "$GAME"/voice/*.ogg 2>/dev/null | \
            xargs -P "$JOBS" -I{} bash -c 'enc_voice "{}" "$0"' "$TOOLS/out/enc/voice"
        ls "$GAME"/music/*.ogg 2>/dev/null | \
            xargs -P "$JOBS" -I{} bash -c 'enc_stereo "{}" "$0"' "$TOOLS/out/enc/music"
        ls "$GAME"/se/*.ogg 2>/dev/null | \
            xargs -P "$JOBS" -I{} bash -c 'enc_stereo "{}" "$0"' "$TOOLS/out/enc/se"

        # 只替换成功编码的（非空）文件
        for d in voice music se; do
            for f in "$TOOLS/out/enc/$d"/*.ogg; do
                [ -s "$f" ] && cp -f "$f" "$GAME/$d/$(basename "$f")"
            done
        done
        log "    音频编码完成"
    fi

    # 影片
    log "    转码影片..."
    mkdir -p "$TOOLS/out/assets/movie"
    for f in "$FILES"/movie/*.webm; do
        b=$(basename "$f" .webm)
        [ -s "$TOOLS/out/assets/movie/$b.mp4" ] && continue
        ffmpeg -v error -y -i "$f" -c:v libx265 -crf 23 -preset medium \
            -tag:v hvc1 -c:a aac -b:a 128k -movflags +faststart \
            "$TOOLS/out/assets/movie/$b.mp4" || true
    done
    mkdir -p "$GAME/movie"
    cp -rn "$TOOLS/out/assets/movie/"* "$GAME/movie/" 2>/dev/null || true

    # 只保留日文版影片：_EN / _ZC 是英/简中版本（共约 26MB），脚本不引用
    find "$GAME/movie" -maxdepth 1 -name '*_EN.mp4' -delete 2>/dev/null || true
    find "$GAME/movie" -maxdepth 1 -name '*_ZC.mp4' -delete 2>/dev/null || true
else
    log "3/5 跳过资产（--skip-assets）"
fi

# ── 4. 生成 image 定义 ─────────────────────────────────────
log "4/5 生成 image 定义"
python3 "$TOOLS/gen_id_map.py" --files "$FILES" --lucksystem "$LUCKSYSTEM" \
    --out "$TOOLS/out/assets/id_map.json" >/dev/null
python3 "$TOOLS/gen_image_defs.py" --map "$TOOLS/out/assets/id_map.json" \
    --out "$GAME/images.rpy" --ext webp
cat >> "$GAME/images.rpy" <<'EOF'

## 程序化背景（AIR 引擎内置，非图像资源）
image img_65000 = Solid("#000000")
image img_65001 = Solid("#ffffff")
EOF

# ── 5. 校验 ────────────────────────────────────────────────
# iOS 的 app 包是只读的，Ren'Py 无法在设备上把 .rpy 编译成 .rpyc。
# 必须在打包前于构建机完成编译，否则启动时报 LabelNotFound: 'start'。
RENPY_SH="$ROOT/renpy-sdk/renpy-8.6.2-sdk/renpy.sh"
if [ -x "$RENPY_SH" ]; then
    log "4.5/5 编译 .rpyc（iOS 只读包必需）"
    "$RENPY_SH" "$GAME" compile 2>&1 | tail -5 || true

    miss=0
    for f in "$GAME"/*.rpy "$GAME"/script/*.rpy; do
        [ -e "$f" ] || continue
        [ -f "${f}c" ] || { echo "  !! 缺少编译产物: ${f}c"; miss=$((miss+1)); }
    done
    [ "$miss" -eq 0 ] || die "有 $miss 个 .rpy 未编译成 .rpyc"
    log "    .rpyc 齐全"

    log "5/5 Ren'Py lint"
    "$RENPY_SH" "$GAME" lint 2>&1 | tail -20 || true
else
    log "    未找到 SDK，跳过编译与 lint（可从 https://www.renpy.org/dl/8.6.2/ 下载）"
fi

log "完成。运行: ./renpy-sdk/renpy-8.6.2-sdk/renpy.sh $GAME"
