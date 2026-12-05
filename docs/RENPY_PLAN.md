# AIR (Steam版) → iOS / Ren'Py 移植方案

> 调研日期：2026-12-05
> 前提：已完成版本鉴定与全链路格式验证（见 `PORTING_PLAN.md`）
> 结论先行：**Ren'Py 路线比 Swift 原生重写快一个数量级，且更适合 iOS**。核心工作量从"重写引擎+VM"降为"写一个转译器 + 一套 UI"。推荐作为首选路线。

---

## 1. 为什么 Ren'Py 路线更优

| 维度 | Swift 原生重写 | Ren'Py 转译 |
|---|---|---|
| 引擎/VM | 从零实现 opcode 解释器 | **不需要**，Ren'Py 就是 VN 引擎 |
| 脚本 | 手写 VM + 表达式求值 | **离线转译为 .rpy**（一次性脚本） |
| 图像 | 自研 CZ1 解码 | 离线批量转 PNG/WebP |
| 音频 | stb_vorbis 桥接 | **原生支持 Ogg Vorbis** |
| 存档/回放/CG画廊/设置 | 全部自研 | **内置**（save/load、rollback、history、gallery、music room） |
| 文本渲染/中日文字体 | 自研 | 内置（可挂系统字体） |
| iOS 打包 | 自建 Xcode 工程 | 官方 `Create Xcode Project` + Xcode |
| 预估工作量 | 3–5 人月 | **3–5 周** |
| 主要风险 | opcode 语义盲区、性能 | 转译保真度、Ren'Py iOS 是"半成品" |

Ren'Py 官方对 iOS 的定位是 [work in progress](https://www.renpy.org/doc/html/ios.html)：可以上架 App Store，但默认 UI 不符合苹果规范需改造；且必须在 Mac 上用 Xcode 打包。这是**唯一硬约束**——你需要一台 Mac。

## 2. 已完成的可行性验证（实测）

### 2.1 脚本完整导出 —— 关键突破
修复了 LuckSystem 依赖的 gpython 库的一个路径解析 bug（`resolveRunPath` 对绝对路径错误地做了 `path.Join`），之后 `AIR.py` 插件正常加载，**全部 opcode 参数成功导出**：

```
MESSAGE (6673, "@洗濯物@「おはよーっ」", "@Laundry@❝Good morning!❞", "@脏衣服@“早上好～”")
MESSAGE (0, "大量の洗濯物が…", "I rub my eyes…", "揉着惺忪的睡眼…")
SELECT ("女の子を追う$dじっとしている", "Follow the girl$dStay still", "跟上女孩子$d站着不动")
IMAGELOAD (0, 65001)
BGM (34470, 1)
JUMP ("seen203")
```

**这是 Ren'Py 方案成立的前提**：文本、跳转、资源 ID、语音 ID 全部结构化可得。

### 2.2 导出规模统计
| 项目 | 数量 |
|---|---|
| 脚本文件 | 30 个（seen163…seen800 + 数据表） |
| 总指令行 | 155,559 |
| **对白（MESSAGE）** | **48,546 条**（日/英/中三语） |
| 带语音的对白 | 24,810 条 |
| 选项（SELECT） | 119 组 |
| 图片加载（IMAGELOAD） | 11,487 次 / 403 个唯一资源 |
| BGM 调用 | 1,180 次（28 首曲目） |
| SE 调用 | 872 次（98 个音效） |
| 实际使用 opcode | **38 个**（AIR.txt 定义 139 个，无 UNDEFINED 遗漏） |

38 个 opcode 的完整清单：
`ARFLAGSET BGM BGM_WAIT_FADE CLOSE_WINDOW DIALOG DRAW END EQU EQUN FADE FFSTOP GOTO HAIKEI_SET IFN IMAGELOAD INIT JUMP JUMPPOINT LOG_BEGIN LOG_END MESSAGE MOVE MOVIE SE SELECT SETBGMFLAG SETCGFLAG SHAKELIST SHAKELIST_SET STARTUP_BETGIN STARTUP_END STOP TASK TROPHY VARSTR VARSTR_SET WAIT WAIT_COUNT`

### 2.3 语音映射 —— 已确认
`MESSAGE` 的第一个参数（AIR.py 里被 `read_uint16(False)` 隐藏）就是 **VOICE.PAK 的 entry id**，1:1 对应：

```
index,id,offset,size,name
0,1,729088,10724,16300048     ← MESSAGE(1, ...) 对应此条
1,2,741376,25682,16300054
```

VOICE.PAK 共 25,099 条，导出为 Ogg Vorbis。Ren'Py 的 `voice` 语句可直接对接。

### 2.4 角色名标记
文本内嵌 `@角色名@` 前缀，三语各一套（如 `@往人@` / `@Yukito@` / `@观铃@` / `@Misuzu@`），转译时自动映射为 Ren'Py 的 `Character` 对象。

### 2.5 资源格式与 Ren'Py 兼容性
| 资产 | 原格式 | Ren'Py 处理 |
|---|---|---|
| 图像 | CZ1（LZW 变体） | 离线转 PNG/WebP（LuckSystem `image export`，已实测成功） |
| BGM/SE/语音 | Ogg Vorbis | **原生支持，零转换** |
| 影片 | VP9+Vorbis WebM | **需转码**：Ren'Py/iOS 走 AVPlayer，需 H.264/HEVC + AAC |
| 字体 | CZ2 点阵 | 直接用 iOS 系统字体（思源/黑体），或转 TTF 子集 |

## 3. 总体架构

```
┌──────────────────────────────────────────────┐
│ 离线转译管线（Python，跑在 Linux/Mac，一次性）  │
│  ① LuckSystem 解 PAK + 反编译脚本             │
│  ② CZ1 → PNG/WebP（含裁切、缩放优化）          │
│  ③ webm → mp4（H.264/HEVC + AAC）             │
│  ④ script2rpy.py：字节码 → .rpy               │
│  ⑤ 生成 assets.rpa + 字体 + 三语翻译表         │
└──────────────────────────────────────────────┘
                    ↓ 产出 Ren'Py 项目
┌──────────────────────────────────────────────┐
│ Ren'Py 项目 (game/)                          │
│  ├─ script/*.rpy      自动生成的剧情           │
│  ├─ images/           转好的 CG/立绘/背景      │
│  ├─ audio/            Ogg 原样 + 转码影片      │
│  ├─ gui/              自定义 UI（AIR 风格）    │
│  ├─ tl/japanese|english|schinese/  三语翻译    │
│  └─ screens.rpy       移动端适配（大按钮）      │
└──────────────────────────────────────────────┘
                    ↓ Ren'Py Launcher
┌──────────────────────────────────────────────┐
│ Create Xcode Project → Xcode → iPhone/iPad   │
└──────────────────────────────────────────────┘
```

**关键设计：不做运行时解释器。** 把 38 个 opcode 全部在离线阶段翻译成 Ren'Py 语句，产物是纯 `.rpy`。这样：
- 运行时零额外开销
- 可以直接用 Ren'Py 编辑器改剧情
- 出问题时可读可调试（不是黑盒 VM）

## 4. Opcode → Ren'Py 语句映射

这是整个方案的核心表。38 个指令分五类：

### 4.1 对白与文本
| AIR opcode | Ren'Py 语句 |
|---|---|
| `MESSAGE (vid, jp, en, zh)` | `voice "voice/<vid>.ogg"` + `char "文本"` |
| `DIALOG (...)` | 同上（对话框特化） |
| `SELECT (opts...)` | `menu:` + 各选项分支 |
| `LOG_BEGIN/LOG_END` | 忽略（Ren'Py 自动维护 history） |
| `CLOSE_WINDOW` | `window hide` |
| `MESSAGE_CLEAR/WAIT/AR_SET` | 忽略或 `with None` |

### 4.2 图像与场景
| AIR opcode | Ren'Py 语句 |
|---|---|
| `IMAGELOAD (layer, id)` | `show` / `scene` 表达式 |
| `HAIKEI_SET (bg)` | `scene bg_<id>` |
| `DRAW (...)` | `show` 或 `with dissolve` |
| `FADE (t)` | `with Dissolve(t)` / `Fade` |
| `MOVE (...)` | `transform`（ATL 动画） |
| `INIT (...)` | 初始化状态，通常可折叠 |
| `SHAKELIST/SHAKELIST_SET` | `transform shake`（自定义 ATL） |
| `ARFLAGSET / SETCGFLAG / SETBGMFLAG` | `$ persistent.xxx = True`（画廊/成就解锁） |

### 4.3 音频
| AIR opcode | Ren'Py 语句 |
|---|---|
| `BGM (id, fade)` | `play music "audio/<id>.ogg" fadein/fadeout` |
| `BGM_WAIT_FADE` | `stop music fadeout` |
| `SE (id)` | `play sound "audio/se/<id>.ogg"` |
| `STOP / FFSTOP` | `stop sound` / `stop music` |

### 4.4 控制流
| AIR opcode | Ren'Py 语句 |
|---|---|
| `GOTO / JUMP / JUMPPOINT` | `label` + `jump` |
| `IFN / IFY / EQU / EQUN` | `if` / `$ var = ...` |
| `EQU / ADD / SUB / MUL / DIV / MOD / AND / OR / RANDOM` | `$ var = ...`（Python 表达式） |
| `VARSTR / VARSTR_SET / VARSTR_ADD` | `$ var_str = "..."` |
| `END` | `return` |
| `WAIT / WAIT_COUNT` | `pause` / `$ renpy.pause()` |
| `STARTUP_BETGIN/END` | 转译为 label 边界 |
| `TASK / MOVIE / TROPHY` | 特殊处理（见 §6 风险） |

### 4.5 转译器伪代码
```python
def translate(codes, scene_id):
    out = [f"label {scene_id}:"]
    for i, c in enumerate(codes):
        if c.op == "MESSAGE":
            vid, jp, en, zh = c.args
            if vid: out.append(f'    voice "voice/{vid}.ogg"')
            speaker, text = split_char_tag(jp)      # @往人@ → speaker="yukito"
            out.append(f'    {speaker} "{escape(text)}"')
        elif c.op == "SELECT":
            out.append("    menu:")
            for opt in c.args[0].split("$d"):
                out.append(f'        "{opt}":')
                out.append(f'            jump {c.label_for(opt)}')
        elif c.op == "IMAGELOAD":
            layer, img_id = c.args
            out.append(f'    show {img_name(img_id)}')
        elif c.op == "GOTO":
            out.append(f'    jump {c.target_label}')
        elif c.op == "IFN":
            out.append(f'    if not ({expr(c)}):')
            out.append(f'        jump {c.target_label}')
        # ... 其余按表展开
    return out
```

## 5. 实施路线图

### Phase 0 — 转译管线（1 周）
- [x] LuckSystem 构建 + gpython 路径 bug 修复（**已完成**）
- [x] 脚本完整导出（**已完成**，含语音 ID）
- [ ] `extract_assets.py`：批量 PAK → 目录（图像/音频/影片分门别类）
- [ ] `cz2png.py`：CZ1 → PNG，按 ID 命名（`bg_001.png`、`char_10001.png`）
- [ ] `webm2mp4.py`：ffmpeg 转码（VP9→HEVC，Vorbis→AAC）
- **产出**：`assets/` 目录，图像/音频/影片就绪

### Phase 1 — 脚本转译器（1–1.5 周）
- [ ] `script2rpy.py`：38 个 opcode 的映射表 + 表达式翻译
- [ ] 跳转标签解析（`GOTO` 位置 → `label` 名）
- [ ] 角色名映射表（`@往人@`/`@Yukito@` → `yukito`）
- [ ] 三语文本分流：日文进 `script/`，英/中进 `tl/english/`、`tl/schinese/`
- [ ] 语法校验：`renpy lint` 零错误
- **产出**：可运行的 `.rpy` 项目，能跑到第一个场景

### Phase 2 — 视听层还原（1 周）
- [ ] 背景/立绘图层序（`IMAGELOAD` 的 layer 参数语义）
- [ ] 立绘差分合成（CHARCG 的 722 个资源）
- [ ] 转场效果（FADE/sepia/tone/mask → Ren'Py `matrixcolor` / `Dissolve`）
- [ ] 语音播放（`voice` + `voice_sustain`）
- [ ] 影片播放（`renpy.movie_cutscene`）
- **产出**：序章到第一个场景切换，视听正确

### Phase 3 — UI 与移动端（1 周）
- [ ] AIR 风格 GUI（对话框、菜单、选项按钮）
- [ ] 移动端适配：大触控区、横竖屏、SafeArea
- [ ] 内置功能接线：存档/读档/回放/CG画廊/BGM鉴赏/语音回放
- [ ] 设置项：文字速度/音量/语言切换
- **产出**：完整可玩，触屏操作顺手

### Phase 4 — iOS 打包（3–5 天）
- [ ] 装 Ren'Py SDK + Xcode（**需 Mac**）
- [ ] `Create Xcode Project` → 改 Bundle ID/图标/启动图
- [ ] 签名 → 真机测试 → TestFlight
- [ ] 性能调优：资源预加载、`.rpa` 归档、图片压缩（WebP）
- **产出**：可安装的 iOS App

### Phase 5 — 收尾
- [ ] First Sky Chapter 副篇
- [ ] 成就系统（对应 TROPHY）
- [ ] 三语完整性回归
- [ ] 法律合规确认（见 §7）

**总工期：约 4–5 周**（单人，含调试）

## 6. 风险与对策

| 风险 | 等级 | 对策 |
|---|---|---|
| **Ren'Py iOS 是"半成品"** | 高 | 官方明说默认 UI 不符苹果规范；需自行改 UI（Phase 3 已列）。已有商业游戏成功上架先例 |
| **必须 Mac + Xcode** | 高（硬约束） | 无法绕过。无 Mac 则只能走 Android/桌面，或租用 Mac 云主机 |
| 转译保真度（TASK/MOVIE/TROPHY 语义不明） | 中 | 这 3 个 opcode 用量少；TASK 疑似协程/事件，MOVIE 是 OP 播放，TROPHY 是成就。逐个实测对照 AIR.exe 行为 |
| 立绘差分合成复杂（722 个 CHARCG 资源） | 中 | 先按 ID 直出完整立绘（不合成），视觉上可接受；后续再优化差分 |
| 转场效果还原（118 个 HLSL shader 变体） | 中 | 实际只用到 FADE/sepia/tone 少数几种；用 Ren'Py `matrixcolor` 近似 |
| 资源体积（2.6GB 原始） | 中 | 图像转 WebP + 音频保持 Ogg + 影片转码，预计可压到 ~1.2GB；超 2GB 需用 Ren'Py 的 [downloader](https://www.renpy.org/doc/html/downloader.html) |
| 三语文本重复存储 | 低 | Ren'Py 翻译系统天然支持，日文为主干，中英为 `tl/` |
| 法律风险 | 高（上架时） | 移植用正版数据；上架需 VISUAL ARTS 授权；个人 sideload 不受限 |

## 7. 与 Swift 原生方案的取舍建议

**选 Ren'Py 如果**：目标是尽快在 iPhone/iPad 上玩到完整 AIR；能接受 Ren'Py 的 UI 框架（可深度定制）；有 Mac。

**选 Swift 原生如果**：要求极致性能/包体控制；要长期维护自有引擎；想做 Ren'Py 做不到的特效。

**务实建议**：先用 Ren'Py 路线做出可玩版本（4–5 周），验证剧情/资源/语音全链路。如果之后对 UI 或性能不满意，Phase 1 产出的 `.rpy` 和资源包可以直接复用到 Swift 方案——转译器是两种方案共用的资产。

## 8. 本仓库现有产物

```
/root/AIR-iOS/
├── extract/AIR-P2P/            # 原始解包数据 (2.6GB)
├── tools/
│   ├── lucksystem              # 已构建（含 gpython 路径修复）
│   ├── LuckSystem/             # 源码 + data/AIR.py（AIR Steam opcode 定义）
│   ├── out/script/de6/         # ★ 完整脚本导出（38 opcode，带全部参数）
│   ├── out/script/vp/          # ★ 含语音 ID 的导出（MESSAGE 首参数）
│   ├── out/voice_full/         # 25,099 个语音 Ogg
│   ├── out/music/              # 28 首 BGM (Ogg)
│   ├── out/SYSCG2/             # CZ1 图像样例
│   └── out/png/                # PNG 导出样例
├── docs/PORTING_PLAN.md        # Swift 原生方案
└── docs/RENPY_PLAN.md          # 本文档
```

## 9. 立即可以开始的下一步

1. **写 `extract_assets.py`**：把 9 个图像 PAK 全部解出并转 PNG，按 ID 命名 → 这是 Phase 1 的输入
2. **写 `script2rpy.py` 骨架**：先只支持 `MESSAGE` + `GOTO` + `SELECT` 三个指令，跑通 seen163 开头
3. **搭 Ren'Py 空项目**：验证 `renpy lint` 和桌面运行，确认转译产物语法正确
4. 在 Mac 上试跑一次 `Create Xcode Project`，尽早暴露 iOS 打包问题

## 10. 参考资料

- [Ren'Py iOS 文档](https://www.renpy.org/doc/html/ios.html) — 官方打包流程与限制
- [Ren'Py 中文文档](https://doc.renpy.cn/zh-CN/ios.html) — 中文版说明
- [Ren'Py Android 文档](https://www.renpy.org/doc/html/android.html) — 移动端差异（iOS 同源）
- [LuckSystem](https://github.com/wetor/LuckSystem) — 脚本/图像/PAK 工具，含 AIR Steam 配置
- [lbee-utils](https://github.com/G2-Games/lbee-utils) — CZ 格式参考实现
- [Large Game Downloader](https://www.renpy.org/doc/html/downloader.html) — 超 2GB 游戏的资源分发
