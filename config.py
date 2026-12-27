import sys
import os
import json

if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))

BASE_DIR = os.path.dirname(APP_DIR)  # e.g. D:\ModManager when running from D:\ModManager\ZenModHub


def _resolve_companion(rel_name):
    """Support both standalone bundle (siblings inside APP_DIR) and dev layout (siblings in BASE_DIR)."""
    p_app = os.path.join(APP_DIR, rel_name)
    if os.path.exists(p_app):
        return p_app
    p_base = os.path.join(BASE_DIR, rel_name)
    if os.path.exists(p_base):
        return p_base
    return p_app if getattr(sys, "frozen", False) else p_base


def detect_zzz_game_folder():
    """Auto-detect ZenlessZoneZero Game folder across common drives/launchers."""
    candidates = []
    for drive in ("C:", "D:", "E:", "F:", "G:"):
        if not os.path.isdir(drive + "\\"):
            continue
        for sub in (
            r"HoYoPlay\games\ZenlessZoneZero Game",
            r"miHoYo Launcher\games\ZenlessZoneZero Game",
            r"Program Files\HoYoPlay\games\ZenlessZoneZero Game",
            r"Games\ZenlessZoneZero Game",
            r"ZenlessZoneZero Game",
        ):
            p = os.path.join(drive + "\\", sub)
            if os.path.isfile(os.path.join(p, "ZenlessZoneZero.exe")):
                candidates.append(p)
    return candidates[0] if candidates else ""


SETTINGS_PATH = os.path.join(APP_DIR, "settings.json")
PRESETS_PATH = os.path.join(APP_DIR, "presets.json")
CACHE_DIR = os.path.join(APP_DIR, "cache")
IMAGE_CACHE_DIR = os.path.join(CACHE_DIR, "images")
API_CACHE_DIR = os.path.join(CACHE_DIR, "api")
ICONS_DIR = os.path.join(APP_DIR, "icons")
APP_ICON_PATH = os.path.join(APP_DIR, "assets", "zzz_icon.png")

_XXMI_ROOT = _resolve_companion("XXMI-Launcher")
DEFAULT_SETTINGS = {
    "xxmi_root": _XXMI_ROOT,
    "xxmi_exe": os.path.join(_XXMI_ROOT, "Resources", "Bin", "XXMI Launcher.exe"),
    "mods_source": _resolve_companion("ZZZ_Mods"),
    "mods_target": os.path.join(_XXMI_ROOT, "ZZMI", "Mods"),
    "game_folder": detect_zzz_game_folder(),
    "show_nsfw": False,
    "auto_enable_after_download": True,
    "auto_f10_on_toggle": True,
    "exclusive_per_character": True,
    "first_run_guide_shown": False,
}

ZZZ_GAME_ID = 19567
ZZZ_CAT_ALL_CHARS = 30305
ZZZ_CAT_BANGBOOS = 30702
ZZZ_CAT_OTHERS = 29874
ZZZ_CAT_UI = 30395

# (gb_category_id, en_name, zh_name, aliases) — sorted newest -> oldest by GameBanana category ID
ZZZ_CHARACTERS = [
    (52089, "Kafka", "卡芙卡", []),
    (52088, "Robin", "知更鸟", []),
    (52084, "Sunbringer", "挽昼", ["大挽昼", "中挽昼", "小挽昼"]),
    (50548, "Severian Lowell", "赛维里安", ["Severian"]),
    (50547, "Phoenix Reffaella", "菲欧妮", ["Phoenix"]),
    (49002, "Roxy Ifrita Pryce", "洛克茜", ["Roxy"]),
    (49001, "Claret Flint", "克拉蕾", ["Claret"]),
    (47715, "Sigrid de L'Azur", "希格莉德", ["Sigrid"]),
    (47714, "Remielle Dan", "蕾米埃尔", ["Remielle"]),
    (46646, "Pyrois", "佩洛伊斯", []),
    (46553, "Velina Airgid", "维琳娜", ["Velina"]),
    (46552, "Norma Hollowell", "诺姆", ["Norma"]),
    (46113, "Starlight Billy", "星光比利", []),
    (45448, "Promeia", "普罗米娅", []),
    (44398, "Cissia", "希希芙", []),
    (43311, "Nangong Yu", "南宫羽", []),
    (43004, "Aria", "爱芮", []),
    (43003, "Sunna", "千夏", []),
    (42118, "Zhao", "照", []),
    (42116, "Ye Shunguang", "叶瞬光", []),
    (41775, "Banyue", "般岳", []),
    (41303, "Dialyn", "琉音", []),
    (40880, "Yidhari Murphy", "伊德海莉", ["Yidhari"]),
    (40361, "Lucia Elowen", "卢西娅", ["Lucia"]),
    (40360, "Komano Manato", "狛野真斗", ["真斗"]),
    (39946, "Orphie Magnusson", "奥菲丝", ["Orphie"]),
    (39338, "Seed", "席德", []),
    (38196, "Alice Thymefield", "爱丽丝", ["Alice"]),
    (38177, "Yuzuha Ukinami", "浮波柚叶", ["柚叶", "Yuzuha"]),
    (37309, "Ju Fufu", "橘福福", []),
    (37308, "Pan Yinhu", "潘引壶", []),
    (37289, "Yixuan", "仪玄", []),
    (36836, "Hugo Vlad", "雨果", ["Hugo"]),
    (36560, "Vivian Banshee", "薇薇安", ["Vivian"]),
    (36133, "Trigger", "扳机", []),
    (35835, "Soldier 0 Anby", "零号安比", ["零号·安比", "S0 Anby", "Sanby"]),
    (35673, "Pulchra Fellini", "波可娜", ["Pulchra"]),
    (35123, "Evelyn Chevalier", "伊芙琳", ["Evelyn"]),
    (34740, "Astra Yao", "耀嘉音", ["Astra"]),
    (34036, "Asaba Harumasa", "悠真", ["浅羽悠真", "Harumasa"]),
    (33590, "Lighter", "莱特", []),
    (33018, "Yanagi Tsukishiro", "柳", ["月城柳", "Yanagi"]),
    (32531, "Burnice White", "柏妮思", ["Burnice"]),
    (32164, "Caesar King", "凯撒", ["Caesar"]),
    (30580, "Jane Doe", "简", ["Jane"]),
    (30579, "Hoshimi Miyabi", "雅", ["星见雅", "Miyabi"]),
    (30578, "Qingyi", "青衣", []),
    (30577, "Seth Lowell", "赛斯", ["Seth"]),
    (30350, "Zhu Yuan", "朱鸢", []),
    (30349, "Soukaku", "苍角", []),
    (30348, "Soldier 11", "十一号", ["11号"]),
    (30347, "Piper Wheel", "派派", ["Piper"]),
    (30346, "Nicole Demara", "妮可", ["Nicole"]),
    (30345, "Nekomiya Mana", "猫又", ["Nekomata"]),
    (30344, "Luciana de Montefio", "露西", ["Lucy"]),
    (30343, "Koleda Belobog", "珂蕾妲", ["Koleda"]),
    (30342, "Grace Howard", "格莉丝", ["Grace"]),
    (30341, "Ellen Joe", "艾莲", ["Ellen", "鲨鱼妹"]),
    (30340, "Corin Wickes", "可琳", ["Corin"]),
    (30339, "Billy Kid", "比利", ["Billy"]),
    (30338, "Ben Bigger", "本", ["Ben"]),
    (30337, "Anton Ivanov", "安东", ["Anton"]),
    (30336, "Anby Demara", "安比", ["Anby"]),
    (30335, "Alexandrina Sebastiane", "丽娜", ["Rina"]),
    (30334, "Belle", "玲", []),
    (30316, "Wise", "哲", []),
    (30309, "Von Lycaon", "莱卡恩", ["Lycaon"]),
]


def get_character_sort_key(name):
    """Consistent newest-first release ordering shared by both Local and Online sidebars."""
    if not name or name == "绝区零其他":
        return (9999, 0, name or "")
    low = name.strip().lower()
    # Keep 大挽昼/中挽昼/小挽昼 grouped cleanly right at 挽昼's newest position
    sub_order = {"大挽昼": 1, "中挽昼": 2, "小挽昼": 3}
    for idx, (_, en, zh, aliases) in enumerate(ZZZ_CHARACTERS):
        if low == zh.lower() or low == en.lower() or low in [a.lower() for a in aliases]:
            return (idx, sub_order.get(name, 0), name)
    return (9998, 0, name)


def normalize_character_zh(name):
    """Normalize aliases like 11号 -> 十一号, 星见雅 -> 雅, Other/Misc -> 绝区零其他 while preserving 大/中/小挽昼."""
    if not name:
        return "绝区零其他"
    s = name.strip()
    if s in ("大挽昼", "中挽昼", "小挽昼"):
        return s
    low = s.lower()
    if low in ("other/misc", "other_misc", "other", "misc", "unknown", "guis", "ui", "user interface", "effects", "audio", "maps", "other/misc."):
        return "绝区零其他"
    if low in ("bangboos", "bangboo"):
        return "邦布"
    for _, en, zh, aliases in ZZZ_CHARACTERS:
        if low == zh.lower() or low == en.lower() or low in [a.lower() for a in aliases]:
            return zh
    return s

ZH_SEARCH_KEYWORDS = {
    "泳装": "swimsuit",
    "比基尼": "bikini",
    "女仆": "maid",
    "校服": "school",
    "制服": "uniform",
    "礼服": "dress",
    "婚纱": "wedding",
    "旗袍": "qipao",
    "兔女郎": "bunny",
    "睡衣": "pajama",
    "内衣": "lingerie",
    "黑丝": "stockings",
    "白丝": "stockings",
    "夏日": "summer",
    "圣诞": "christmas",
    "万圣节": "halloween",
    "恶魔": "demon",
    "天使": "angel",
    "和服": "kimono",
    "赛车": "racing",
    "机甲": "mecha",
    "清凉": "bikini",
}


def load_settings():
    cfg = dict(DEFAULT_SETTINGS)
    if os.path.isfile(SETTINGS_PATH):
        try:
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                cfg.update(saved)
        except Exception:
            pass
    # Portable auto-repair: if copied to another PC/drive and saved path doesn't exist, fall back to relative default
    for k in ("xxmi_root", "xxmi_exe", "mods_source", "mods_target"):
        if not cfg.get(k) or not os.path.exists(cfg[k]):
            if os.path.exists(DEFAULT_SETTINGS[k]) or k == "mods_source":
                cfg[k] = DEFAULT_SETTINGS[k]
    if not cfg.get("game_folder") or not os.path.isfile(os.path.join(cfg["game_folder"], "ZenlessZoneZero.exe")):
        detected = detect_zzz_game_folder()
        if detected:
            cfg["game_folder"] = detected
    os.makedirs(cfg["mods_source"], exist_ok=True)
    return cfg


def sync_xxmi_game_folder(xxmi_root, game_folder):
    """Keep XXMI Launcher Config.json in sync with ZenModHub's game_folder so friends don't need to configure XXMI."""
    if not xxmi_root or not game_folder:
        return False
    cfg_path = os.path.join(xxmi_root, "XXMI Launcher Config.json")
    if not os.path.isfile(cfg_path):
        return False
    try:
        with open(cfg_path, "r", encoding="utf-8") as f:
            xcfg = json.load(f)
        cur = xcfg.get("Importers", {}).get("ZZMI", {}).get("Importer", {}).get("game_folder", "")
        if os.path.normcase(cur) != os.path.normcase(game_folder):
            xcfg.setdefault("Importers", {}).setdefault("ZZMI", {}).setdefault("Importer", {})["game_folder"] = game_folder
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(xcfg, f, indent=4, ensure_ascii=False)
        return True
    except Exception:
        return False


def save_settings(cfg):
    os.makedirs(APP_DIR, exist_ok=True)
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def load_presets():
    if os.path.isfile(PRESETS_PATH):
        try:
            with open(PRESETS_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def save_presets(presets):
    os.makedirs(APP_DIR, exist_ok=True)
    with open(PRESETS_PATH, "w", encoding="utf-8") as f:
        json.dump(presets, f, indent=2, ensure_ascii=False)


def _build_icon_index():
    idx = {}
    if os.path.isdir(ICONS_DIR):
        for fn in os.listdir(ICONS_DIR):
            stem, ext = os.path.splitext(fn)
            if ext.lower() in (".png", ".webp", ".jpg", ".jpeg"):
                idx[stem.lower()] = os.path.join(ICONS_DIR, fn)
    return idx


_ICON_INDEX = _build_icon_index()


def find_character_icon(name_or_zh):
    """Find best matching portrait icon path for either English or Chinese character name."""
    if not name_or_zh:
        return None
    key = name_or_zh.strip().lower()
    if key in _ICON_INDEX:
        return _ICON_INDEX[key]
    for cid, en, zh, aliases in ZZZ_CHARACTERS:
        candidates = [en.lower(), zh.lower()] + [a.lower() for a in aliases]
        if key in candidates:
            for c in candidates:
                if c in _ICON_INDEX:
                    return _ICON_INDEX[c]
            for stem, path in _ICON_INDEX.items():
                if en.lower() in stem or stem in en.lower():
                    return path
    return None


def translate_search_query(text):
    t = (text or "").strip()
    if not t:
        return ""
    if t in ZH_SEARCH_KEYWORDS:
        return ZH_SEARCH_KEYWORDS[t]
    for cid, en, zh, aliases in ZZZ_CHARACTERS:
        if t == zh or t in aliases:
            return en.split()[0] if len(en.split()) > 1 and en != "Soldier 0 Anby" else en
    for zh, en in ZH_SEARCH_KEYWORDS.items():
        if zh in t:
            return t.replace(zh, en)
    return t


def get_zh_name_for_en(en_name):
    if not en_name:
        return "绝区零其他"
    low = en_name.strip().lower()
    for cid, en, zh, aliases in ZZZ_CHARACTERS:
        if low == en.lower() or low in [a.lower() for a in aliases]:
            return zh
    return en_name
