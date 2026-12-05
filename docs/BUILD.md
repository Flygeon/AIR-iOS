# 构建与运行指南

## 产物状态

`game/` 目录已是一个**完整可运行的 Ren'Py 游戏**：

| 内容 | 数量 | 体积 |
|---|---|---|
| 剧本场景 | 26 个 `.rpy` | 11 MB |
| 对白 | 49,013 段 | — |
| 选项菜单 | 124 个 | — |
| 图像 | 2,289 张 WebP | 81 MB |
| 语音 | 25,108 条 Ogg | 1.3 GB |
| BGM | 24 首 | 301 MB |
| SE | 94 个 | 55 MB |
| **合计** | — | **1.8 GB** |

## 运行（桌面验证）

```bash
./renpy-sdk/renpy-8.6.2-sdk/renpy.sh ./game
```

## 打包 iOS

需要 **macOS + Xcode**（Ren'Py 的硬性要求）：

1. 用 Ren'Py Launcher 打开本项目的 `game/` 所在目录
2. Launcher → `iOS` → `Create Xcode Project`
3. Xcode 中设置 Bundle ID、签名团队
4. 真机运行 / TestFlight

## 从零重建

前提：正版 Steam 数据已解包到 `extract/AIR-P2P/files/`。

```bash
# 0. 准备工具
cd tools/LuckSystem && go build -o ../lucksystem .   # 需要 Go 1.16+
cd ../..

# 1. 一键重建（解包 → 转译 → 转换 → 校验）
./build.sh

# 或分步执行
./build.sh --skip-assets    # 只重跑脚本转译，不动资产
```

## 解包原始数据

```bash
# RAR（unrar 可解，7z 不支持该 RAR5 压缩方法）
unrar x AIR-P2P.rar extract/
```

## 管线架构

```
AIR-P2P.rar
    │  unrar
    ▼
extract/AIR-P2P/files/
    ├── SCRIPT.PAK ──[lucksystem script decompile]──► out/script/final/*.txt
    │                                                      │
    │                                        [script2rpy.py]
    │                                                      ▼
    │                                              game/script/*.rpy
    │
    ├── image/*.PAK ──[pak extract]──► CZ ──[image export]──► PNG
    │                                            │
    │                                      [to_webp.py]
    │                                            ▼
    │                                    game/images/*.webp
    │
    ├── voice/VOICE.PAK ──[pak extract]──► Ogg ──(直接复制)──► game/voice/<id>.ogg
    ├── music/MUSIC.PAK ──[pak extract]──► Ogg ──(顺序映射)──► game/music/<id>.ogg
    ├── se/SE.PAK       ──[pak extract]──► Ogg ──(顺序映射)──► game/se/<id>.ogg
    └── movie/*.webm    ──[ffmpeg]──► HEVC MP4 ────────────► game/movie/*.mp4
```

## 关键技术细节

### 脚本反编译
LuckSystem 依赖的 gpython 库有路径解析 bug（`resolveRunPath` 对绝对路径错误地做 `path.Join`），
导致 Python 插件加载失败、所有 opcode 参数导出为空。修复后需用 `--game AIR` 显式指定游戏。

### 语音 ID 映射
`MESSAGE` 指令的首个参数是 VOICE.PAK 的 entry id（1–25099），
原版插件标为不导出；改用 `AIR_VOICE.py` 插件可导出。

### BGM / SE 的 ID 语义
脚本引用的不是 PAK 的 entry id（如 BGM 用 34465–34492，PAK 里是 100001–100028），
而是引擎内部的顺序编号。构建脚本按**顺序映射**建立别名。

### 图像 ID
PAK 的 entry 自带 id 字段（BGCG 从 1、EVENTCG 从 1001、CHARCG 从 10001…），
这是引擎实际使用的编号，`gen_id_map.py` 直接读取，不做文件名排序推断。

## 质量门禁

```bash
python3 -m pytest tests/ -q        # 43 个单元测试
ruff check tools/ tests/           # 代码规范
./renpy-sdk/renpy-8.6.2-sdk/renpy.sh ./game lint   # Ren'Py 语法
```

## 已知限制

1. **立绘差分合成未实现**：CHARCG 的 722 张图按 ID 直接显示，不做图层叠加
2. **转场效果简化**：原引擎的 FADE/sepia/tone/mask 等效果未逐一还原
3. **2 张 PARTS 特殊图解码失败**（0 字节），已从定义中移除
4. **65000/65001** 在语音包里却被当背景用，降级为纯色
5. **变量系统**：`V[]` 数组直接对应 AIR 的整数变量 ID，但部分语义未验证
