## AIR iOS 移植 —— 基础配置
## 基于 Ren'Py 8.6.2

init -2 python:
    import json
    import os

    # ── 游戏元信息 ─────────────────────────────────────
    config.name = "AIR"
    config.version = "1.0.0"
    build.name = "AIR"

    # ── 存档与持久化 ───────────────────────────────────
    config.save_directory = "AIR-ios-1"
    config.has_autosave = True
    config.autosave_slots = 3

    # ── 性能（移动端关键）──────────────────────────────
    config.image_cache_size = 32
    config.image_cache_size_mb = 512
    config.predict_statements = 12
    config.hard_rollback_limit = 100
    config.rollback_length = 128

    # ── 移动端适配 ─────────────────────────────────────
    config.screen_width = 1280
    config.screen_height = 720
    config.physical_width = 1280
    config.physical_height = 720

    # ── 触控友好 ───────────────────────────────────────
    config.rollback_enabled = True
    config.developer = False
    config.quit_action = Quit(confirm=True)

    # ── 文本显示 ───────────────────────────────────────
    config.default_text_cps = 40
    config.default_afm_time = 10

    # ── 语音 ───────────────────────────────────────────
    config.voice_filename_format = "voice/{filename}.ogg"

## 语言支持：日/英/简中
define config.language = "japanese"

## ── 角色定义 ───────────────────────────────────────────
## AIR 的角色，名字随语言切换
define yukito  = Character("往人", image="yukito", who_color="#4a90d9")
define misuzu  = Character("観鈴", image="misuzu", who_color="#e8a33d")
define kano    = Character("佳乃", image="kano", who_color="#7bc47f")
define minagi  = Character("美凪", image="minagi", who_color="#b48ead")
define kanna   = Character("神奈", image="kanna", who_color="#c9a227")
define ryuuya  = Character("柳也", image="ryuuya", who_color="#8c6d4f")
define uraha   = Character("裏葉", image="uraha", who_color="#9c7c5c")
define haruko  = Character("晴子", image="haruko", who_color="#d98c8c")
define hijiri  = Character("聖",   image="hijiri", who_color="#6c8ebf")
define michiru = Character("満",   image="michiru", who_color="#e0a0c0")
define woman   = Character("女",   who_color="#999999")
define man     = Character("男",   who_color="#888888")
define kowa    = Character("声",   who_color="#aaaaaa")
define mother  = Character("母",   who_color="#bb9999")
define father  = Character("父",   who_color="#9999bb")
define child   = Character("子供", who_color="#aacc99")
define laundry = Character("洗濯物", who_color="#cccccc")
define girl    = Character("少女", who_color="#dd99bb")
define boy     = Character("少年", who_color="#99bbdd")
define narrator = Character(None, what_color="#ffffff")

## ── 变量存储（对应 AIR 的整数变量 ID）─────────────────
default V = {}
default persistent.cg_unlocked = set()
default persistent.bgm_unlocked = set()

## ── 音频通道 ───────────────────────────────────────────
init python:
    renpy.music.register_channel("se", mixer="sfx", loop=False)
    renpy.music.register_channel("se2", mixer="sfx", loop=False)
