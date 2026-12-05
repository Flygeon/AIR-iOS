## AIR iOS —— 游戏入口
## 由 script2rpy.py 转译的场景在 game/script/ 下，
## 这里负责标题画面与场景调度。

## ── 场景表 ─────────────────────────────────────────────
## 转译后的每个 seenXXX.rpy 都定义了 label seenXXX。
## 按剧情顺序启动（具体顺序由 JUMP 指令在运行时决定）。
define SCENE_ORDER = [
    "seen163", "seen170", "seen190", "seen200", "seen203",
    "seen210", "seen220", "seen230", "seen233", "seen240",
    "seen241", "seen260", "seen285", "seen287", "seen400",
    "seen420", "seen444", "seen501", "seen601", "seen607",
    "seen610", "seen700", "seen701", "seen702", "seen703", "seen800",
]

## ── 语言选择 ───────────────────────────────────────────
default persistent.lang = "japanese"

## ── 启动流程 ───────────────────────────────────────────
label splashscreen:
    scene black
    with Pause(0.3)
    return


label start:
    ## 初始化变量表
    $ V = {}

    ## 第一个场景
    $ _entry = "seen163"

    jump expression _entry


## ── 主菜单（覆盖模板）──────────────────────────────────
screen main_menu():
    tag menu

    add Solid("#1a2a3a")

    vbox:
        xalign 0.5
        yalign 0.72
        spacing 24

        textbutton "开始游戏":
            xsize 360
            ysize 72
            text_size 30
            action Start()

        textbutton "读取存档":
            xsize 360
            ysize 72
            text_size 30
            action ShowMenu("load")

        textbutton "设置":
            xsize 360
            ysize 72
            text_size 30
            action ShowMenu("preferences")

        textbutton "退出":
            xsize 360
            ysize 72
            text_size 30
            action Quit(confirm=True)

    text "AIR  —  iOS Port":
        xalign 0.5
        yalign 0.06
        size 40
        color "#ffffff"
        outlines [(2, "#00000080", 0, 0)]
