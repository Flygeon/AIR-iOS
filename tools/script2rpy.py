#!/usr/bin/env python3
"""AIR (Steam) 脚本 → Ren'Py 转译器

输入: LuckSystem 反编译产物 (*.txt，每行一条 opcode)
输出: Ren'Py .rpy 剧本文件

设计原则:
  - 不做运行时 VM，全部离线展开为 Ren'Py 语句
  - 三语文本: 日文为基线，英/中写入 tl/ 翻译表
  - 变量统一用 AIR 的整数 ID，映射到 Ren'Py store
"""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from typing import Any

# ── 角色名映射（@xxx@ 标记 → Ren'Py Character 变量名）────────────────
CHARACTER_MAP = {
    # 日文
    "往人": "yukito", "観鈴": "misuzu", "みすず": "misuzu", "神奈": "kanna",
    "佳乃": "kano", "美凪": "minagi", "柳也": "ryuuya", "裏葉": "uraha",
    "晴子": "haruko", "聖": "hijiri", "小満": "michiru", "みちる": "michiru",
    "女": "woman", "女人": "woman", "声": "kowa", "男": "man",
    "母": "mother", "父": "father", "子供": "child", "先生": "teacher",
    # 英文
    "Yukito": "yukito", "Misuzu": "misuzu", "Kanna": "kanna", "Kano": "kano",
    "Minagi": "minagi", "Ryuuya": "ryuuya", "Uraha": "uraha", "Haruko": "haruko",
    "Hijiri": "hijiri", "Michiru": "michiru", "Woman": "woman", "Voice": "kowa",
    "Man": "man", "Mother": "mother", "Father": "father", "Child": "child",
    "Laundry": "laundry", "Girl": "girl", "Boy": "boy",
    # 中文
    "观铃": "misuzu", "神奈备命": "kanna", "佳乃2": "kano",
    "美凪2": "minagi", "晴子2": "haruko", "圣2": "hijiri",
    "脏衣服": "laundry", "女孩子": "girl", "男孩": "boy",
}

# 需要特殊处理但不需要显示的角色名（旁白类）
NARRATION_MARKS = {"", "narrator", "旁白"}


@dataclass
class CodeLine:
    """一条反编译指令"""
    op: str
    args: list[Any]
    label: int | None = None      # 本行定义的标签号
    lineno: int = 0

    @property
    def is_label(self) -> bool:
        return self.label is not None


def parse_value(tok: str) -> Any:
    """解析单个参数 token"""
    tok = tok.strip()
    if not tok:
        return None
    if tok.startswith('"') and tok.endswith('"'):
        return tok[1:-1]
    if tok.startswith("{goto"):
        # {goto labelN} / {goto "file" globalN} / {goto POS}
        m = re.match(r'\{goto\s+(?:".*?"\s+)?(?:label|global)?(\d+)\}', tok)
        if m:
            return ("jump", int(m.group(1)))
        return ("jump_raw", tok)
    if tok.startswith("0x") or tok.startswith("0X"):
        return int(tok, 16)
    try:
        return int(tok)
    except ValueError:
        return tok


def split_args(s: str) -> list[str]:
    """按逗号切分参数，忽略引号内的逗号"""
    out, cur, in_str, esc = [], [], False, False
    for ch in s:
        if esc:
            cur.append(ch)
            esc = False
            continue
        if ch == "\\":
            cur.append(ch)
            esc = True
            continue
        if ch == '"':
            in_str = not in_str
            cur.append(ch)
            continue
        if ch == "," and not in_str:
            out.append("".join(cur).strip())
            cur = []
            continue
        cur.append(ch)
    if cur:
        out.append("".join(cur).strip())
    return [x for x in out if x]


LINE_RE = re.compile(r'^(?:label(\d+):\s*)?([A-Z_0-9]+)\s*\((.*)\)\s*$')


def parse_line(line: str, lineno: int) -> CodeLine | None:
    line = line.rstrip("\n")
    if not line.strip():
        return None
    m = LINE_RE.match(line)
    if not m:
        return None
    label = int(m.group(1)) if m.group(1) else None
    op = m.group(2)
    raw_args = m.group(3)
    args = [parse_value(t) for t in split_args(raw_args)]
    return CodeLine(op=op, args=args, label=label, lineno=lineno)


def rpy_escape(s: str) -> str:
    """转义为 Ren'Py 字符串字面量内容"""
    return (s.replace("\\", "\\\\")
             .replace('"', '\\"')
             .replace("\n", "\\n")
             .replace("[", "[["))     # 防止 Ren'Py 误解析插值


def split_char_tag(text: str) -> tuple[str | None, str]:
    """从 @角色@文本 提取角色与正文"""
    m = re.match(r'^@([^@]{1,20})@(.*)$', text, re.S)
    if m:
        return m.group(1), m.group(2)
    return None, text


class Transpiler:
    def __init__(self, scene_id: str, lang: str = "jp"):
        self.scene_id = scene_id
        self.lang = lang
        self.out: list[str] = []
        self.translations: list[tuple[str, str]] = []   # (id, text)
        self.used_chars: set[str] = set()
        self.image_refs: set[int] = set()
        self.voice_refs: set[int] = set()
        self.bgm_refs: set[int] = set()
        self.se_refs: set[int] = set()
        self.movie_refs: set[str] = set()
        self.msg_counter = 0
        self.pending_menu: list[str] | None = None

    # ── 文本索引（用于翻译）──────────────────────────────
    def text_id(self) -> str:
        self.msg_counter += 1
        return f"{self.scene_id}_{self.msg_counter:04d}"

    def pick_text(self, args: list[Any]) -> str:
        """按语言选择文本槽位: MESSAGE(vid, jp, en, zh)"""
        # 可能带语音ID前缀
        if len(args) >= 4 and isinstance(args[0], int):
            jp, en, zh = args[1], args[2], args[3]
        elif len(args) >= 3:
            jp, en, zh = args[0], args[1], args[2]
        else:
            jp = en = zh = args[0] if args else ""
        pick = {"jp": jp, "en": en, "zh": zh}.get(self.lang, jp)
        return pick if isinstance(pick, str) else ""

    def voice_id(self, args: list[Any]) -> int | None:
        if len(args) >= 4 and isinstance(args[0], int) and args[0] > 0:
            return args[0]
        return None

    # ── 指令转译 ────────────────────────────────────────
    def emit(self, s: str, indent: int = 1):
        self.out.append("    " * indent + s)

    def tr_message(self, c: CodeLine):
        vid = self.voice_id(c.args)
        text = self.pick_text(c.args)
        if not text:
            return
        if vid:
            self.voice_refs.add(vid)
            # config.voice_filename_format 会自动补 voice/ 前缀和 .ogg 后缀
            self.emit(f'voice "{vid}"')
        char, body = split_char_tag(text)
        tid = self.text_id()
        if char:
            name = CHARACTER_MAP.get(char)
            if name:
                self.used_chars.add(name)
                self.emit(f'{name} "{rpy_escape(body)}"  # [{tid}]')
            else:
                # 未知角色：用动态 Character 兜底
                self.emit(f'"{rpy_escape(char)}" "{rpy_escape(body)}"  # [{tid}]')
        else:
            self.emit(f'"{rpy_escape(body)}"  # [{tid}]')
        self.translations.append((tid, text))

    def tr_select(self, c: CodeLine):
        """SELECT(jp, en, zh) → menu"""
        text = self.pick_text(c.args)
        if not text:
            return
        opts = [o for o in text.split("$d") if o]
        self.emit("menu:")
        for opt in opts:
            self.emit(f'"{rpy_escape(opt)}":', indent=2)
            self.emit("pass", indent=3)
        self.translations.append((self.text_id(), text))

    def tr_imageload(self, c: CodeLine):
        if len(c.args) >= 2 and isinstance(c.args[1], int):
            img = c.args[1]
            self.image_refs.add(img)
            layer = c.args[0] if isinstance(c.args[0], int) else 0
            verb = "scene" if layer == 0 else "show"
            self.emit(f'{verb} img_{img}')

    def tr_bgm(self, c: CodeLine):
        nums = [a for a in c.args if isinstance(a, int)]
        if nums and nums[0] > 0:
            self.bgm_refs.add(nums[0])
            self.emit(f'play music "music/{nums[0]}.ogg"')

    def tr_se(self, c: CodeLine):
        nums = [a for a in c.args if isinstance(a, int)]
        if nums and nums[0] > 0:
            self.se_refs.add(nums[0])
            self.emit(f'play sound "se/{nums[0]}.ogg"')

    def tr_movie(self, c: CodeLine):
        """MOVIE(文件名) → renpy.movie_cutscene()

        影片按语言分版本: AIR_OP_A(日) / AIR_OP_A_EN(英) / AIR_OP_A_ZC(中)
        """
        name = next((a for a in c.args if isinstance(a, str)), None)
        if not name:
            return
        suffix = {"en": "_EN", "zh": "_ZC"}.get(self.lang, "")
        path = f"movie/{name}{suffix}.mp4"
        self.movie_refs.add(path)
        self.emit(f'$ renpy.movie_cutscene("{path}")')

    def tr_jump(self, c: CodeLine):
        for a in c.args:
            if isinstance(a, tuple) and a[0] == "jump":
                self.emit(f"jump {self.scene_id}_L{a[1]}")
                return

    def tr_ifn(self, c: CodeLine):
        """IFN(expr, {goto label}) → if not (expr): jump"""
        expr, target = None, None
        for a in c.args:
            if isinstance(a, str) and a.startswith("("):
                expr = a
            elif isinstance(a, tuple) and a[0] == "jump":
                target = a[1]
        if expr is not None and target is not None:
            cond = self.conv_expr(expr)
            self.emit(f"if not ({cond}):")
            self.emit(f"jump {self.scene_id}_L{target}", indent=2)

    def conv_expr(self, e: str) -> str:
        """AIR 表达式 → Python 表达式（#NNN 是变量引用）"""
        return re.sub(r'#(\d+)', r'V[\1]', e)

    def tr_set(self, c: CodeLine):
        """VARSTR / EQUN / SET 等赋值"""
        nums = [a for a in c.args if isinstance(a, int)]
        if len(nums) >= 2:
            self.emit(f"$ V[{nums[0]}] = {nums[1]}")

    def tr_wait(self, c: CodeLine):
        nums = [a for a in c.args if isinstance(a, int)]
        if nums and nums[0] > 0:
            self.emit(f"pause {nums[0] / 1000.0:.3f}")

    def tr_flag(self, c: CodeLine):
        """SETCGFLAG 等 → persistent 解锁"""
        nums = [a for a in c.args if isinstance(a, int)]
        if nums:
            self.emit(f"$ persistent.cg_{nums[0]} = True")

    # 不产生语句的指令（引擎内部状态）
    NOOP_OPS = {
        "STARTUP_BETGIN", "STARTUP_END", "INIT", "HAIKEI_SET", "CLOSE_WINDOW",
        "LOG_BEGIN", "LOG_END", "DRAW", "FADE", "SHAKELIST", "SHAKELIST_SET",
        "STOP", "FFSTOP", "BGM_WAIT_FADE", "MOVE", "WAIT_COUNT",
        "ARFLAGSET", "SETBGMFLAG", "VARSTR_SET", "TROPHY", "END",
    }

    def transpile(self, codes: list[CodeLine]):
        self.out.append(f"label {self.scene_id}:")
        for c in codes:
            if c.is_label:
                self.out.append("")
                self.out.append(f"label {self.scene_id}_L{c.label}:")
            if c.op == "MESSAGE" or c.op == "DIALOG":
                self.tr_message(c)
            elif c.op == "SELECT":
                self.tr_select(c)
            elif c.op == "IMAGELOAD":
                self.tr_imageload(c)
            elif c.op == "BGM":
                self.tr_bgm(c)
            elif c.op == "SE":
                self.tr_se(c)
            elif c.op == "MOVIE":
                self.tr_movie(c)
            elif c.op in ("GOTO", "JUMP"):
                self.tr_jump(c)
            elif c.op == "IFN":
                self.tr_ifn(c)
            elif c.op in ("EQUN", "EQU", "VARSTR", "SET"):
                self.tr_set(c)
            elif c.op == "WAIT":
                self.tr_wait(c)
            elif c.op in ("SETCGFLAG", "TROPHY"):
                self.tr_flag(c)
            elif c.op in self.NOOP_OPS:
                pass
            else:
                self.out.append(f"    # TODO {c.op} {c.args}")
        self.out.append("    return")
        self.out.append("")
        return "\n".join(self.out)


def main():
    if len(sys.argv) < 3:
        print("用法: script2rpy.py <反编译目录> <输出目录> [lang]")
        sys.exit(1)
    src_dir = sys.argv[1]
    dst_dir = sys.argv[2]
    lang = sys.argv[3] if len(sys.argv) > 3 else "jp"

    os.makedirs(dst_dir, exist_ok=True)
    stats = {"scenes": 0, "lines": 0, "chars": set(), "images": set(),
             "voices": set(), "bgm": set(), "se": set(), "translations": 0}

    for fn in sorted(os.listdir(src_dir)):
        if not fn.endswith(".txt"):
            continue
        scene = fn[:-4]
        # 跳过数据表
        if scene.startswith("_"):
            continue
        codes = []
        with open(os.path.join(src_dir, fn), encoding="utf-8") as f:
            for i, line in enumerate(f, 1):
                c = parse_line(line, i)
                if c:
                    codes.append(c)
        if not codes:
            continue
        t = Transpiler(scene, lang)
        rpy = t.transpile(codes)
        with open(os.path.join(dst_dir, f"{scene}.rpy"), "w", encoding="utf-8") as f:
            f.write(rpy)
        stats["scenes"] += 1
        stats["lines"] += len(codes)
        stats["chars"] |= t.used_chars
        stats["images"] |= t.image_refs
        stats["voices"] |= t.voice_refs
        stats["bgm"] |= t.bgm_refs
        stats["se"] |= t.se_refs
        stats["translations"] += len(t.translations)

    print(f"场景: {stats['scenes']}")
    print(f"指令: {stats['lines']}")
    print(f"角色: {len(stats['chars'])} -> {sorted(stats['chars'])}")
    print(f"图像引用: {len(stats['images'])}")
    print(f"语音引用: {len(stats['voices'])}")
    print(f"BGM 引用: {len(stats['bgm'])}")
    print(f"SE 引用: {len(stats['se'])}")


if __name__ == "__main__":
    main()
