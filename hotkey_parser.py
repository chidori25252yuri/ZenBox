# -*- coding: utf-8 -*-
"""
Smart hotkey parser for ZZZ / 3DMigoto (XXMI / ZZMI) mods.
Parses .ini [Key*] sections, referenced CommandLists, inline comments,
and accompanying ReadMe*.txt toggle guides into clean, human-readable
Chinese hotkey descriptions.
"""

import os
import re

HOTKEY_PARSER_VERSION = 4

# Mouse-only internal GUI handlers that are not keyboard shortcuts
_MOUSE_KEYS = {
    "vk_lbutton", "vk_rbutton", "vk_mbutton",
    "vk_xbutton1", "vk_xbutton2",
    "lbutton", "rbutton", "mbutton", "xbutton1", "xbutton2",
}

# Modifier tokens to ignore (negative constraints)
_NEG_MODIFIERS = {
    "no_modifiers", "no_ctrl", "no_alt", "no_shift", "no_win",
    "no_lctrl", "no_rctrl", "no_lalt", "no_ralt", "no_lshift", "no_rshift",
    "no_lwin", "no_rwin",
}

# Positive modifier mapping
_POS_MODIFIERS = {
    "ctrl": "Ctrl", "control": "Ctrl", "vk_control": "Ctrl",
    "lctrl": "Ctrl", "rctrl": "Ctrl", "vk_lcontrol": "Ctrl", "vk_rcontrol": "Ctrl",
    "alt": "Alt", "menu": "Alt", "vk_menu": "Alt",
    "lalt": "Alt", "ralt": "Alt", "vk_lmenu": "Alt", "vk_rmenu": "Alt",
    "shift": "Shift", "vk_shift": "Shift",
    "lshift": "Shift", "rshift": "Shift", "vk_lshift": "Shift", "vk_rshift": "Shift",
    "win": "Win", "lwin": "Win", "rwin": "Win", "vk_lwin": "Win", "vk_rwin": "Win",
}

_MOD_ORDER = {"Ctrl": 0, "Alt": 1, "Shift": 2, "Win": 3}

# Key token -> (display_label, canonical_id)
_KEY_MAP = {
    # Arrows
    "vk_up": ("↑", "UP"), "up": ("↑", "UP"), "up arrow": ("↑", "UP"),
    "vk_down": ("↓", "DOWN"), "down": ("↓", "DOWN"), "down arrow": ("↓", "DOWN"),
    "vk_left": ("←", "LEFT"), "left": ("←", "LEFT"), "left arrow": ("←", "LEFT"),
    "vk_right": ("→", "RIGHT"), "right": ("→", "RIGHT"), "right arrow": ("→", "RIGHT"),
    # Punctuation (US layout)
    "vk_oem_period": (". (句号)", "."), ".": (". (句号)", "."), "period": (". (句号)", "."),
    "vk_oem_comma": (", (逗号)", ","), ",": (", (逗号)", ","), "comma": (", (逗号)", ","),
    "vk_oem_2": ("/ (斜杠)", "/"), "/": ("/ (斜杠)", "/"), "slash": ("/ (斜杠)", "/"),
    "vk_oem_1": ("; (分号)", ";"), ";": ("; (分号)", ";"), "semicolon": ("; (分号)", ";"),
    "vk_oem_7": ("' (单引号)", "'"), "'": ("' (单引号)", "'"), "apostrophe": ("' (单引号)", "'"),
    "vk_oem_minus": ("- (减号)", "-"), "-": ("- (减号)", "-"), "minus": ("- (减号)", "-"),
    "vk_oem_plus": ("= (等号)", "="), "=": ("= (等号)", "="), "plus": ("= (等号)", "="),
    "vk_oem_4": ("[", "["), "[": ("[", "["),
    "vk_oem_6": ("]", "]"), "]": ("]", "]"),
    "vk_oem_5": ("\\", "\\"), "\\": ("\\", "\\"),
    "vk_oem_3": ("` (反引号)", "`"), "`": ("` (反引号)", "`"),
    # Navigation / special
    "vk_space": ("Space", "SPACE"), "space": ("Space", "SPACE"),
    "vk_return": ("Enter", "ENTER"), "return": ("Enter", "ENTER"), "enter": ("Enter", "ENTER"),
    "vk_tab": ("Tab", "TAB"), "tab": ("Tab", "TAB"),
    "vk_back": ("Backspace", "BACK"), "backspace": ("Backspace", "BACK"),
    "vk_escape": ("Esc", "ESC"), "escape": ("Esc", "ESC"), "esc": ("Esc", "ESC"),
    "vk_insert": ("Ins", "INS"), "insert": ("Ins", "INS"),
    "vk_delete": ("Del", "DEL"), "delete": ("Del", "DEL"),
    "vk_home": ("Home", "HOME"), "home": ("Home", "HOME"),
    "vk_end": ("End", "END"), "end": ("End", "END"),
    "vk_prior": ("PgUp", "PGUP"), "pgup": ("PgUp", "PGUP"), "pageup": ("PgUp", "PGUP"),
    "vk_next": ("PgDn", "PGDN"), "pgdn": ("PgDn", "PGDN"), "pagedown": ("PgDn", "PGDN"),
    "vk_capital": ("CapsLock", "CAPS"), "capslock": ("CapsLock", "CAPS"),
    # Numpad
    "vk_add": ("小键盘 +", "NUM+"), "vk_subtract": ("小键盘 -", "NUM-"),
    "vk_multiply": ("小键盘 *", "NUM*"), "vk_divide": ("小键盘 /", "NUM/"),
    "vk_decimal": ("小键盘 .", "NUM."),
}
for _i in range(10):
    _KEY_MAP[f"vk_numpad{_i}"] = (f"小键盘 {_i}", f"NUM{_i}")
    _KEY_MAP[f"numpad{_i}"] = (f"小键盘 {_i}", f"NUM{_i}")
for _i in range(1, 13):
    _KEY_MAP[f"vk_f{_i}"] = (f"F{_i}", f"F{_i}")
    _KEY_MAP[f"f{_i}"] = (f"F{_i}", f"F{_i}")

# Multi-word / compound phrase dictionary (checked first)
_PHRASE_ZH = {
    "outfitaccessories": "套装挂饰",
    "outfit accessories": "套装挂饰",
    "outfit sleeves": "套装袖子",
    "outfit presets": "服装预设",
    "next outfit preset": "服装预设",
    "previous outfit preset": "服装预设",
    "hair accessories": "发饰",
    "nipple accessories": "胸部配饰",
    "crotch accessories": "下身配饰",
    "neck accessories": "颈饰",
    "backpack and rocket pack": "背包与火箭包",
    "glasses and eye cover": "眼镜与眼罩",
    "thong on / removed": "丁字裤开关",
    "flaps and belt": "衣摆与腰带",
    "shoes and stockings": "鞋子与丝袜",
    "breast shape": "胸型",
    "boobshape": "胸型",
    "body size": "体型",
    "bodysize": "体型",
    "thong color": "丁字裤颜色",
    "thongcolor": "丁字裤颜色",
    "shirt color": "衬衫颜色",
    "shirtcolor": "衬衫颜色",
    "hair color": "发色",
    "haircolor": "发色",
    "eyes color": "瞳色",
    "eyescolor": "瞳色",
    "eye color": "瞳色",
    "eyecolor": "瞳色",
    "skin color": "肤色",
    "skincolor": "肤色",
    "pubic hair texture": "身体贴图细节",
    "pubic hair": "身体贴图细节",
    "bikinitop": "比基尼上衣",
    "bikinibottom": "比基尼下装",
    "ballgag": "口球",
    "ball gag": "口球",
    "dress4short": "礼服短裙对比切换",
    "dress4_short": "礼服短裙对比切换",
    "smoothbutt": "臀部柔肤对比切换",
    "smooth_butt": "臀部柔肤对比切换",
    "no-outlines": "去黑边开关",
    "nooutlines": "去黑边开关",
    "resetposition": "重置菜单位置",
    "menuresetposition": "重置菜单位置",
    "menu resetposition": "重置菜单位置",
    "menu reset position": "重置菜单位置",
    "menureset": "重置菜单位置",
    "clickmenureset": "重置菜单位置",
    "skinclickmenureset": "重置菜单位置",
    "showmenu": "打开/关闭切换菜单",
    "clickmenu": "打开/关闭切换菜单",
    "skinclickmenu": "打开/关闭切换菜单",
    "togglemenu": "打开/关闭切换菜单",
    "menunavigateforward": "菜单向下选择",
    "menunavigatebackwards": "菜单向上选择",
    "menunavigatebackward": "菜单向上选择",
    "menunavigateup": "菜单向上选择",
    "menunavigatedown": "菜单向下选择",
    "menunavigatepressleft": "菜单向左切换",
    "menunavigatepressright": "菜单向右切换",
    "menunavigateleft": "菜单向左切换",
    "menunavigateright": "菜单向右切换",
    "menuselect": "菜单确认选择",
    "menuconfirm": "菜单确认选择",
    "togglelegend": "显示/隐藏按键提示",
}

# Single-word dictionary for token-by-token translation
_WORD_ZH = {
    "body": "服装预设",
    "outfit": "服装",
    "preset": "预设",
    "variant": "外观款式",
    "style": "样式",
    "cloth": "外衣/服装",
    "top": "上衣",
    "shirt": "衬衫",
    "jacket": "外套",
    "coat": "大衣",
    "cape": "披风",
    "vest": "马甲",
    "bra": "内衣",
    "bikini": "比基尼",
    "leo": "连体衣",
    "leotard": "连体衣",
    "bottom": "下装",
    "skirt": "裙子",
    "dress": "礼服裙",
    "shorts": "短裤",
    "pants": "长裤",
    "thong": "丁字裤",
    "panties": "内裤",
    "underwear": "内衣裤",
    "hair": "发饰/发型",
    "hairacc": "发饰",
    "bangs": "刘海",
    "hat": "帽子",
    "tia": "头饰/发冠",
    "tiara": "头饰/发冠",
    "headphones": "耳机",
    "headphone": "耳机",
    "glasses": "眼镜",
    "eyecover": "眼罩",
    "blindfold": "眼罩",
    "mask": "面具",
    "face": "面部配饰",
    "eyes": "瞳色/眼部",
    "eye": "眼部",
    "neck": "颈饰",
    "collar": "项圈/领口",
    "necklace": "项链",
    "choker": "颈环",
    "back": "背部配饰",
    "backpack": "背包",
    "wings": "翅膀",
    "wing": "翅膀",
    "tail": "尾巴",
    "ears": "耳朵",
    "halo": "光环",
    "arms": "手臂/袖子",
    "arm": "手臂配饰",
    "armband": "臂环",
    "sleeves": "袖子",
    "sleeve": "袖子",
    "gloves": "手套",
    "glove": "手套",
    "hands": "手部",
    "legs": "腿部/丝袜",
    "leg": "腿部",
    "socks": "袜子",
    "sock": "袜子",
    "stockings": "丝袜",
    "stocking": "丝袜",
    "pantyhose": "连裤袜",
    "sijin": "丝袜/黑丝",
    "tight": "丝袜/紧身袜",
    "tights": "打底袜",
    "garters": "吊袜带",
    "shoes": "鞋子/丝袜",
    "shoe": "鞋子",
    "boots": "靴子",
    "heels": "高跟鞋",
    "heel": "高跟鞋",
    "feet": "光脚/脚部",
    "flaps": "衣摆与腰带",
    "belt": "腰带",
    "bandaids": "创可贴",
    "bandaid": "创可贴",
    "bandages": "绷带/创可贴",
    "bandage": "绷带",
    "piercing": "穿环/饰品",
    "nipples": "胸部配饰",
    "nipple": "胸部配饰",
    "crotch": "下身配饰",
    "pubes": "身体贴图细节",
    "tattoo": "纹身",
    "boob": "胸部",
    "breast": "胸型",
    "chest": "胸部",
    "size": "体型",
    "shape": "体型",
    "color": "颜色",
    "skin": "肤色",
    "accessories": "配饰",
    "accessory": "配饰",
    "acc": "配饰",
    "thrust": "推进器/挂饰",
    "weapon": "武器",
    "menu": "切换菜单",
    "hud": "界面",
    "ui": "界面",
    "reset": "重置",
    "toggle": "开关",
    "enable": "开关",
    "glow": "发光特效",
    "fx": "特效",
    "nsfw": "清凉切换",
    "nude": "全脱切换",
}

# Common character/mod prefixes to strip from KeySection names
_STRIP_PREFIXES = {
    "key", "swap", "toggle", "cycle", "switch",
    "phoenix", "pheonix", "anby", "kafka", "robin", "norma",
    "dracaene", "seed", "vivian", "miyabi", "ellen", "zhu", "jane",
    "burnice", "caesar", "yanagi", "lighter", "harumasa", "astra",
    "evelyn", "nicole", "billy", "nekomata", "soldier", "grace",
    "rina", "koleda", "lucy", "piper", "corin", "soukaku", "ben",
    "anton", "lycaon", "qingyi", "seth", "pulchra", "trigger", "yixuan",
}


def _parse_single_key(raw_key: str):
    """Parse a 3DMigoto key spec into (display_str, canonical_sig, is_mouse)."""
    if not raw_key:
        return "", "", False
    # Strip inline comment only when preceded by whitespace and followed by text
    raw = re.sub(r"\s+;\s+.*$", "", raw_key).strip()
    if not raw:
        return "", "", False

    tokens = raw.split()
    mods = []
    main_tokens = []
    for tok in tokens:
        low = tok.lower()
        if low in _NEG_MODIFIERS:
            continue
        if low in _MOUSE_KEYS:
            return "", "", True
        if low in _POS_MODIFIERS:
            m = _POS_MODIFIERS[low]
            if m not in mods:
                mods.append(m)
        else:
            main_tokens.append(tok)

    mods.sort(key=lambda m: _MOD_ORDER.get(m, 99))

    if not main_tokens:
        if mods:
            disp = " + ".join(mods)
            return disp, "+".join(m.upper() for m in mods), False
        return "", "", False

    main_raw = " ".join(main_tokens)
    main_low = main_raw.lower()
    if main_low in _KEY_MAP:
        main_disp, main_canon = _KEY_MAP[main_low]
    elif main_low.startswith("vk_") and len(main_low) == 4:
        ch = main_low[3:].upper()
        main_disp, main_canon = ch, ch
    elif len(main_raw) == 1:
        ch = main_raw.upper()
        main_disp, main_canon = ch, ch
    else:
        cleaned = re.sub(r"^vk_", "", main_raw, flags=re.I).upper()
        main_disp, main_canon = cleaned, cleaned

    if mods:
        short_main = main_disp.split(" (", 1)[0]
        disp = " + ".join(mods + [short_main])
    else:
        disp = main_disp

    canon_parts = [m.upper() for m in mods] + [main_canon]
    return disp, "+".join(canon_parts), False


def format_key_pair(raw_key: str, raw_back: str = ""):
    """Format key + optional back key into a single readable string and canonical signature(s)."""
    d1, c1, is_mouse1 = _parse_single_key(raw_key)
    if is_mouse1 or not d1:
        return "", [], True
    sigs = [c1]
    if raw_back:
        d2, c2, is_mouse2 = _parse_single_key(raw_back)
        if d2 and not is_mouse2 and c2 != c1:
            sigs.append(c2)
            p1 = d1.rsplit(" + ", 1)
            p2 = d2.rsplit(" + ", 1)
            if len(p1) == 2 and len(p2) == 2 and p1[0] == p2[0]:
                return f"{p1[0]} + {p1[1]} / {p2[1]}", sigs, False
            return f"{d1} / {d2}", sigs, False
    return d1, sigs, False


def _normalize_readme_key(key_text: str) -> str:
    """Normalize a human-written key string from ReadMe to canonical sig."""
    s = key_text.strip()
    s = re.sub(r"\([^)]*\)", "", s).strip()
    arrow_rep = {"↑": "UP", "↓": "DOWN", "←": "LEFT", "→": "RIGHT"}
    for u, a in arrow_rep.items():
        s = s.replace(u, f" {a} ")
    s = re.sub(r"\b(right|left|up|down)\s+arrow\b", r"\1", s, flags=re.I)
    parts = [p.strip() for p in re.split(r"\s*\+\s*|\s+", s) if p.strip()]
    if not parts:
        return ""
    _, sig, is_mouse = _parse_single_key(" ".join(parts))
    return "" if is_mouse else sig


def _translate_identifier(raw_name: str, namespace: str = "") -> str:
    """Translate an INI section/variable name or English phrase into clean Chinese."""
    if not raw_name:
        return ""
    s = raw_name.strip().lstrip("$")
    s_no_num = re.sub(r"(menu)\d+$", r"\1", s, flags=re.I)
    low_compact = re.sub(r"[\s_\-\.]+", "", s_no_num).lower()
    low_spaced = re.sub(r"[_\-\.]+", " ", s_no_num).strip().lower()

    if low_spaced in _PHRASE_ZH:
        return _PHRASE_ZH[low_spaced]
    if low_compact in _PHRASE_ZH:
        return _PHRASE_ZH[low_compact]

    s_split = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", s_no_num)
    tokens = [t.lower() for t in re.split(r"[\s_\-\.]+", s_split) if t]

    while len(tokens) > 1 and tokens[0] in _STRIP_PREFIXES:
        tokens.pop(0)
    if not tokens:
        return raw_name

    joined_space = " ".join(tokens)
    joined_compact = "".join(tokens)
    if joined_space in _PHRASE_ZH:
        return _PHRASE_ZH[joined_space]
    if joined_compact in _PHRASE_ZH:
        return _PHRASE_ZH[joined_compact]

    if joined_compact in ("toggle", "enable", "keytoggle") and namespace:
        ns_clean = re.sub(r"[\s_\-\.]+", "", namespace).lower()
        if ns_clean in _PHRASE_ZH:
            return _PHRASE_ZH[ns_clean]
        return f"{namespace} 开关"

    if re.fullmatch(r"(?:swap|swapkey|key)?\d+", joined_compact):
        num = re.search(r"\d+", joined_compact).group(0)
        return f"外观切换 {num}"

    zh_parts = []
    matched_any = False
    for t in tokens:
        t_clean = re.sub(r"\d+$", "", t)
        if t in _WORD_ZH:
            zh_parts.append(_WORD_ZH[t])
            matched_any = True
        elif t_clean in _WORD_ZH:
            zh_parts.append(_WORD_ZH[t_clean])
            matched_any = True
        elif t not in _STRIP_PREFIXES:
            zh_parts.append(t)

    if matched_any:
        dedup = []
        for p in zh_parts:
            if not dedup or dedup[-1] != p:
                dedup.append(p)
        return " ".join(dedup)
    return raw_name


def _parse_readme_guides(mod_dir: str):
    """
    Scan ReadMe*.txt / toggle guide .txt files in mod_dir.
    Returns (key_hints, global_tips, readme_files).
    """
    key_hints = {}
    global_tips = []
    readme_files = []

    skip_names = {"requirements.txt", "license.txt", "changelog.txt"}
    candidates = []
    for r, ds, fs in os.walk(mod_dir):
        ds[:] = [d for d in ds if d.lower() not in ("backup_orig", "ps", "vs", "cs", "shaderfixes", "__pycache__")]
        for fn in fs:
            low = fn.lower()
            if not (low.endswith(".txt") or low.endswith(".md")):
                continue
            if low in skip_names:
                continue
            fp = os.path.join(r, fn)
            if re.search(r"press\s+.+\s+to\s+open", low):
                tip = re.sub(r"\s+", " ", os.path.splitext(fn)[0].replace("\u2215", "/")).strip()
                if tip not in global_tips:
                    global_tips.append(tip)
            try:
                if os.path.getsize(fp) > 256 * 1024:
                    continue
            except OSError:
                continue
            priority = 0 if ("readme" in low or "toggle" in low or "key" in low or "control" in low) else 1
            candidates.append((priority, fp))

    candidates.sort(key=lambda x: (x[0], len(x[1])))

    for _, fp in candidates[:6]:
        try:
            with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read()
        except OSError:
            continue
        if not text.strip():
            continue
        readme_files.append(fp)

        lines = text.splitlines()
        for ln in lines[:30]:
            s = ln.strip()
            if re.search(r"(press\s+\S+.*menu|hold\s+alt.*click|open\s+or\s+close\s+the\s+menu)", s, re.I):
                if s not in global_tips and len(s) <= 120:
                    global_tips.append(s)

        for ln in lines:
            m = re.match(r"^\s*([^\t]{1,36}?)(?:\t+|\s{2,})([A-Za-z\u4e00-\u9fff].{1,80})$", ln)
            if not m:
                continue
            left, right = m.group(1).strip(), m.group(2).strip()
            sig_l = _normalize_readme_key(left)
            if sig_l and len(left) <= 30 and not re.match(r"^\d+[:\.]", left):
                if (
                    "+" in sig_l
                    or sig_l in ("UP", "DOWN", "LEFT", "RIGHT", ".", ",", "/", ";", "'", "-", "=", "[", "]")
                    or len(sig_l) == 1
                    or re.fullmatch(r"F\d+|NUM\d", sig_l)
                ):
                    if sig_l not in key_hints:
                        key_hints[sig_l] = {"title": right, "detail": ""}
                    continue
            sig_r = _normalize_readme_key(right)
            if sig_r and len(right) <= 20:
                if (
                    "+" in sig_r
                    or sig_r in ("UP", "DOWN", "LEFT", "RIGHT", ".", ",", "/", ";", "'", "-", "=", "[", "]")
                    or len(sig_r) == 1
                    or re.fullmatch(r"F\d+|NUM\d", sig_r)
                ):
                    if sig_r not in key_hints:
                        key_hints[sig_r] = {"title": left, "detail": ""}

        i = 0
        while i < len(lines):
            hdr = lines[i].strip()
            m = re.match(r"^([A-Z][A-Z0-9 /&]{2,40})\s+-\s+(.{1,40})$", hdr)
            if m:
                sec_title = m.group(1).strip().title()
                key_part = m.group(2).strip()
                first_key = key_part.split(" / ", 1)[0].strip()
                if re.search(r"arrow", key_part, re.I) and not re.search(r"arrow", first_key, re.I):
                    first_key = first_key + " Arrow"
                sig = _normalize_readme_key(first_key)
                opts = []
                j = i + 1
                while j < len(lines):
                    oln = lines[j].strip()
                    if not oln:
                        break
                    if re.match(r"^\d+\s*[:\.\-]\s*", oln):
                        opts.append(oln)
                    j += 1
                if sig and opts:
                    if sig not in key_hints:
                        key_hints[sig] = {"title": sec_title, "detail": ""}
                    if len(opts) <= 8:
                        key_hints[sig]["detail"] = " | ".join(opts)
                    else:
                        head = " | ".join(opts[:4])
                        key_hints[sig]["detail"] = f"{head} ...（共 {len(opts)} 项，详见说明文档）"
                i = j
            else:
                i += 1

    return key_hints, global_tips, readme_files


def _parse_single_ini(ini_path: str, mod_dir: str = ""):
    """Parse all [Key*] sections and helper [CommandList*] variable references from one .ini file."""
    try:
        with open(ini_path, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
    except OSError:
        return []

    namespace = ""
    sections = []
    cmd_vars = {}

    cur_sec = None
    cur_body = []
    cur_comments = []
    pending_comments = []

    for raw_line in lines:
        s = raw_line.strip()
        if not s:
            if cur_sec is None:
                pending_comments = []
            continue
        if s.startswith(";"):
            cmt = s.lstrip("; ").strip()
            if cur_sec is None:
                pending_comments.append(cmt)
            else:
                cur_body.append(raw_line)
            continue
        if s.startswith("[") and s.endswith("]"):
            if cur_sec is not None:
                sections.append((cur_sec, cur_comments, cur_body))
            cur_sec = s[1:-1].strip()
            cur_comments = pending_comments[-3:]
            pending_comments = []
            cur_body = []
            continue
        if cur_sec is None:
            if "=" in s:
                k, v = s.split("=", 1)
                if k.strip().lower() == "namespace":
                    namespace = v.strip()
            pending_comments = []
        else:
            cur_body.append(raw_line)

    if cur_sec is not None:
        sections.append((cur_sec, cur_comments, cur_body))

    for sec_name, _, body in sections:
        if sec_name.lower().startswith("commandlist"):
            found_vars = []
            for bl in body:
                bs = bl.split(";", 1)[0].strip()
                m = re.match(r"^\$([A-Za-z0-9_]+)\s*=", bs)
                if m:
                    vname = m.group(1)
                    if not vname.lower().startswith(("mc_", "active")) and vname not in found_vars:
                        found_vars.append(vname)
            if found_vars:
                cmd_vars[sec_name.lower()] = found_vars

    results = []
    rel_name = os.path.relpath(ini_path, mod_dir) if mod_dir else os.path.basename(ini_path)
    for sec_name, comments, body in sections:
        if not sec_name.lower().startswith("key"):
            continue
        raw_key = ""
        raw_back = ""
        key_type = ""
        var_name = ""
        states = []
        run_target = ""
        cond_str = ""
        inline_cmts = []

        for bl in body:
            stripped_bl = bl.lstrip()
            if stripped_bl.startswith(";"):
                cmt_s = stripped_bl.lstrip("; ").strip()
                if cmt_s:
                    inline_cmts.append(cmt_s)
                continue
            m_cmt = re.search(r"\s+;(.*)$", bl)
            if m_cmt and not re.match(r"^\s*(?:key|back)\s*=\s*;$", bl, re.I):
                code_part = bl[:m_cmt.start()]
                cmt_s = m_cmt.group(1).strip()
                if cmt_s:
                    inline_cmts.append(cmt_s)
            else:
                code_part = bl
            s = code_part.strip()
            if not s or "=" not in s:
                continue
            k, v = s.split("=", 1)
            kl = k.strip().lower()
            vs = v.strip()
            if kl == "key" and not raw_key:
                raw_key = vs
            elif kl == "back" and not raw_back:
                raw_back = vs
            elif kl == "type":
                key_type = vs.lower()
            elif kl == "run":
                run_target = vs
            elif kl == "condition":
                cond_str = vs
            elif kl.startswith("$"):
                if not var_name:
                    var_name = k.strip()
                    if "," in vs:
                        states = [x.strip() for x in vs.split(",") if x.strip()]
                    else:
                        states = [vs] if vs else []

        if not raw_key:
            continue

        disp_key, sigs, is_mouse = format_key_pair(raw_key, raw_back)
        if is_mouse or not disp_key:
            continue

        if not var_name and run_target:
            cv = cmd_vars.get(run_target.lower())
            if cv:
                var_name = "$" + cv[0]

        results.append({
            "section": sec_name,
            "namespace": namespace,
            "raw_key": raw_key,
            "raw_back": raw_back,
            "display_key": disp_key,
            "sigs": sigs,
            "type": key_type,
            "var": var_name,
            "states_count": len(states) if len(states) >= 2 else 0,
            "comments": [
                c for c in (comments + inline_cmts)
                if 2 <= len(c) <= 80
                and "---" not in c
                and not c.lower().startswith(("http", "created by", "mark:", "latch ", "no alt ", "displayed"))
            ],
            "source_file": rel_name,
            "is_global": "$active" not in cond_str.lower(),
        })
    return results


def parse_mod_hotkeys(mod_dir: str):
    """
    Parse all active .ini files and ReadMe toggle guides in mod_dir.
    Returns a list of enriched hotkey dicts compatible with legacy mod.json format.
    """
    if not mod_dir or not os.path.isdir(mod_dir):
        return []

    readme_hints, _, _ = _parse_readme_guides(mod_dir)

    raw_entries = []
    for r, ds, fs in os.walk(mod_dir):
        ds[:] = [d for d in ds if d.lower() not in ("backup_orig", "shaderfixes", "__pycache__")]
        for fn in sorted(fs):
            if not fn.lower().endswith(".ini") or fn.upper().startswith("DISABLED"):
                continue
            raw_entries.extend(_parse_single_ini(os.path.join(r, fn), mod_dir))

    hotkeys = []
    seen = set()

    for ent in raw_entries:
        sigs = ent["sigs"]
        sig_key = tuple(sigs)
        sec_short = ent["section"][3:].lstrip("_- .") or ent["section"]

        dedup_key = (sig_key, sec_short.lower())
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        rm_hint = None
        for sg in sigs:
            if sg in readme_hints:
                rm_hint = readme_hints[sg]
                break

        title_zh = ""
        if rm_hint and rm_hint.get("title"):
            title_zh = _translate_identifier(rm_hint["title"], ent["namespace"])
            if not re.search(r"[\u4e00-\u9fff]", title_zh):
                title_zh = rm_hint["title"]
        if not title_zh:
            if re.fullmatch(r"(?:swap|key)\d+", sec_short.lower()) and ent["var"]:
                title_zh = _translate_identifier(ent["var"], ent["namespace"])
            else:
                title_zh = _translate_identifier(sec_short, ent["namespace"])
                if not re.search(r"[\u4e00-\u9fff]", title_zh) and ent["var"]:
                    var_zh = _translate_identifier(ent["var"], ent["namespace"])
                    if re.search(r"[\u4e00-\u9fff]", var_zh):
                        title_zh = var_zh

        detail_parts = []
        sc = ent["states_count"]
        if sc == 2:
            detail_parts.append("开 / 关切换")
        elif sc > 2:
            detail_parts.append(f"共 {sc} 档循环")
        if ent["raw_back"]:
            detail_parts.append("支持正/反向切换")

        if rm_hint and rm_hint.get("detail"):
            detail_parts.append(rm_hint["detail"])
        elif rm_hint and rm_hint.get("title") and rm_hint["title"] != title_zh:
            detail_parts.append(rm_hint["title"])
        elif ent["comments"]:
            detail_parts.append(ent["comments"][0])
        elif sec_short and sec_short != title_zh and not re.search(r"[\u4e00-\u9fff]", title_zh):
            detail_parts.append(sec_short)

        hotkeys.append({
            "key": ent["display_key"],
            "raw_key": ent["raw_key"],
            "raw_back": ent["raw_back"],
            "description": title_zh,
            "detail": " · ".join(detail_parts),
            "states_count": sc,
            "section": ent["section"],
            "var": ent["var"],
            "source_file": ent["source_file"],
            "sigs": ent["sigs"],
            "is_global": ent.get("is_global", False),
            "parser_ver": HOTKEY_PARSER_VERSION,
        })

    return hotkeys[:32]


def get_mod_readme_summary(mod_dir: str):
    """Return (global_tips, readme_files) for display in HotkeysDialog."""
    if not mod_dir or not os.path.isdir(mod_dir):
        return [], []
    _, global_tips, readme_files = _parse_readme_guides(mod_dir)
    return global_tips, readme_files


def get_latest_ini_mtime(mod_dir: str) -> float:
    """Return latest mtime among active .ini and ReadMe .txt files in mod_dir."""
    latest = 0.0
    if not mod_dir or not os.path.isdir(mod_dir):
        return latest
    for r, ds, fs in os.walk(mod_dir):
        ds[:] = [d for d in ds if d.lower() not in ("backup_orig", "shaderfixes", "__pycache__")]
        for fn in fs:
            low = fn.lower()
            if (low.endswith(".ini") and not fn.upper().startswith("DISABLED")) or (
                low.endswith(".txt") and ("readme" in low or "toggle" in low or "menu" in low)
            ):
                try:
                    mt = os.path.getmtime(os.path.join(r, fn))
                    if mt > latest:
                        latest = mt
                except OSError:
                    pass
    return latest
def detect_hotkey_conflicts(mod_info: dict, all_mods: list):
    """
    Detect hotkey collisions strictly between Character mods and '绝区零其他' (Global/Utility) mods.
    Never flags character-vs-character mods against each other.
    """
    my_folder = mod_info.get("folder_name", "")
    my_is_global = mod_info.get("character", "") == "绝区零其他"
    my_sigs = set()
    for hk in mod_info.get("hotkeys", []):
        for sg in hk.get("sigs") or []:
            my_sigs.add(sg)

    conflicts = {}
    if not my_sigs:
        return conflicts

    for other in all_mods:
        if not other.get("enabled") or other.get("folder_name") == my_folder:
            continue
        o_is_global = other.get("character", "") == "绝区零其他"
        # Only check when at least one side is in '绝区零其他' (Global/Other Mod)
        if not (my_is_global or o_is_global):
            continue
        for hk in other.get("hotkeys", []):
            for sg in hk.get("sigs") or []:
                if sg in my_sigs:
                    conflicts.setdefault(sg, []).append({
                        "mod_name": other.get("mod_name", ""),
                        "character": other.get("character", ""),
                        "description": hk.get("description", ""),
                        "is_global": o_is_global,
                        "severity": "high",
                    })
    return conflicts

def qt_key_to_migoto(qt_key: int, qt_mods_int: int):
    """Convert a PyQt6 key + modifiers int into (migoto_key_str, display_str) or ('', '')."""
    from PyQt6.QtCore import Qt
    ignore_keys = {
        Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt, Qt.Key.Key_Meta,
        Qt.Key.Key_unknown, Qt.Key.Key_Escape,
    }
    if qt_key in ignore_keys:
        return "", ""

    special = {
        Qt.Key.Key_Up: "VK_UP", Qt.Key.Key_Down: "VK_DOWN",
        Qt.Key.Key_Left: "VK_LEFT", Qt.Key.Key_Right: "VK_RIGHT",
        Qt.Key.Key_Period: "VK_OEM_PERIOD", Qt.Key.Key_Comma: "VK_OEM_COMMA",
        Qt.Key.Key_Slash: "VK_OEM_2", Qt.Key.Key_Semicolon: "VK_OEM_1",
        Qt.Key.Key_Apostrophe: "VK_OEM_7", Qt.Key.Key_Minus: "VK_OEM_MINUS",
        Qt.Key.Key_Equal: "VK_OEM_PLUS", Qt.Key.Key_BracketLeft: "VK_OEM_4",
        Qt.Key.Key_BracketRight: "VK_OEM_6", Qt.Key.Key_Backslash: "VK_OEM_5",
        Qt.Key.Key_QuoteLeft: "VK_OEM_3", Qt.Key.Key_Space: "VK_SPACE",
        Qt.Key.Key_Return: "VK_RETURN", Qt.Key.Key_Enter: "VK_RETURN",
        Qt.Key.Key_Tab: "VK_TAB", Qt.Key.Key_Backspace: "VK_BACK",
        Qt.Key.Key_Insert: "VK_INSERT", Qt.Key.Key_Delete: "VK_DELETE",
        Qt.Key.Key_Home: "VK_HOME", Qt.Key.Key_End: "VK_END",
        Qt.Key.Key_PageUp: "VK_PRIOR", Qt.Key.Key_PageDown: "VK_NEXT",
    }
    for i in range(1, 13):
        special[getattr(Qt.Key, f"Key_F{i}")] = f"VK_F{i}"

    main_tok = ""
    if qt_key in special:
        main_tok = special[qt_key]
    elif Qt.Key.Key_0 <= qt_key <= Qt.Key.Key_9:
        main_tok = chr(qt_key)
    elif Qt.Key.Key_A <= qt_key <= Qt.Key.Key_Z:
        main_tok = chr(qt_key).lower()
    else:
        return "", ""

    has_ctrl = bool(qt_mods_int & int(Qt.KeyboardModifier.ControlModifier.value))
    has_alt = bool(qt_mods_int & int(Qt.KeyboardModifier.AltModifier.value))
    has_shift = bool(qt_mods_int & int(Qt.KeyboardModifier.ShiftModifier.value))

    parts = [
        "ctrl" if has_ctrl else "no_ctrl",
        "alt" if has_alt else "no_alt",
        "shift" if has_shift else "no_shift",
        main_tok,
    ]
    migoto = " ".join(parts)
    disp, _, _ = format_key_pair(migoto)
    return migoto, disp


def update_ini_hotkey(mod_dir: str, source_relpath: str, section_name: str, new_migoto_key: str) -> bool:
    """Safely update 'key = ...' inside [section_name] of source_relpath, creating .keybak once."""
    if not mod_dir or not source_relpath or not section_name or not new_migoto_key:
        return False
    ini_path = os.path.join(mod_dir, source_relpath)
    if not os.path.isfile(ini_path):
        return False
    bak_path = ini_path + ".keybak"
    if not os.path.exists(bak_path):
        import shutil
        shutil.copy2(ini_path, bak_path)

    with open(ini_path, "r", encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()

    in_target = False
    replaced = False
    out_lines = []
    for line in lines:
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            in_target = (s[1:-1].strip().lower() == section_name.strip().lower())
            out_lines.append(line)
            continue
        if in_target and not replaced and re.match(r"^\s*key\s*=", line, re.I):
            eol = "\r\n" if line.endswith("\r\n") else "\n"
            out_lines.append(f"key = {new_migoto_key}{eol}")
            replaced = True
            continue
        out_lines.append(line)

    if not replaced:
        return False
    with open(ini_path, "w", encoding="utf-8") as f:
        f.writelines(out_lines)
    return True


def has_hotkey_backup(mod_dir: str) -> bool:
    if not mod_dir or not os.path.isdir(mod_dir):
        return False
    for r, ds, fs in os.walk(mod_dir):
        ds[:] = [d for d in ds if d.lower() not in ("backup_orig", "__pycache__")]
        for fn in fs:
            if fn.lower().endswith(".ini.keybak"):
                return True
    return False


def restore_ini_hotkeys(mod_dir: str) -> int:
    """Restore all .ini.keybak backups inside mod_dir."""
    import shutil
    restored = 0
    if not mod_dir or not os.path.isdir(mod_dir):
        return 0
    for r, ds, fs in os.walk(mod_dir):
        ds[:] = [d for d in ds if d.lower() not in ("backup_orig", "__pycache__")]
        for fn in fs:
            if fn.lower().endswith(".ini.keybak"):
                bp = os.path.join(r, fn)
                dst = bp[:-7]  # strip '.keybak'
                shutil.copy2(bp, dst)
                os.remove(bp)
                restored += 1
    return restored
