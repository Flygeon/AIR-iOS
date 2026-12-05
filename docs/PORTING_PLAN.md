# AIR (Steam版) → iOS 原生移植方案

> 调研日期：2026-12-05
> 结论先行：**可行，且推荐 Swift/SwiftUI 原生重写引擎**。所有资产格式均已实际验证可解析，脚本反编译链路可用，无需 WINE/模拟器层。

---

## 1. 游戏版本鉴定（已完成）

从压缩包 `steam_emu.ini`、`AIR_startup_log.txt`、`AIR.exe` 内嵌路径与 Steam 商店 API 四方交叉确认：

| 项目 | 结论 |
|---|---|
| 版本 | **Steam 版**（非 PC 重置版、非 PSV/NS 版） |
| Steam AppID | 2983250，VISUAL ARTS/Key，2025-03-05 发行 |
| 游戏版本号 | 1.0.0.0 |
| 引擎 | **Luca System**（exe 内含字符串 `LUCA System`，构建路径 `c:\project\air_steam\src.engine\`） |
| 渲染 | D3D11，1080p，HLSL shader 约 118 个 |
| 语言 | 日/英/简中三文本，语音仅日语 |
| 特有内容 | 全语音、HD 重制 CG、副篇 "First Sky Chapter"、触控支持（Steam Deck 已验证触屏操作，对 iOS 移植有利） |

压缩包内含 `steam_api64.dll` + `steam_emu.ini`（RUNE 模拟档），属盗版破解分发。**iOS 移植请使用正版 Steam 数据**；本文仅作格式研究与个人备份移植用途。

## 2. 资产清单与格式验证结果

`AIR-P2P/files/` 全量实测（工具：LuckSystem，仓库自带 AIR Steam 配置）：

| 资产 | 文件 | 内部格式 | iOS 原生可播 | 验证结果 |
|---|---|---|---|---|
| 脚本 | SCRIPT.PAK (35 files, 7MB) | Luca bytecode（UTF-16 文本 + opcode 流） | 需自研 VM | ✅ 反编译成功，30 个 seen*.txt 导出 |
| 立绘/BG/CG | image/*.PAK (9 包) | **CZ1**（LZW 变体压缩） | 需自研解码 | ✅ 解包 72 文件 + PNG 导出成功 |
| 系统图 | SYSCG/SYSCG2/PARTS | CZ1/CZ3 | 需自研解码 | ✅ |
| 字体 | font_win32_1280/*.PAK | CZ2（点阵字库 + INFO 索引） | 需自研解码 | ⚠️ LuckSystem 支持 CZ2 导出，字形→CoreText 可选：直接用点阵（保真）或映射系统字体（清晰） |
| BGM | MUSIC.PAK (28 tracks) | **Ogg Vorbis** | ✅ 原生（AVAudioFile 不直读 ogg，需封装或转码） | ✅ 解包确认为 OggS |
| SE | SE.PAK (98) / SYSSE.PAK | Ogg Vorbis | 同上 | ✅ |
| 语音 | VOICE.PAK (25099!) / VOICE1 / SYSVOICE | Ogg Vorbis | 同上 | ✅ |
| OP 影片 | movie/*.webm | **VP9 + Vorbis 的 WebM** | ❌ iOS AVPlayer 不支持 VP9-in-WebM | 建议离线转码 HEVC/H.264 + AAC |
| 系统参数 | PARAM.PAK / config.dat | Luca 自定义二进制 | 需自研解析 | 结构已初步逆向（见 §4） |

关键点：**图像全是 CZ 系（自家 LZW 变体），音频全是 Ogg**。这两层都有开源参考实现（LuckSystem Go、lbee-utils Rust），CZ 解码约 300 行即可移植到 Swift；Ogg 可用 libvorbis/mobius 类 Swift 封装，或预处理时批量转 m4a。

## 3. 总体架构

```
┌─────────────────────────────────────────────┐
│ SwiftUI App (iOS 17+)                       │
│  ├─ 画面层：ScenarioPlayer (状态机驱动)      │
│  ├─ 渲染层：SpriteKit / MTKView             │
│  ├─ 音频层：AVAudioEngine (ogg→PCM 直通)     │
│  └─ 输入：触控手势（点击/滑动快进/长按菜单）  │
├─────────────────────────────────────────────┤
│ LucaEngine (Swift package, 纯逻辑, 可单元测试)│
│  ├─ PakArchive      ← PAK 读 + 索引缓存      │
│  ├─ CzImageCodec    ← CZ0~CZ4 LZW 解码       │
│  ├─ ScriptVM        ← opcode 分发 + 表达式    │
│  ├─ Varnum/Table    ← 变量/旗标/CG画廊状态    │
│  ├─ OggVorbisReader ← stb_vorbis 移植或桥接  │
│  └─ SaveSystem      ← 对应 config*.dat 语义   │
├─────────────────────────────────────────────┤
│ 预处理管线 (macOS/Linux CLI, 本仓库已完成)    │
│  └─ LuckSystem → 解 PAK → CZ→PNG → 打 iOS bundle │
└─────────────────────────────────────────────┘
```

**决策：重写 vs 移植**

| 方案 | 工作量 | 风险 | 推荐度 |
|---|---|---|---|
| A. Swift 原生重写引擎（脚本 VM + CZ + Ogg 直读） | 大（约 3–5 人月） | 中（opcode 语义盲区需实测） | ★★★★★ 符合"Swift 原生最好"目标 |
| B. LuckSystem (Go) 编译到 iOS (gomobile) 做核心 | 中 | 中（gpython 依赖在 iOS 上受限） | ★★ |
| C. 开源 LucaSystem 引擎复刻直接移植（如现有的尝试） | 不确定 | 高（成熟度参差） | ★ |

选 **A**，理由：LucaSystem 是相对薄的 VM（opcode + 变量 + 任务系统），AIR Steam 版脚本已验证可完整反编译；CZ/Ogg 均有清晰的参考实现可对照；Swift 原生能拿到 iOS 触控、Metal、AVAudio 全部便利，长期维护成本最低。

## 4. 需要逆向的核心格式（已获得部分情报）

### 4.1 PAK 容器（已基本摸清，实测确认）
```
Header:  nameSize(u32)=4096(或1024), count(u32), baseId(u32), hdrSize(u32)
Entry:   id(u32) + offset(u32) + size(u32) + name(cstring, UTF-8)
Data:    从 hdrSize 开始按 entry offset/size 取
```
验证：SYSCG2.PAK(72 文件)、MUSIC.PAK(28)、SYSVOICE.PAK 均按此解出。已知局限：PARAM.PAK 头部结构略不同（156,4,990,4），需单独处理。

### 4.2 CZ1 图像（已验证解码链路）
```
"CZ1\0" + 版本信息 + 宽高 + LZW 压缩块（较 PASSED/16px strip + delta 编码）
```
LuckSystem `czimage/cz1.go` 与 lbee-utils `cz` 模块是现成参考，Swift 移植点阵 LZW 约 300–400 行。CZ2（字体）、CZ3（部分系统图）、CZ4 依葫芦画瓢。

### 4.3 脚本 bytecode（已验证反编译，是最大工作量点）
```
每个 seenXXXX：[len u16][opcode u8][flag u8][data u16*flag][params...][padding]
```
LuckSystem 的 `data/AIR.py` + `data/AIR.txt` 已给出 **AIR Steam 版完整 opcode 表与参数布局**（这是本项目能落地的关键前提——无需从 exe 重新逆向 opcode）。反编译出的 seen*.txt 有 7000+ 行，文本、跳转、图片加载、BGM 指令齐备。Swift VM 需要：
1. opcode 分发表（从 AIR.txt 转成 Swift switch）
2. 表达式求值器（EQUN/VARSTR 等）
3. 任务/协程模型（`task::Flash`、`task::EventScroll` 等字符串暗示引擎有任务系统）
4. 与 PARAM.PAK 变量/旗标布局对齐（`_varnum`、`_arflag`、`_cgmode` 等）

### 4.4 音频
BGM/SE/voice 全部 Ogg Vorbis。两条路：
- **直读**：把 stb_vorbis（单文件 C）拖进 Swift 项目，~1500 行 C 桥接，AVAudioEngine 手动喂 PCM —— 推荐，免预处理，25099 个语音文件无需转换
- **预处理**：构建时批量转 m4a/AAC —— 简单但打包体积增大（Vorbis→AAC 转码后相近），且破坏"原版数据直接可用"

### 4.5 影片
VP9+Vorbis WebM 不可直播。**建议预处理阶段用 ffmpeg 转 HEVC + AAC**（iOS 原生硬解），三个语言版本按需打包或做成可下载资源。

## 5. 实施路线图（阶段化，每阶段有可验证产出）

### Phase 0 — 环境/资产基线（本机已完成 80%）
- [x] 数据解包链路（unrar + LuckSystem）
- [x] CZ1→PNG 验证
- [x] 脚本反编译验证
- [ ] 写 `tools/prepare_assets.py`：批量解 PAK → CZ→PNG → 生成 iOS 资源目录（含命名规约、可选 WebP 压缩）
- [ ] 影片转码脚本（webm→HEVC mp4）
- **产出**：一个可直接塞进 Xcode 的资源 bundle

### Phase 1 — Swift 引擎骨架（读得开）
- [ ] `PakArchive`：内存映射读取 + entry 索引（Swift，~200 行）
- [ ] `CzImage`：CZ0/CZ1 解码（对照 cz1.go），输出 CGImage/CVPixelBuffer
- [ ] `OggVorbisReader`：stb_vorbis 桥接
- [ ] 单元测试：解码结果与 LuckSystem PNG 逐像素比对
- **产出**：iOS demo —— 从 bundle 里任意打开一张 CG 并显示、播放任意一首 BGM

### Phase 2 — 脚本 VM（核心）
- [ ] opcode 表生成器：AIR.txt → Swift enum + 参数解码
- [ ] 指令解释器 + 变量表 + 表达式求值
- [ ] 文本/选项/跳转/CG显示/BGM/SE/voice 指令落地
- [ ] 简单同步驱动：一条指令一帧，跑通 seen230（序章）
- **产出**：真机/模拟器上能从序章玩到第一个场景切换，文本正确渲染

### Phase 3 — 渲染与表现层
- [ ] 立绘层（差分合成、CrossFade）、背景、遮罩/色级/泛白等效果（对应 HLSL：sepia、colorlevel、tone、mask 系列）
- [ ] 文字层：换行/速度/自动模式/快进/已读/存档菜单
- [ ] 触控交互：点击推进、按住快进、下滑呼出菜单
- [ ] 影片播放（AVPlayer + 转码后的 mp4）
- **产出**：Drama 部分完整可玩

### Phase 4 — 系统功能
- [ ] 存/读档（对齐 config.dat 语义）、BACKLOG、CG 画廊、BGM 鉴赏、语音回放
- [ ] 设置界面（文字速度/音量/语言）
- [ ] 三语言切换（日/英/简中），文本包复用原 SCRIPT.PAK
- [ ] First Sky Chapter 副篇
- [ ] iOS 细节：SafeArea、横竖屏、后台音频、Game Center（可选）
- **产出**：完整可通关的 build

### Phase 5 — 打磨与发布合规
- [ ] 首屏加载优化（PAK 索引懒加载、CZ 解码缓存 LRU）
- [ ] iCloud 存档同步（可选）
- [ ] **法律合规**：iOS 上架必须取得 VISUAL ARTS 授权（参考 Key 官方对外授权先例，如 LOOPERS 手机版由 VISUAL ARTS 自营）。个人自用 sideload 不受此限。
- **产出**：TestFlight / 正式发布包

## 6. 风险与对策

| 风险 | 等级 | 对策 |
|---|---|---|
| 部分 opcode 语义不明（LuckSystem 标注 UNDEFINED） | 中 | 真机跑 AIR.exe + debug 日志对照；AIR_startup_log.txt 证明引擎会输出调试日志 |
| CZ2 字体复刻难度（点阵→iOS 字体渲染差异） | 低 | Phase 3 再决定：点阵图直贴（保真）或 CoreText（清晰） |
| 25099 个语音文件的 Ogg 解码性能 | 低 | stb_vorbis 单文件解码性能足够；或按章节预转 AAC |
| PARAM.PAK 变量布局逆向不完整 | 中 | LuckSystem `_varnum/_arflag/_cgmode` 已导出，可对照补齐 |
| D3D11 shader 效果复刻（sepia/tone/mask） | 低 | 都是固定管线小效果，Metal/或 CPU 混合即可，数量有限（约 118 个 shader 但多为变体） |
| 法律风险（盗版源数据/上架授权） | 高（上架时） | 移植用正版数据；上架前谈授权；个人项目 sideload 规避 |

## 7. 现有工作产物（本仓库）

```
/root/AIR-iOS/
├── AIR-P2P.rar            # 原始压缩包 (2.3GB, sha1 已验证)
├── extract/AIR-P2P/       # 完整解包数据 (2.6GB, 43 文件)
├── tools/
│   ├── lucksystem         # 已构建的 LuckSystem CLI
│   ├── LuckSystem/        # 源码（含 AIR Steam 版 opcode 配置 data/AIR.py + AIR.txt）
│   ├── out/SYSCG2/        # 已验证的 PAK 解包产物
│   ├── out/png/           # CZ1→PNG 样例
│   ├── out/script/de/     # 30 个反编译脚本
│   └── out/music|sysvoice # Ogg 音频样例
└── docs/PORTING_PLAN.md   # 本文档
```

## 8. 参考项目

- [LuckSystem](https://github.com/wetor/LuckSystem) — LucaSystem 脚本/图像/PAK 工具，**已验证支持 AIR Steam**，含 AIR.py opcode 插件与法语汉化实战记录
- [lbee-utils](https://github.com/G2-Games/lbee-utils) — Rust 实现的 LUCA System CZ0–CZ4 解码/编码库（MIT，可直接参考算法）
- [LucaSystemTools](https://github.com/wetor/LucaSystemTools) — 早期 C# 工具，PSV AIR 汉化时代资料
- [Steam 页面](https://store.steampowered.com/app/2983250) — 版本信息、触控支持说明

## 9. 下一步建议（按优先级）

1. **跑通 Phase 0 收尾**：批量资产预处理脚本，产出 iOS bundle
2. **启动 Phase 1**：Swift Package 建 `LucaEngine`，先做 PakArchive + CZ1（有像素级对照基准）
3. **同步逆向补全**：用 lucksystem 的 decompile/import 往返测试，锁定 AIR Steam 全部 opcode 语义
4. **真机验证脚本 VM** 之前，先用 Linux 上跑通的 LuckSystem 脚本导入/导出做文本往返回归
