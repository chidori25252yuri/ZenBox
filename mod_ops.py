import os
import re
import sys
import json
import time
import shutil
import hashlib
import zipfile
import tempfile
import subprocess
import patoolib

try:
    import win32api
    import win32con
except ImportError:
    win32api = None
    win32con = None

IMG_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")
UNSAFE_EXTS = (".exe", ".sys", ".bat", ".cmd", ".ps1", ".vbs", ".scr", ".msi", ".com", ".hta")


def sanitize_filename(name):
    cleaned = re.sub(r'[\\/*?:"<>|]', "_", (name or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).rstrip(" .")
    return cleaned or "Unnamed_Mod"


def is_junction(path):
    """Detect whether path is an NTFS reparse point (junction or symlink)."""
    try:
        st = os.lstat(path)
        return bool(getattr(st, "st_file_attributes", 0) & 0x400) or os.path.islink(path)
    except OSError:
        return False


def create_junction(link_path, target_path):
    """Create an NTFS Directory Junction (works without Administrator rights)."""
    os.makedirs(os.path.dirname(link_path), exist_ok=True)
    if os.path.exists(link_path) or is_junction(link_path):
        remove_junction_safe(link_path)
    res = subprocess.run(
        ["cmd", "/c", "mklink", "/J", link_path, target_path],
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if res.returncode != 0:
        err = (res.stderr or res.stdout or b"").decode("gbk", errors="replace")
        raise RuntimeError(f"创建目录链接失败: {err}")


def remove_junction_safe(link_path):
    """Remove ONLY the junction/symlink, never deleting source files."""
    if not (os.path.exists(link_path) or is_junction(link_path)):
        return
    if is_junction(link_path):
        subprocess.run(
            ["cmd", "/c", "rmdir", link_path],
            capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    elif os.path.isdir(link_path):
        # Fallback if a real directory copy was placed there
        shutil.rmtree(link_path, ignore_errors=True)
    elif os.path.isfile(link_path):
        os.remove(link_path)


def collect_local_preview_images(mod_dir):
    """Collect preview image paths in a local mod directory (best preview first)."""
    top_imgs = []
    other_imgs = []
    try:
        for fn in sorted(os.listdir(mod_dir)):
            fp = os.path.join(mod_dir, fn)
            if os.path.isfile(fp) and fn.lower().endswith(IMG_EXTS):
                if fn.startswith("预览图") or fn.lower().startswith("preview"):
                    top_imgs.insert(0, fp)
                else:
                    top_imgs.append(fp)
    except OSError:
        pass

    seen = {os.path.normcase(p) for p in top_imgs}
    skip_words = ("normal", "lightmap", "diffuse", "font", "material", "flatnormal", "liberation")
    for r, ds, fs in os.walk(mod_dir):
        if os.path.normcase(r) == os.path.normcase(mod_dir):
            continue
        for fn in sorted(fs):
            fl = fn.lower()
            if fl.endswith(IMG_EXTS) and not any(w in fl for w in skip_words):
                fp = os.path.join(r, fn)
                nc = os.path.normcase(fp)
                if nc not in seen:
                    seen.add(nc)
                    other_imgs.append(fp)
    return (top_imgs + other_imgs)[:20]


def parse_ini_hotkeys(mod_dir):
    from hotkey_parser import parse_mod_hotkeys
    return parse_mod_hotkeys(mod_dir)


def refresh_mod_hotkeys(mod_dir):
    """Re-parse .ini & ReadMe hotkeys for a mod and persist them to mod.json."""
    from hotkey_parser import parse_mod_hotkeys, get_latest_ini_mtime, HOTKEY_PARSER_VERSION
    hotkeys = parse_mod_hotkeys(mod_dir)
    meta_path = os.path.join(mod_dir, "mod.json")
    meta = {}
    if os.path.isfile(meta_path):
        try:
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
        except Exception:
            meta = {}
    meta["hotkeys"] = hotkeys
    meta["hotkeys_parser_ver"] = HOTKEY_PARSER_VERSION
    meta["hotkeys_mtime"] = get_latest_ini_mtime(mod_dir)
    try:
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=4)
    except OSError:
        pass
    return hotkeys


def extract_mod_hashes(mod_dir):
    """Extract all TextureOverride hash values from active .ini files for smart skin coexistence."""
    hashes = set()
    if not mod_dir or not os.path.isdir(mod_dir):
        return []
    for r, ds, fs in os.walk(mod_dir):
        ds[:] = [d for d in ds if not d.upper().startswith("DISABLED") and d.lower() not in ("backup_orig", "shaderfixes", "__pycache__")]
        for fn in fs:
            if not fn.lower().endswith(".ini") or fn.upper().startswith("DISABLED"):
                continue
            try:
                cur_sec = ""
                with open(os.path.join(r, fn), "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        s = line.strip()
                        if s.startswith("[") and s.endswith("]"):
                            cur_sec = s[1:-1].strip().lower()
                        elif cur_sec.startswith("textureoverride") and s.lower().startswith("hash"):
                            if "=" in s:
                                hv = s.split("=", 1)[1].split(";", 1)[0].strip().lower()
                                if len(hv) >= 6:
                                    hashes.add(hv)
            except OSError:
                pass
    return sorted(hashes)


def get_mod_size_mb(mod_dir):
    total = 0
    if not mod_dir or not os.path.isdir(mod_dir):
        return 0.0
    for r, ds, fs in os.walk(mod_dir):
        ds[:] = [d for d in ds if d.lower() not in ("backup_orig", "__pycache__")]
        for fn in fs:
            try:
                total += os.path.getsize(os.path.join(r, fn))
            except OSError:
                pass
    return round(total / 1048576.0, 1)


def mods_have_hash_conflict(mod_a, mod_b):
    """Return True if two mods override at least one common TextureOverride hash (same skin/slot)."""
    ha = set(mod_a.get("hashes") or [])
    hb = set(mod_b.get("hashes") or [])
    if not ha or not hb:
        return False
    return bool(ha & hb)


def _is_known_character_dir(name):
    from config import ZZZ_CHARACTERS
    low = (name or "").strip().lower()
    if low in ("绝区零其他", "zzz", "mods", "大挽昼", "中挽昼", "小挽昼", "11号"):
        return True
    for _, en, zh, aliases in ZZZ_CHARACTERS:
        if low == zh.lower() or low == en.lower() or low in [a.lower() for a in aliases]:
            return True
    return False


def _dir_has_direct_ini(folder):
    try:
        for fn in os.listdir(folder):
            if fn.lower().endswith(".ini") and os.path.isfile(os.path.join(folder, fn)):
                return True
    except OSError:
        pass
    return False


def _dir_has_any_ini(folder, max_depth=4):
    base_depth = folder.rstrip("\\/").count(os.sep)
    for r, ds, fs in os.walk(folder):
        if r.rstrip("\\/").count(os.sep) - base_depth > max_depth:
            ds[:] = []
            continue
        for fn in fs:
            if fn.lower().endswith(".ini"):
                return True
    return False


def _ensure_mod_json_and_clean(mod_dir, character, mod_name=None):
    """Strip unsafe executables, link preview image, and ensure mod.json exists."""
    skipped = []
    for r, ds, fs in os.walk(mod_dir):
        for fn in fs:
            if fn.lower().endswith(UNSAFE_EXTS) or fn == "Rocket":
                try:
                    os.remove(os.path.join(r, fn))
                    if fn.lower().endswith(UNSAFE_EXTS):
                        skipped.append(fn)
                except OSError:
                    pass
    previews = collect_local_preview_images(mod_dir)
    preview_filename = "default.png"
    if previews:
        if os.path.normcase(os.path.dirname(previews[0])) == os.path.normcase(mod_dir):
            preview_filename = os.path.basename(previews[0])
        else:
            pext = os.path.splitext(previews[0])[1].lower()
            preview_filename = f"preview{pext}"
            try:
                shutil.copy2(previews[0], os.path.join(mod_dir, preview_filename))
            except OSError:
                pass
    clean_name = mod_name or re.sub(r"^DISABLED_+", "", os.path.basename(mod_dir), flags=re.I).strip() or os.path.basename(mod_dir)
    meta_path = os.path.join(mod_dir, "mod.json")
    if not os.path.isfile(meta_path):
        mod_json = {
            "author": "Unknown",
            "character": character or "绝区零其他",
            "url": "Unknown",
            "file_id": "",
            "file_name": "",
            "favorite": False,
            "added_at": time.time(),
            "tags": [character] if character else [],
            "category": character or "绝区零其他",
            "description": f"{character} - {clean_name}",
            "hotkeys": parse_ini_hotkeys(mod_dir),
            "preview": preview_filename,
            "id": hashlib.md5(mod_dir.encode("utf-8")).hexdigest(),
            "location": mod_dir,
            "modName": clean_name,
        }
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(mod_json, f, indent=4, ensure_ascii=False)
    return skipped


def auto_normalize_source_dir(source_dir):
    """Auto-detect & flatten Rocket-style nested folders (e.g. ZZZ/<Char>/<Mod> or <Char>/<Mod>) dropped into source_dir."""
    if not os.path.isdir(source_dir):
        return 0
    from config import normalize_character_zh
    normalized = 0

    # If user dropped a whole "ZZZ" or "Mods" wrapper folder directly inside source_dir, unwrap it first
    for top in list(os.listdir(source_dir)):
        tp = os.path.join(source_dir, top)
        if not os.path.isdir(tp):
            continue
        if top.lower() in ("zzz", "mods") and not os.path.isfile(os.path.join(tp, "mod.json")) and not _dir_has_direct_ini(tp):
            for sub in list(os.listdir(tp)):
                sp = os.path.join(tp, sub)
                dst = os.path.join(source_dir, sub)
                if os.path.isdir(sp) and not os.path.exists(dst):
                    shutil.move(sp, dst)
            try:
                if not os.listdir(tp):
                    os.rmdir(tp)
            except OSError:
                pass

    # Detect 2-level character container folders (no mod.json, no direct .ini, known character name, child dirs have mods)
    for top in list(os.listdir(source_dir)):
        tp = os.path.join(source_dir, top)
        if not os.path.isdir(tp):
            continue
        if os.path.isfile(os.path.join(tp, "mod.json")):
            continue
        # Remove DISABLED_ prefix on top-level single mods dropped directly
        if top.upper().startswith("DISABLED_") and _dir_has_any_ini(tp):
            new_top = sanitize_filename(re.sub(r"^DISABLED_+", "", top, flags=re.I))
            dst = os.path.join(source_dir, new_top)
            i = 2
            while os.path.exists(dst):
                dst = os.path.join(source_dir, f"{new_top}_{i}")
                i += 1
            shutil.move(tp, dst)
            _ensure_mod_json_and_clean(dst, "绝区零其他", new_top)
            normalized += 1
            continue

        if _is_known_character_dir(top) and not _dir_has_direct_ini(tp):
            subs = [d for d in sorted(os.listdir(tp)) if os.path.isdir(os.path.join(tp, d))]
            if not subs:
                # Empty Rocket character dir -> clean up
                try:
                    if not os.listdir(tp):
                        os.rmdir(tp)
                except OSError:
                    pass
                continue
            char_zh = normalize_character_zh(top)
            moved_any = False
            for sub in subs:
                if sub.lower().startswith("zzz_fix"):
                    continue
                sp = os.path.join(tp, sub)
                if not _dir_has_any_ini(sp):
                    continue
                clean_sub = re.sub(r"^DISABLED_+", "", sub, flags=re.I).strip() or sub
                tname = sanitize_filename(f"{char_zh}-{clean_sub}" if not clean_sub.startswith(char_zh) else clean_sub)
                dst = os.path.join(source_dir, tname)
                i = 2
                while os.path.exists(dst):
                    dst = os.path.join(source_dir, f"{tname}_{i}")
                    i += 1
                shutil.move(sp, dst)
                _ensure_mod_json_and_clean(dst, char_zh, clean_sub)
                normalized += 1
                moved_any = True
            if moved_any:
                try:
                    if not os.listdir(tp):
                        os.rmdir(tp)
                except OSError:
                    pass
    return normalized


def import_folder_to_library(folder_path, source_dir, default_char="绝区零其他"):
    """Import either a single mod folder OR a Rocket-style multi-character folder tree into source_dir."""
    from config import normalize_character_zh
    os.makedirs(source_dir, exist_ok=True)
    folder_path = os.path.normpath(folder_path)
    base_name = os.path.basename(folder_path)
    imported = 0
    skipped_unsafe = []

    def _copy_clean_mod(src_dir, char_name, display_name):
        nonlocal imported
        clean_disp = re.sub(r"^DISABLED_+", "", display_name, flags=re.I).strip() or display_name
        fname = sanitize_filename(f"{char_name}-{clean_disp}" if char_name != "绝区零其他" and not clean_disp.startswith(char_name) else clean_disp)
        dst = os.path.join(source_dir, fname)
        i = 2
        while os.path.exists(dst):
            dst = os.path.join(source_dir, f"{fname}_{i}")
            i += 1
        os.makedirs(dst, exist_ok=True)
        for r, ds, fs in os.walk(src_dir):
            rel = os.path.relpath(r, src_dir)
            out_r = dst if rel == "." else os.path.join(dst, rel)
            os.makedirs(out_r, exist_ok=True)
            for fn in fs:
                if fn.lower().endswith(UNSAFE_EXTS) or fn == "Rocket":
                    if fn.lower().endswith(UNSAFE_EXTS):
                        skipped_unsafe.append(fn)
                    continue
                shutil.copy2(os.path.join(r, fn), os.path.join(out_r, fn))
        _ensure_mod_json_and_clean(dst, char_name, clean_disp)
        imported += 1

    # Case 1: User picked a top-level ZZZ / Mods container holding character directories
    subs = [d for d in sorted(os.listdir(folder_path)) if os.path.isdir(os.path.join(folder_path, d))]
    known_sub_chars = [d for d in subs if _is_known_character_dir(d)]
    if not _dir_has_direct_ini(folder_path) and len(known_sub_chars) >= 2:
        for ch_dir in subs:
            cp = os.path.join(folder_path, ch_dir)
            ch_zh = normalize_character_zh(ch_dir) if _is_known_character_dir(ch_dir) else default_char
            for sub in sorted(os.listdir(cp)):
                sp = os.path.join(cp, sub)
                if os.path.isdir(sp) and not sub.lower().startswith("zzz_fix") and _dir_has_any_ini(sp):
                    _copy_clean_mod(sp, ch_zh, sub)
        return imported, skipped_unsafe

    # Case 2: User picked a single character folder containing multiple mod folders (e.g. 雅\睡衣, 雅\晚礼服)
    if _is_known_character_dir(base_name) and not _dir_has_direct_ini(folder_path) and subs:
        ch_zh = normalize_character_zh(base_name)
        mod_subs = [d for d in subs if not d.lower().startswith("zzz_fix") and _dir_has_any_ini(os.path.join(folder_path, d))]
        if mod_subs:
            for sub in mod_subs:
                _copy_clean_mod(os.path.join(folder_path, sub), ch_zh, sub)
            return imported, skipped_unsafe

    # Case 3: User picked a normal single mod folder (or a folder of flat mods)
    if _dir_has_direct_ini(folder_path) or os.path.isfile(os.path.join(folder_path, "mod.json")):
        _copy_clean_mod(folder_path, default_char, base_name)
    else:
        mod_subs = [d for d in subs if _dir_has_any_ini(os.path.join(folder_path, d))]
        if mod_subs and not any(d.lower() in ("buf", "dds", "textures", "meshes", "hash", "res", "body_shape") for d in subs):
            for sub in mod_subs:
                _copy_clean_mod(os.path.join(folder_path, sub), default_char, sub)
        else:
            _copy_clean_mod(folder_path, default_char, base_name)
    return imported, skipped_unsafe


def scan_local_mods(source_dir, target_dir):
    """Scan all local mods in source_dir (auto-normalizing dropped Rocket folders first)."""
    auto_normalize_source_dir(source_dir)
    mods = []
    if not os.path.isdir(source_dir):
        return mods

    active_names = set()
    if os.path.isdir(target_dir):
        try:
            for name in os.listdir(target_dir):
                active_names.add(name.lower())
        except OSError:
            pass

    for folder_name in sorted(os.listdir(source_dir)):
        if folder_name.startswith("_") or folder_name == "_optimizer_backup":
            continue
        mod_path = os.path.join(source_dir, folder_name)
        if not os.path.isdir(mod_path):
            continue

        meta_path = os.path.join(mod_path, "mod.json")
        meta = {}
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as f:
                    meta = json.load(f)
            except Exception:
                meta = {}

        from config import normalize_character_zh
        character = normalize_character_zh(meta.get("character") or "绝区零其他")
        mod_name = meta.get("modName") or folder_name
        author = meta.get("author") or ""
        url = meta.get("url") or ""
        file_id = str(meta.get("file_id") or "")
        file_name = meta.get("file_name") or ""
        favorite = bool(meta.get("favorite", False))
        if author == "Unknown":
            author = ""
        if url == "Unknown":
            url = ""

        previews = collect_local_preview_images(mod_path)
        preview_field = meta.get("preview")
        if preview_field and preview_field != "default.png":
            pfp = os.path.join(mod_path, preview_field)
            if os.path.isfile(pfp):
                norm_pfp = os.path.normcase(pfp)
                previews = [pfp] + [p for p in previews if os.path.normcase(p) != norm_pfp]

        from hotkey_parser import HOTKEY_PARSER_VERSION, get_latest_ini_mtime
        hotkeys = meta.get("hotkeys")
        cached_ver = meta.get("hotkeys_parser_ver", 0)
        cached_mt = float(meta.get("hotkeys_mtime") or 0.0)
        latest_mt = get_latest_ini_mtime(mod_path)
        hashes = meta.get("hashes")
        size_mb = meta.get("size_mb")
        needs_meta_refresh = (
            not isinstance(hotkeys, list)
            or cached_ver < HOTKEY_PARSER_VERSION
            or (latest_mt > 0 and latest_mt > cached_mt + 0.5)
            or not isinstance(hashes, list)
            or size_mb is None
        )
        if needs_meta_refresh:
            hotkeys = refresh_mod_hotkeys(mod_path)
            hashes = extract_mod_hashes(mod_path)
            size_mb = get_mod_size_mb(mod_path)
            meta_p = os.path.join(mod_path, "mod.json")
            try:
                mobj = {}
                if os.path.isfile(meta_p):
                    with open(meta_p, "r", encoding="utf-8") as mf:
                        mobj = json.load(mf)
                mobj["hashes"] = hashes
                mobj["size_mb"] = size_mb
                with open(meta_p, "w", encoding="utf-8") as mf:
                    json.dump(mobj, mf, ensure_ascii=False, indent=4)
            except Exception:
                pass

        enabled = folder_name.lower() in active_names
        try:
            added_at = float(meta.get("added_at") or os.path.getmtime(mod_path))
        except (OSError, ValueError, TypeError):
            added_at = 0.0
        mods.append({
            "folder_name": folder_name,
            "path": mod_path,
            "mod_name": mod_name,
            "character": character,
            "author": author,
            "url": url,
            "file_id": file_id,
            "file_name": file_name,
            "favorite": favorite,
            "added_at": added_at,
            "previews": previews,
            "thumb": previews[0] if previews else None,
            "hotkeys": hotkeys,
            "hashes": hashes or [],
            "size_mb": float(size_mb or 0.0),
            "enabled": enabled,
        })
    return mods


def _get_shaderfixes_target(target_dir):
    """Resolve ZZMI/ShaderFixes sibling directory next to ZZMI/Mods."""
    if not target_dir:
        return None
    parent = os.path.dirname(os.path.normpath(target_dir))
    return os.path.join(parent, "ShaderFixes")


def _find_mod_shaderfixes_files(mod_dir):
    """Find any raw shader replacement files inside a mod's ShaderFixes folder."""
    found = []
    if not os.path.isdir(mod_dir):
        return found
    for r, ds, fs in os.walk(mod_dir):
        if os.path.basename(r).lower() == "shaderfixes":
            for fn in sorted(fs):
                fl = fn.lower()
                if fl.endswith((".txt", ".bin", ".hlsl", ".ini")) and not fl.startswith("."):
                    found.append((fn, os.path.join(r, fn)))
    return found


def _sync_mod_shaderfixes(mod_info, target_dir, enable):
    """Install or uninstall raw ShaderFixes files for mods like Censor Remover (tracked via manifest)."""
    sf_target = _get_shaderfixes_target(target_dir)
    if not sf_target:
        return 0
    manifest_path = os.path.join(sf_target, ".zenmod_manifest.json")
    manifest = {}
    if os.path.isfile(manifest_path):
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                manifest = json.load(f)
        except Exception:
            manifest = {}

    key = mod_info["folder_name"]
    changed = 0
    if enable:
        sf_files = _find_mod_shaderfixes_files(mod_info["path"])
        if not sf_files:
            return 0
        os.makedirs(sf_target, exist_ok=True)
        installed_names = []
        for fn, src in sf_files:
            dst = os.path.join(sf_target, fn)
            shutil.copy2(src, dst)
            installed_names.append(fn)
            changed += 1
        manifest[key] = installed_names
    else:
        old_names = manifest.pop(key, [])
        if not old_names:
            # Fallback: if enabled before manifest existed, match filenames from mod's ShaderFixes
            old_names = [fn for fn, _ in _find_mod_shaderfixes_files(mod_info["path"])]
        still_used = set()
        for other_k, fns in manifest.items():
            still_used.update(n.lower() for n in fns)
        for fn in old_names:
            if fn.lower() in still_used:
                continue
            fp = os.path.join(sf_target, fn)
            if os.path.isfile(fp):
                try:
                    os.remove(fp)
                    changed += 1
                except OSError:
                    pass

    if manifest or os.path.isfile(manifest_path):
        os.makedirs(sf_target, exist_ok=True)
        try:
            with open(manifest_path, "w", encoding="utf-8") as f:
                json.dump(manifest, f, indent=2, ensure_ascii=False)
        except OSError:
            pass
    return changed


def set_mod_enabled(mod_info, target_dir, enable, trigger_f10=False):
    link_path = os.path.join(target_dir, mod_info["folder_name"])
    if enable:
        create_junction(link_path, mod_info["path"])
    else:
        remove_junction_safe(link_path)
    _sync_mod_shaderfixes(mod_info, target_dir, enable)
    mod_info["enabled"] = enable
    if trigger_f10:
        simulate_f10()


def disable_all_mods(source_dir, target_dir):
    """Remove all junctions in target_dir and any ZenMod-managed ShaderFixes files cleanly."""
    removed = 0
    if not os.path.isdir(target_dir):
        return 0
    for name in os.listdir(target_dir):
        p = os.path.join(target_dir, name)
        if is_junction(p):
            remove_junction_safe(p)
            removed += 1
    # Also clean up all ZenMod-managed ShaderFixes files
    sf_target = _get_shaderfixes_target(target_dir)
    if sf_target:
        manifest_path = os.path.join(sf_target, ".zenmod_manifest.json")
        if os.path.isfile(manifest_path):
            try:
                with open(manifest_path, "r", encoding="utf-8") as f:
                    manifest = json.load(f)
                for fns in manifest.values():
                    for fn in fns:
                        fp = os.path.join(sf_target, fn)
                        if os.path.isfile(fp):
                            try:
                                os.remove(fp)
                            except OSError:
                                pass
                with open(manifest_path, "w", encoding="utf-8") as f:
                    json.dump({}, f)
            except Exception:
                pass
    return removed


def update_local_mod_meta(mod_info, **updates):
    """Persist metadata edits (modName, character, favorite, preview) into mod.json."""
    meta_path = os.path.join(mod_info["path"], "mod.json")
    meta = {}
    if os.path.isfile(meta_path):
        try:
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
        except Exception:
            meta = {}
    meta.update(updates)
    if "character" in updates:
        meta["category"] = updates["character"]
        meta["tags"] = [updates["character"]]
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=4, ensure_ascii=False)

    if "modName" in updates:
        mod_info["mod_name"] = updates["modName"]
    if "character" in updates:
        mod_info["character"] = updates["character"]
    if "favorite" in updates:
        mod_info["favorite"] = bool(updates["favorite"])
    if "preview" in updates:
        pfp = os.path.join(mod_info["path"], updates["preview"])
        if os.path.isfile(pfp):
            mod_info["thumb"] = pfp
            norm = os.path.normcase(pfp)
            mod_info["previews"] = [pfp] + [p for p in mod_info.get("previews", []) if os.path.normcase(p) != norm]


def set_custom_mod_preview(mod_info, img_src_path):
    """Copy a chosen image into the mod folder as custom preview and update mod.json."""
    ext = os.path.splitext(img_src_path)[1].lower()
    if ext not in IMG_EXTS:
        ext = ".png"
    target_name = f"preview_custom{ext}"
    dst = os.path.join(mod_info["path"], target_name)
    if os.path.normcase(os.path.abspath(img_src_path)) != os.path.normcase(os.path.abspath(dst)):
        shutil.copy2(img_src_path, dst)
    update_local_mod_meta(mod_info, preview=target_name)
    return dst


def delete_local_mod(mod_info, target_dir):
    link_path = os.path.join(target_dir, mod_info["folder_name"])
    if os.path.exists(link_path) or is_junction(link_path):
        remove_junction_safe(link_path)
    _sync_mod_shaderfixes(mod_info, target_dir, False)
    if os.path.isdir(mod_info["path"]):
        shutil.rmtree(mod_info["path"])


def _find_7z_exe():
    """Locate bundled or system 7z.exe (supports .rar / RAR5 / .7z / .zip)."""
    candidates = []
    # 1. Bundled alongside script or PyInstaller bundle
    app_dir = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(app_dir, "bin", "7z.exe"))
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        candidates.append(os.path.join(exe_dir, "bin", "7z.exe"))
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            candidates.append(os.path.join(meipass, "bin", "7z.exe"))
    # 2. PATH
    w = shutil.which("7z") or shutil.which("7za")
    if w:
        candidates.append(w)
    # 3. Standard Windows locations
    candidates.extend([
        r"C:\Program Files\7-Zip\7z.exe",
        r"C:\Program Files (x86)\7-Zip\7z.exe",
    ])
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def _extract_archive(archive_path, out_dir):
    """Extract .zip / .rar / .7z reliably using zipfile, bundled 7z.exe, patoolib, or Windows tar."""
    ext = os.path.splitext(archive_path)[1].lower()
    if ext == ".zip":
        try:
            with zipfile.ZipFile(archive_path, "r") as zf:
                zf.extractall(out_dir)
            return
        except Exception:
            pass  # Fall through to 7z for Deflate64 / non-standard zip

    seven_z = _find_7z_exe()
    if seven_z:
        res = subprocess.run(
            [seven_z, "x", "-y", f"-o{out_dir}", archive_path],
            capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if res.returncode == 0:
            return
        err_7z = (res.stderr or res.stdout or b"").decode("utf-8", errors="replace").strip()
    else:
        err_7z = "未找到 7z.exe"

    # Fallback: patoolib
    try:
        patoolib.extract_archive(archive_path, outdir=out_dir, verbosity=-1)
        return
    except Exception as e_patool:
        # Final fallback: Windows built-in bsdtar (supports zip/7z/some rar)
        tar_exe = shutil.which("tar")
        if tar_exe:
            res = subprocess.run(
                [tar_exe, "-xf", archive_path, "-C", out_dir],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if res.returncode == 0:
                return
        raise RuntimeError(f"解压失败（7z: {err_7z}；patool: {e_patool}）")


def import_archive_to_library(archive_path, source_dir, character="绝区零其他", mod_name=None, author="", url="", preview_bytes=None, preview_ext=".jpg", file_id="", file_name=""):
    """Safely extract archive into source_dir, skipping any unsafe executables/scripts, and write mod.json."""
    os.makedirs(source_dir, exist_ok=True)
    base_name = sanitize_filename(mod_name or os.path.splitext(os.path.basename(archive_path))[0])
    folder_base = f"{character}-{base_name}" if character and not base_name.startswith(character) and character != "绝区零其他" else base_name
    folder_name = sanitize_filename(folder_base)

    dest_path = os.path.join(source_dir, folder_name)
    idx = 2
    while os.path.exists(dest_path):
        dest_path = os.path.join(source_dir, f"{folder_name}_{idx}")
        idx += 1

    skipped_unsafe = []
    copied_files = 0
    with tempfile.TemporaryDirectory() as tmp_dir:
        _extract_archive(archive_path, tmp_dir)

        # Unwrap single top-level directory
        items = os.listdir(tmp_dir)
        if not items:
            raise RuntimeError("压缩包为空或下载不完整，解压后未找到任何文件")
        src_root = tmp_dir
        if len(items) == 1 and os.path.isdir(os.path.join(tmp_dir, items[0])):
            src_root = os.path.join(tmp_dir, items[0])

        # Copy while filtering unsafe executable/script files
        os.makedirs(dest_path, exist_ok=True)
        for r, ds, fs in os.walk(src_root):
            rel = os.path.relpath(r, src_root)
            out_r = dest_path if rel == "." else os.path.join(dest_path, rel)
            os.makedirs(out_r, exist_ok=True)
            for fn in fs:
                if fn.lower().endswith(UNSAFE_EXTS):
                    skipped_unsafe.append(fn)
                    continue
                shutil.copy2(os.path.join(r, fn), os.path.join(out_r, fn))
                copied_files += 1

    if copied_files == 0:
        shutil.rmtree(dest_path, ignore_errors=True)
        raise RuntimeError("解压后的压缩包内没有有效的 Mod 文件")

    # Save downloaded preview image if provided
    preview_filename = "default.png"
    if preview_bytes:
        preview_filename = f"preview{preview_ext}"
        with open(os.path.join(dest_path, preview_filename), "wb") as f:
            f.write(preview_bytes)
    else:
        found = collect_local_preview_images(dest_path)
        if found:
            if os.path.normcase(os.path.dirname(found[0])) == os.path.normcase(dest_path):
                preview_filename = os.path.basename(found[0])
            else:
                pext = os.path.splitext(found[0])[1].lower()
                preview_filename = f"preview{pext}"
                shutil.copy2(found[0], os.path.join(dest_path, preview_filename))

    mod_json = {
        "author": author or "Unknown",
        "character": character or "绝区零其他",
        "url": url or "Unknown",
        "file_id": str(file_id) if file_id else "",
        "file_name": file_name or "",
        "favorite": False,
        "added_at": time.time(),
        "tags": [character] if character else [],
        "category": character or "绝区零其他",
        "description": f"{character} - {base_name}",
        "hotkeys": parse_ini_hotkeys(dest_path),
        "preview": preview_filename,
        "id": hashlib.md5(dest_path.encode("utf-8")).hexdigest(),
        "location": dest_path,
        "modName": base_name,
    }
    with open(os.path.join(dest_path, "mod.json"), "w", encoding="utf-8") as f:
        json.dump(mod_json, f, indent=4, ensure_ascii=False)

    return dest_path, os.path.basename(dest_path), skipped_unsafe


def simulate_f10():
    if not win32api:
        return False
    try:
        VK_F10 = 0x79
        win32api.keybd_event(VK_F10, 0, 0, 0)
        time.sleep(0.05)
        win32api.keybd_event(VK_F10, 0, win32con.KEYEVENTF_KEYUP, 0)
        return True
    except Exception:
        return False


def launch_xxmi_zzz(xxmi_exe, nogui=True):
    if not os.path.isfile(xxmi_exe):
        raise FileNotFoundError(f"找不到 XXMI Launcher：{xxmi_exe}")
    work_dir = os.path.dirname(xxmi_exe)
    args = "--nogui --xxmi ZZMI" if nogui else "--xxmi ZZMI"
    show_cmd = 0 if nogui else 1  # SW_HIDE for silent direct launch, SW_SHOWNORMAL for GUI
    import ctypes
    # ShellExecuteW properly triggers Windows UAC prompt when the target exe requires elevation
    ret = ctypes.windll.shell32.ShellExecuteW(
        None,
        "open",
        xxmi_exe,
        args,
        work_dir,
        show_cmd,
    )
    if ret <= 32:
        # Fallback to explicit runas if needed
        ret2 = ctypes.windll.shell32.ShellExecuteW(
            None,
            "runas",
            xxmi_exe,
            args,
            work_dir,
            show_cmd,
        )
        if ret2 <= 32:
            if ret2 == 5:
                return False  # User cancelled UAC prompt
            raise RuntimeError(f"启动 XXMI 失败（Windows 错误码：{ret2}）")
    return True


def open_folder(path):
    if os.path.exists(path):
        os.startfile(path)


def dir_size_mb(path):
    total = 0
    if not os.path.isdir(path):
        return 0.0
    for r, _, fs in os.walk(path):
        for fn in fs:
            try:
                total += os.path.getsize(os.path.join(r, fn))
            except OSError:
                pass
    return total / (1024 * 1024)
