# AIR (Steam) → iOS 移植项目

把 **AIR**（Key / VISUAL ARTS，Steam 版 AppID 2983250，**LUCA System** 引擎）移植到 iOS。

采用 **Ren'Py 转译路线**：把原引擎的字节码离线转译为 Ren'Py 剧本，用 Ren'Py 的 iOS 打包能力出成品。

> 本仓库只含**代码与方案**。游戏资产（2.6 GB 原始数据 / 1.8 GB 成品资源）**不进仓库**，需自备正版数据。

## 当前状态

`game/` 已是**完整可运行的 Ren'Py 游戏**：

| 内容 | 数量 | 体积 |
|---|---|---|
| 剧本场景 | 26 个 `.rpy` | 11 MB |
| 对白 | **49,013 段** | — |
| 选项菜单 | 124 个 | — |
| 图像 | 2,289 张 WebP | 81 MB |
| 语音 | 25,108 条 Ogg | 451 MB |
| BGM / SE | 24 首 / 94 个 | 69 MB |
| OP 影片 | 6 个 HEVC MP4 | 38 MB |
| **合计** | — | **650 MB** |

体积经两轮优化从 1.8 GB 压到 650 MB：见下方「体积优化」。

运行：

```bash
./renpy-sdk/renpy-8.6.2-sdk/renpy.sh ./game
```

## 技术链路

```
SCRIPT.PAK ──[lucksystem]──► 反编译字节码 ──[script2rpy.py]──► Ren'Py .rpy
image/*.PAK ──[CZ 解码]──► PNG ──[to_webp.py]──► WebP (14% 原始体积)
voice/*.PAK ──► Ogg ──(原生支持，直接使用)
movie/*.webm ──[ffmpeg]──► HEVC MP4 (iOS 兼容 hvc1)
```

### 关键突破

**修复了 LuckSystem 的 gpython 路径解析 bug**。`resolveRunPath` 对绝对路径错误地做了 `path.Join`，导致 Python 插件永远加载失败、所有 opcode 参数导出为空。修复后完整参数成功导出：

```
MESSAGE (6673, "@洗濯物@「おはよーっ」", "@Laundry@❝Good morning!❞", "@脏衣服@“早上好～”")
```

同时发现 `MESSAGE` 的首个隐藏参数就是 **VOICE.PAK 的 entry id**，语音链路得以完整对接。

### 踩过的坑

| 问题 | 根因 | 修法 |
|---|---|---|
| 所有 opcode 参数为空 | gpython 路径 bug | 打补丁重新编译 |
| `SELECT` 选项是 UTF-16 码点 | 用了改坏的插件 | 换回原版 `AIR.py` |
| 语音引用为 0 | 原插件不导出首参数 | 用 `AIR_VOICE.py` |
| 菜单块缩进错误 | `emit()` 已加缩进，字符串又带空格 | 统一用 `indent` 参数 |
| `voice/voice/x.ogg.ogg` | 与 `config.voice_filename_format` 重复拼接 | 只输出 ID |
| BGM/SE 文件找不到 | 脚本用引擎顺序号，PAK 用 entry id | 顺序映射建别名 |
| GUI 启动崩溃 | SDK 模板缺按钮图 | 程序化生成 |

## 质量门禁

GitHub Actions（`.github/workflows/ci.yml`）三个 job：

| Job | 内容 |
|---|---|
| `lint` | ruff 检查 `tools/` 和 `tests/` |
| `test` | 43 个 pytest 单元测试（合成夹具，无游戏原文） |
| `renpy-lint` | 下载 SDK 跑官方 lint，验证 `.rpy` 语法 |

**CI 不接触任何游戏资产** —— 资产在 `.gitignore` 里，CI 只验证代码正确性。

本地验证：

```bash
python3 -m pytest tests/ -q
ruff check tools/ tests/
./renpy-sdk/renpy-8.6.2-sdk/renpy.sh ./game lint
```

## 从零重建

```bash
# 1. 解包正版数据到 extract/AIR-P2P/files/
unrar x AIR-P2P.rar extract/

# 2. 构建 lucksystem
cd tools/LuckSystem && go build -o ../lucksystem . && cd ../..

# 3. 一键重建
./build.sh
```

详见 [docs/BUILD.md](docs/BUILD.md)。

## 文档

- [docs/RENPY_PLAN.md](docs/RENPY_PLAN.md) — Ren'Py 转译方案与 opcode 映射表
- [docs/PORTING_PLAN.md](docs/PORTING_PLAN.md) — Swift 原生重写路线（备选）
- [docs/BUILD.md](docs/BUILD.md) — 构建细节与已知限制

## iOS 打包

**需要 macOS + Xcode**（Ren'Py 的硬性要求）：

1. Ren'Py Launcher → `iOS` → `Create Xcode Project`
2. Xcode 设置 Bundle ID 与签名
3. 真机运行 / TestFlight

注意：Ren'Py 官方将 iOS 支持定位为 "work in progress"，默认 UI 需按苹果规范调整。

## 已知限制

1. 立绘差分合成未实现（722 张 CHARCG 按 ID 直接显示）
2. 转场效果简化（原引擎的 sepia/tone/mask 未逐一还原）
3. 2 张 PARTS 特殊图解码失败，已移除
4. 变量系统 `V[]` 语义未完全验证

## 版权

AIR 及相关素材版权归 **VISUAL ARTS / Key** 所有。本项目仅作格式研究与个人移植，不提供任何游戏资源。上架 App Store 需取得版权方授权。

## 参考

- [LuckSystem](https://github.com/wetor/LuckSystem) — LUCA System 脚本/图像/PAK 工具
- [lbee-utils](https://github.com/G2-Games/lbee-utils) — CZ 格式参考实现
- [Ren'Py iOS 文档](https://www.renpy.org/doc/html/ios.html)

## 体积优化

从 1.8 GB 压到 650 MB（-64%），两处关键优化：

### 1. 消除重复打包（1.8 GB → 1.6 GB）

音频按 PAK 的 entry id 建立别名时用了硬链接。硬链接在本地不占额外空间，
但 `ios_populate` 打包会把每个文件名当作独立文件写入，同一份数据被压两遍：

| 目录 | 修复前 | 修复后 |
|---|---|---|
| `voice` | 50,207 个文件 | 25,108 |
| `music` | 52 | 24 |
| `se` | 192 | 94 |

修法：`build.sh` 里改用 `os.rename()` 重命名而非 `os.link()` 建别名，
并加兜底清理删除任何非 `<数字>.ogg` 的残留。

### 2. 音频重编码（1.6 GB → 650 MB）

原盘码率虚高，对 galgame 语音完全没必要：

| 类型 | 原始码率 | 重编码 | 压缩率 |
|---|---|---|---|
| 语音 | 160 kbps 单声道 | Vorbis q0 / 44.1 kHz 单声道 | 37% |
| BGM | 320 kbps 立体声 | Vorbis q4 / 44.1 kHz | 43% |
| SE | 320 kbps 立体声 | Vorbis q4 / 44.1 kHz | 42% |

收益：语音 1.3 GB → 451 MB，BGM 136 MB → 58 MB，SE 27 MB → 11 MB。

重编码耗时较长（25k 文件约 2 小时），`build.sh` 里可用 `SKIP_AUDIO_ENCODE=1` 跳过。
