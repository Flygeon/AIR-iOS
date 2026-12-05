# AIR (Steam) → iOS 移植项目

将 **AIR**（Key / VISUAL ARTS，Steam 版 AppID 2983250，**LUCA System** 引擎）移植到 iOS 的技术研究与实施方案。

> 本仓库只包含**方案文档与工具脚本**，不包含任何游戏数据、图像、音频或影片。请使用你自行购买的正版数据。

## 文档

| 文档 | 内容 |
|---|---|
| [docs/PORTING_PLAN.md](docs/PORTING_PLAN.md) | **Swift 原生路线**：引擎重写架构、格式逆向、五阶段路线图（约 3–5 人月） |
| [docs/RENPY_PLAN.md](docs/RENPY_PLAN.md) | **Ren'Py 转译路线**：opcode→.rpy 映射表、离线转译管线（约 4–5 周，推荐首选） |

## 已完成的调研结论

### 版本鉴定
数据确认为 **Steam 版**，非 PC 重置版：`steam_emu.ini` 中 `AppId=2983250`、exe 内嵌构建路径 `c:\project\air_steam\`、与 Steam 商店 API 描述（三语文本 / 全语音 / HD 重制）完全吻合。

### 资产格式实测
| 资产 | 格式 | 状态 |
|---|---|---|
| PAK 容器 | Luca 自定义（`nameSize/count/baseId/hdrSize` + entry 表） | ✅ 可解包 |
| 图像 | **CZ1**（LZW 变体） | ✅ 可解 → PNG |
| BGM / SE / 语音 | **Ogg Vorbis** | ✅ 原生可播 |
| 影片 | VP9 + Vorbis 的 WebM | ⚠️ 需转码 HEVC/AAC |
| 脚本 | Luca bytecode | ✅ 可完整反编译 |

### 脚本导出规模
- 30 个脚本文件，155,559 行指令
- **48,546 条三语对白**（日/英/简中）
- 24,810 条带语音对白，119 组选项
- 实际使用 **38 个 opcode**（无遗漏）

### 关键突破
LuckSystem 依赖的 gpython 库存在路径解析 bug（`resolveRunPath` 对绝对路径错误地做了 `path.Join`），导致 Python 插件永远加载失败、所有 opcode 参数导出为空。修复后完整参数成功导出：

```
MESSAGE (6673, "@洗濯物@「おはよーっ」", "@Laundry@❝Good morning!❞", "@脏衣服@“早上好～”")
SELECT ("女の子を追う$dじっとしている", "Follow the girl$dStay still", "跟上女孩子$d站着不动")
```

同时确认 `MESSAGE` 首个隐藏参数即 **VOICE.PAK 的 entry id**（1:1 对应），语音链路可直接对接。

## 使用前提

1. **正版 Steam 数据**（AppID 2983250）
2. **macOS + Xcode** —— Ren'Py 的 iOS 打包只能在 Mac 上完成
3. 工具链：[LuckSystem](https://github.com/wetor/LuckSystem)（脚本/图像/PAK 解析）

## 版权声明

AIR 及相关素材版权归 VISUAL ARTS / Key 所有。本项目仅作格式研究与个人移植技术验证，不提供、不附带任何游戏资源。若要上架 App Store，必须取得版权方授权。

## 参考资料

- [LuckSystem](https://github.com/wetor/LuckSystem) — LUCA System 脚本/图像/PAK 工具，含 AIR Steam 配置
- [lbee-utils](https://github.com/G2-Games/lbee-utils) — CZ 格式参考实现
- [Ren'Py iOS 文档](https://www.renpy.org/doc/html/ios.html)
- [Steam App 2983250](https://store.steampowered.com/app/2983250)
