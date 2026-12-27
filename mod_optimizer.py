# -*- coding: utf-8 -*-
"""Portable Mod Performance Auditor & One-Click Optimizer for ZenMod Hub."""
import ctypes, math, os, re, shutil, struct, subprocess, sys, tempfile
from config import APP_DIR

DXGI_TO_TARGET = {
    28: ("BC7_UNORM", 98), 29: ("BC7_UNORM_SRGB", 99),
    87: ("BC7_UNORM", 98), 91: ("BC7_UNORM_SRGB", 99),
    95: ("BC6H_UF16", 95), 98: ("BC7_UNORM", 98), 99: ("BC7_UNORM_SRGB", 99),
    71: ("BC1_UNORM", 71), 72: ("BC1_UNORM_SRGB", 72),
    77: ("BC3_UNORM", 77), 78: ("BC3_UNORM_SRGB", 78), 83: ("BC5_UNORM", 83),
}
_SKIP_DDS_HINTS = ("toggles\\", "panel.dds", "icons.dds", "button", "cursor", "menu", "lut")

def find_texconv():
    cands = []
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        cands.append(os.path.join(sys._MEIPASS, "bin", "texconv.exe"))
    cands.append(os.path.join(APP_DIR, "bin", "texconv.exe"))
    cands.append(os.path.join(os.path.dirname(APP_DIR), "ZZZ_ModWorkshop", "tools", "texconv", "texconv.exe"))
    for p in cands:
        if os.path.isfile(p):
            return p
    return shutil.which("texconv.exe") or ""

def find_d3dcompiler(xxmi_root=""):
    cands = []
    if xxmi_root:
        cands.append(os.path.join(xxmi_root, "ZZMI", "d3dcompiler_47.dll"))
    cands.append(os.path.join(os.path.dirname(APP_DIR), "XXMI-Launcher", "ZZMI", "d3dcompiler_47.dll"))
    cands.append(r"C:\Windows\System32\d3dcompiler_47.dll")
    for p in cands:
        if os.path.isfile(p):
            return p
    return "d3dcompiler_47.dll"

def inspect_dds(path):
    try:
        with open(path, "rb") as f:
            hdr = f.read(148)
        if len(hdr) < 128 or hdr[:4] != b"DDS ":
            return None
        h, w = struct.unpack_from("<II", hdr, 12)
        mips = struct.unpack_from("<I", hdr, 28)[0]
        pf_flags = struct.unpack_from("<I", hdr, 80)[0]
        fourcc = hdr[84:88]
        rgb_bits = struct.unpack_from("<I", hdr, 88)[0]
        dxgi = struct.unpack_from("<I", hdr, 128)[0] if (fourcc == b"DX10" and len(hdr) >= 148) else None
        is_uncomp = (fourcc != b"DX10" and not (pf_flags & 0x4) and rgb_bits in (24, 32)) or dxgi in (28, 29, 87, 91)
        return (w, h, mips, dxgi, is_uncomp, os.path.getsize(path))
    except OSError:
        return None

def get_backup_dir(mods_library, folder_name):
    return os.path.join(mods_library, "_optimizer_backup", folder_name)

def audit_single_mod(mod_info, mods_library=""):
    mod_path = mod_info.get("path", "")
    folder_name = mod_info.get("folder_name", "")
    rep = {
        "mod_info": mod_info, "dds_count": 0, "dds_mb": 0.0, "buf_mb": 0.0,
        "oversized_dds": [], "uncompressed_dds": [], "nomip_dds": [], "hlsl_stalls": [],
        "est_save_mb": 0.0,
        "has_backup": bool(mods_library and os.path.isdir(get_backup_dir(mods_library, folder_name))),
    }
    if not mod_path or not os.path.isdir(mod_path):
        return rep
    hlsl_1x1, inis = [], []
    for r, ds, fs in os.walk(mod_path):
        ds[:] = [d for d in ds if not d.upper().startswith("DISABLED") and d.lower() not in ("backup_orig", "templates", "__pycache__")]
        for fn in sorted(fs):
            fp = os.path.join(r, fn)
            low = fn.lower()
            rel = os.path.relpath(fp, mod_path)
            if low.endswith(".dds") and not low.startswith("disabled"):
                info = inspect_dds(fp)
                if not info:
                    continue
                w, h, mips, dxgi, is_uncomp, sz = info
                rep["dds_count"] += 1
                rep["dds_mb"] += sz / 1048576.0
                if any(k in rel.lower() for k in _SKIP_DDS_HINTS):
                    continue
                pow2 = (w & (w - 1) == 0) and (h & (h - 1) == 0) and w > 0 and h > 0
                if not pow2 or (dxgi not in DXGI_TO_TARGET and not is_uncomp):
                    continue
                if max(w, h) > 4096:
                    rep["oversized_dds"].append((rel, fp, info))
                    rep["est_save_mb"] += (sz * 0.75) / 1048576.0
                elif is_uncomp and max(w, h) >= 512:
                    rep["uncompressed_dds"].append((rel, fp, info))
                    rep["est_save_mb"] += (sz * 0.67) / 1048576.0
                elif mips <= 1 and max(w, h) >= 512:
                    rep["nomip_dds"].append((rel, fp, info))
            elif low.endswith((".buf", ".ib")):
                try:
                    rep["buf_mb"] += os.path.getsize(fp) / 1048576.0
                except OSError:
                    pass
            elif low.endswith(".hlsl"):
                try:
                    txt = open(fp, "r", encoding="utf-8", errors="ignore").read()
                    if re.search(r"\[numthreads\(\s*1\s*,\s*1\s*,\s*1\s*\)\]", txt, re.I) and "base" in txt:
                        hlsl_1x1.append((rel, fp))
                except OSError:
                    pass
            elif low.endswith(".ini") and not fn.upper().startswith("DISABLED"):
                inis.append((rel, fp))
    for ini_rel, ini_fp in inis:
        if not hlsl_1x1:
            break
        try:
            itxt = open(ini_fp, "r", encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        for hlsl_rel, hlsl_fp in hlsl_1x1:
            if os.path.basename(hlsl_rel).lower() in itxt.lower():
                m_d = re.search(r"(?m)^\s*Dispatch\s*=\s*(\d+)\s*,\s*1\s*,\s*1", itxt, re.I)
                if m_d and int(m_d.group(1)) >= 1000:
                    rep["hlsl_stalls"].append({
                        "hlsl_rel": hlsl_rel, "hlsl_fp": hlsl_fp,
                        "ini_rel": ini_rel, "ini_fp": ini_fp, "dispatch_n": int(m_d.group(1)),
                    })
    return rep

def _run_texconv(texconv, cmd_base, use_gpu=True):
    cmd = list(cmd_base)
    if use_gpu:
        cmd.insert(1, "-gpu")
        cmd.insert(2, "0")
    creationflags = 0x08000000 if os.name == "nt" else 0
    return subprocess.run(cmd, capture_output=True, creationflags=creationflags)

def _optimize_hlsl_stall(stall, bak_dir, xxmi_root=""):
    hlsl_fp, ini_fp = stall["hlsl_fp"], stall["ini_fp"]
    for src_fp, rel in ((hlsl_fp, stall["hlsl_rel"]), (ini_fp, stall["ini_rel"])):
        bp = os.path.join(bak_dir, rel)
        os.makedirs(os.path.dirname(bp), exist_ok=True)
        if not os.path.exists(bp):
            shutil.copy2(src_fp, bp)
    txt = open(hlsl_fp, "r", encoding="utf-8", errors="ignore").read()
    new_txt = re.sub(r"\[numthreads\(\s*1\s*,\s*1\s*,\s*1\s*\)\]", "[numthreads(64, 1, 1)]", txt, count=1, flags=re.I)
    if "GetDimensions" not in new_txt:
        new_txt = re.sub(
            r"(uint\s+i\s*=\s*threadID\.x\s*;)",
            "uint _cnt, _str; base.GetDimensions(_cnt, _str);\n    \\1\n    if (i >= _cnt) return;",
            new_txt, count=1,
        )
    try:
        dll = ctypes.windll.LoadLibrary(find_d3dcompiler(xxmi_root))
        code_blob, err_blob = ctypes.c_void_p(), ctypes.c_void_p()
        b_src = new_txt.encode("utf-8")
        hr = dll.D3DCompile(
            ctypes.c_char_p(b_src), ctypes.c_size_t(len(b_src)),
            os.path.basename(hlsl_fp).encode("ascii", errors="ignore"),
            None, None, b"main", b"cs_5_0", 0, 0,
            ctypes.byref(code_blob), ctypes.byref(err_blob),
        )
        if hr != 0:
            return False, f"HLSL 编译失败 (hr=0x{hr & 0xFFFFFFFF:08X})"
    except Exception:
        pass
    with open(hlsl_fp, "w", encoding="utf-8", newline="\n") as f:
        f.write(new_txt)
    itxt = open(ini_fp, "r", encoding="utf-8", errors="ignore").read()
    new_disp = math.ceil(stall["dispatch_n"] / 64)
    itxt = re.sub(
        r"(?m)^(\s*Dispatch\s*=\s*)" + str(stall["dispatch_n"]) + r"(\s*,\s*1\s*,\s*1)",
        rf"\g<1>{new_disp}\g<2>", itxt,
    )
    with open(ini_fp, "w", encoding="utf-8") as f:
        f.write(itxt)
    return True, f"Dispatch {stall['dispatch_n']} -> {new_disp}"

def optimize_mod_report(report, mods_library, downscale_8k=True, xxmi_root="", progress_cb=None):
    texconv = find_texconv()
    mod_info = report["mod_info"]
    bak_dir = get_backup_dir(mods_library, mod_info["folder_name"])
    os.makedirs(bak_dir, exist_ok=True)
    dds_tasks = []
    if downscale_8k:
        for rel, fp, info in report["oversized_dds"]:
            dds_tasks.append((rel, fp, info, True))
    for rel, fp, info in report["uncompressed_dds"]:
        dds_tasks.append((rel, fp, info, False))
    for rel, fp, info in report["nomip_dds"]:
        dds_tasks.append((rel, fp, info, False))
    total = len(dds_tasks) + len(report["hlsl_stalls"])
    if total == 0:
        return 0, 0, 0.0, "无需优化"
    if dds_tasks and not texconv:
        return 0, len(dds_tasks), 0.0, "未找到 texconv.exe"
    ok = fail = done = 0
    before_bytes = after_bytes = 0
    gpu_ok = True
    tmp_dir = tempfile.mkdtemp(prefix="zenmod_opt_")
    try:
        for idx, (rel, fp, info, do_downscale) in enumerate(dds_tasks, 1):
            w, h, mips, dxgi, is_uncomp, sz = info
            before_bytes += sz
            if progress_cb:
                progress_cb(done, total, f"{mod_info['mod_name']}: {os.path.basename(rel)}")
            if dxgi in DXGI_TO_TARGET:
                target_fmt, target_dxgi = DXGI_TO_TARGET[dxgi]
            else:
                target_fmt, target_dxgi = ("BC7_UNORM_SRGB", 99) if "diffuse" in rel.lower() else ("BC7_UNORM", 98)
            tw, th = (min(w, 4096), min(h, 4096)) if do_downscale else (w, h)
            bak_path = os.path.join(bak_dir, rel)
            os.makedirs(os.path.dirname(bak_path), exist_ok=True)
            if not os.path.exists(bak_path):
                shutil.copy2(fp, bak_path)
            sub = os.path.join(tmp_dir, str(idx))
            out_dir = os.path.join(sub, "out")
            os.makedirs(out_dir, exist_ok=True)
            in_ascii = os.path.join(sub, "input.dds")
            shutil.copy2(fp, in_ascii)
            cmd_base = [texconv, "-f", target_fmt, "-m", "0", "-y", "-o", out_dir]
            if do_downscale:
                cmd_base.extend(["-w", str(tw), "-h", str(th)])
            cmd_base.append(in_ascii)
            proc = _run_texconv(texconv, cmd_base, use_gpu=gpu_ok)
            out_file = os.path.join(out_dir, "input.dds")
            if (proc.returncode != 0 or not os.path.exists(out_file)) and gpu_ok:
                gpu_ok = False
                proc = _run_texconv(texconv, cmd_base, use_gpu=False)
            new_info = inspect_dds(out_file) if os.path.exists(out_file) else None
            if proc.returncode == 0 and new_info and new_info[0] == tw and new_info[1] == th and new_info[2] > 1 and new_info[3] == target_dxgi:
                shutil.copy2(out_file, fp)
                after_bytes += os.path.getsize(fp)
                ok += 1
            else:
                after_bytes += sz
                fail += 1
            shutil.rmtree(sub, ignore_errors=True)
            done += 1
        for stall in report["hlsl_stalls"]:
            if progress_cb:
                progress_cb(done, total, f"{mod_info['mod_name']}: {os.path.basename(stall['hlsl_rel'])}")
            s_ok, _ = _optimize_hlsl_stall(stall, bak_dir, xxmi_root)
            if s_ok: ok += 1
            else: fail += 1
            done += 1
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    saved_mb = (before_bytes - after_bytes) / 1048576.0
    mode_tag = "GPU" if gpu_ok else "CPU 兜底"
    return ok, fail, saved_mb, f"{mode_tag}模式完成 {ok} 项（失败 {fail}）"

def restore_mod_backup(mod_info, mods_library):
    bak_dir = get_backup_dir(mods_library, mod_info["folder_name"])
    if not os.path.isdir(bak_dir):
        return 0
    restored = 0
    for r, _, fs in os.walk(bak_dir):
        for fn in fs:
            bf = os.path.join(r, fn)
            rel = os.path.relpath(bf, bak_dir)
            dst = os.path.join(mod_info["path"], rel)
            if os.path.isdir(os.path.dirname(dst)):
                shutil.copy2(bf, dst)
                restored += 1
    shutil.rmtree(bak_dir, ignore_errors=True)
    return restored
