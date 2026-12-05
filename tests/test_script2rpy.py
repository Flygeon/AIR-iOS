"""script2rpy 转译器单元测试

所有夹具均为自编占位数据，不含任何游戏原文。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

import script2rpy as S


# ── parse_value ──────────────────────────────────────────────
def test_parse_value_int():
    assert S.parse_value("42") == 42


def test_parse_value_hex():
    assert S.parse_value("0xFF") == 255
    assert S.parse_value("0x0") == 0


def test_parse_value_string():
    assert S.parse_value('"hello"') == "hello"
    assert S.parse_value('""') == ""


def test_parse_value_goto_label():
    assert S.parse_value("{goto label5}") == ("jump", 5)


def test_parse_value_goto_global():
    r = S.parse_value('{goto "scene" global3}')
    assert r == ("jump", 3)


def test_parse_value_raw_goto():
    r = S.parse_value("{goto 1234}")
    assert r == ("jump", 1234)


# ── split_args ───────────────────────────────────────────────
def test_split_args_simple():
    assert S.split_args("1, 2, 3") == ["1", "2", "3"]


def test_split_args_quoted_comma():
    got = S.split_args('0, "a, b", "c"')
    assert got == ["0", '"a, b"', '"c"']


def test_split_args_empty():
    assert S.split_args("") == []


def test_split_args_nested_parens_in_string():
    got = S.split_args('"(#1!=0)", {goto label2}')
    assert got == ['"(#1!=0)"', "{goto label2}"]


# ── split_char_tag ───────────────────────────────────────────
def test_split_char_tag_with_prefix():
    char, body = S.split_char_tag("@Alice@Hello there")
    assert char == "Alice"
    assert body == "Hello there"


def test_split_char_tag_no_prefix():
    char, body = S.split_char_tag("Just narration")
    assert char is None
    assert body == "Just narration"


def test_split_char_tag_empty_body():
    char, body = S.split_char_tag("@Bob@")
    assert char == "Bob"
    assert body == ""


# ── rpy_escape ───────────────────────────────────────────────
def test_rpy_escape_quotes():
    assert S.rpy_escape('say "hi"') == 'say \\"hi\\"'


def test_rpy_escape_backslash():
    assert S.rpy_escape("a\\b") == "a\\\\b"


def test_rpy_escape_newline():
    assert S.rpy_escape("a\nb") == "a\\nb"


def test_rpy_escape_bracket():
    # 方括号在 Ren'Py 里是插值语法，必须转义
    assert S.rpy_escape("[name]") == "[[name]"


# ── parse_line ───────────────────────────────────────────────
def test_parse_line_plain():
    c = S.parse_line("MESSAGE (0, \"a\", \"b\", \"c\")", 1)
    assert c is not None
    assert c.op == "MESSAGE"
    assert c.label is None
    assert len(c.args) == 4


def test_parse_line_with_label():
    c = S.parse_line('label135: IFN ("(#69!=1)", {goto label1})', 6)
    assert c is not None
    assert c.label == 135
    assert c.op == "IFN"


def test_parse_line_blank():
    assert S.parse_line("", 1) is None
    assert S.parse_line("   \n", 2) is None


def test_parse_line_no_args():
    c = S.parse_line("WAIT ()", 1)
    assert c is not None
    assert c.op == "WAIT"
    assert c.args == []


# ── Transpiler 端到端 ────────────────────────────────────────
def make_transpiler(lang="jp"):
    return S.Transpiler("testscene", lang)


def test_transpiler_label_header():
    t = make_transpiler()
    out = t.transpile([S.CodeLine(op="WAIT", args=[])])
    assert out.startswith("label testscene:")


def test_transpiler_message_with_voice():
    t = make_transpiler()
    codes = [S.CodeLine(op="MESSAGE", args=[6673, "@Alice@Hi", "@Alice@Hi", "@Alice@Hi"])]
    out = t.transpile(codes)
    assert 'voice "voice/6673.ogg"' in out


def test_transpiler_message_no_voice_when_zero():
    t = make_transpiler()
    codes = [S.CodeLine(op="MESSAGE", args=[0, "narration", "narration", "narration"])]
    out = t.transpile(codes)
    assert "voice" not in out


def test_transpiler_char_mapping():
    t = make_transpiler()
    codes = [S.CodeLine(op="MESSAGE", args=[0, "@往人@text", "@Yukito@text", "@往人@text"])]
    out = t.transpile(codes)
    assert "yukito" in out


def test_transpiler_unknown_char_falls_back():
    t = make_transpiler()
    codes = [S.CodeLine(op="MESSAGE", args=[0, "@Nobody@text", "@Nobody@text", "@Nobody@text"])]
    out = t.transpile(codes)
    assert "Nobody" in out


def test_transpiler_select_menu():
    t = make_transpiler()
    codes = [S.CodeLine(op="SELECT", args=["A$dB$dC", "A$dB$dC", "A$dB$dC"])]
    out = t.transpile(codes)
    assert "menu:" in out
    assert '"A":' in out
    assert '"B":' in out


def test_transpiler_imageload_scene():
    t = make_transpiler()
    codes = [S.CodeLine(op="IMAGELOAD", args=[0, 65001])]
    out = t.transpile(codes)
    assert "scene img_65001" in out


def test_transpiler_imageload_show_for_upper_layer():
    t = make_transpiler()
    codes = [S.CodeLine(op="IMAGELOAD", args=[2, 10001])]
    out = t.transpile(codes)
    assert "show img_10001" in out


def test_transpiler_bgm():
    t = make_transpiler()
    codes = [S.CodeLine(op="BGM", args=[34470, 1])]
    out = t.transpile(codes)
    assert 'play music "music/34470.ogg"' in out


def test_transpiler_se():
    t = make_transpiler()
    codes = [S.CodeLine(op="SE", args=[200001, 0])]
    out = t.transpile(codes)
    assert 'play sound "se/200001.ogg"' in out


def test_transpiler_goto():
    t = make_transpiler()
    codes = [S.CodeLine(op="GOTO", args=[("jump", 2)])]
    out = t.transpile(codes)
    assert "jump testscene_L2" in out


def test_transpiler_ifn():
    t = make_transpiler()
    codes = [S.CodeLine(op="IFN", args=["(#69!=1)", ("jump", 1)])]
    out = t.transpile(codes)
    assert "if not" in out
    assert "V[69]" in out
    assert "jump testscene_L1" in out


def test_transpiler_set():
    t = make_transpiler()
    codes = [S.CodeLine(op="EQUN", args=[30001, 1280])]
    out = t.transpile(codes)
    assert "$ V[30001] = 1280" in out


def test_transpiler_wait():
    t = make_transpiler()
    codes = [S.CodeLine(op="WAIT", args=[180])]
    out = t.transpile(codes)
    assert "pause 0.180" in out


def test_transpiler_noop_ops_produce_nothing():
    t = make_transpiler()
    codes = [S.CodeLine(op=op, args=[]) for op in
             ("INIT", "HAIKEI_SET", "CLOSE_WINDOW", "DRAW", "FADE", "LOG_BEGIN")]
    out = t.transpile(codes)
    body = [ln for ln in out.splitlines() if ln.strip()
            and not ln.startswith("label") and "return" not in ln]
    assert body == []


def test_transpiler_unknown_opcode_comment():
    t = make_transpiler()
    codes = [S.CodeLine(op="MYSTERY", args=[1, 2])]
    out = t.transpile(codes)
    assert "# TODO MYSTERY" in out


def test_transpiler_ends_with_return():
    t = make_transpiler()
    out = t.transpile([S.CodeLine(op="WAIT", args=[])])
    assert out.rstrip().endswith("return")


def test_transpiler_empty_script():
    t = make_transpiler()
    out = t.transpile([])
    assert "label testscene:" in out
    assert "return" in out


def test_transpiler_label_blocks():
    t = make_transpiler()
    codes = [
        S.CodeLine(op="WAIT", args=[], label=5),
        S.CodeLine(op="WAIT", args=[]),
    ]
    out = t.transpile(codes)
    assert "label testscene_L5:" in out


# ── 语言切换 ─────────────────────────────────────────────────
def test_transpiler_lang_zh():
    t = make_transpiler("zh")
    codes = [S.CodeLine(op="MESSAGE", args=[0, "jp", "en", "zh"])]
    out = t.transpile(codes)
    assert '"zh"' in out


def test_transpiler_lang_en():
    t = make_transpiler("en")
    codes = [S.CodeLine(op="MESSAGE", args=[0, "jp", "en", "zh"])]
    out = t.transpile(codes)
    assert '"en"' in out


def test_transpiler_tracks_refs():
    t = make_transpiler()
    t.transpile([
        S.CodeLine(op="MESSAGE", args=[111, "a", "a", "a"]),
        S.CodeLine(op="IMAGELOAD", args=[0, 222]),
        S.CodeLine(op="BGM", args=[333, 1]),
        S.CodeLine(op="SE", args=[444, 0]),
    ])
    assert 111 in t.voice_refs
    assert 222 in t.image_refs
    assert 333 in t.bgm_refs
    assert 444 in t.se_refs
