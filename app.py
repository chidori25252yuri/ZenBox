import re
import sys
import os
import threading
from collections import Counter
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QFrame, QLabel, QPushButton, QLineEdit, QComboBox, QCheckBox,
    QListWidget, QListWidgetItem, QListView, QStackedWidget,
    QFileDialog, QMessageBox, QInputDialog, QSizePolicy, QScrollArea,
)
from PyQt6.QtCore import Qt, QSize, QTimer, QThreadPool
from PyQt6.QtGui import QIcon, QCursor

from config import (
    APP_ICON_PATH, CACHE_DIR, ZZZ_CHARACTERS,
    ZZZ_CAT_BANGBOOS, ZZZ_CAT_OTHERS, ZZZ_CAT_UI,
    load_settings, save_settings, load_presets, save_presets,
    sync_xxmi_game_folder, find_character_icon, get_zh_name_for_en,
    get_character_sort_key, normalize_character_zh,
)
from mod_ops import (
    scan_local_mods, set_mod_enabled, disable_all_mods, delete_local_mod,
    update_local_mod_meta, set_custom_mod_preview,
    import_archive_to_library, import_folder_to_library,
    simulate_f10, launch_xxmi_zzz, open_folder, dir_size_mb, mods_have_hash_conflict,
)
from net import (
    get_image_manager, fetch_gb_mods, extract_gb_previews,
    download_file_with_progress, download_preview_bytes,
    clear_all_caches, BgWorker, run_in_pool,
)
from logger import setup_logging, get_logger, LOG_DIR, LOG_FILE
from widgets import (
    APP_STYLESHEET, enable_dark_titlebar, make_avatar_icon, LogoBadge, SpinnerWidget,
    HdLightboxDialog, LocalModCard, OnlineModCard, _LOCAL_THUMB_CACHE,
    FilePickerDialog, DownloadDockWidget, HelpGuideDialog, HotkeysDialog, ToastOverlay,
)


class ZenModHubWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = load_settings()
        self.presets = load_presets()
        self.image_manager = get_image_manager()
        self.threadpool = QThreadPool.globalInstance()

        self.local_mods = []
        self.local_cards = {}
        self.selected_group_variants = {}  # folder_name -> LocalModCard
        self.local_char_filter = "__ALL__"
        self.local_state_filter = "all"  # all | enabled | fav | disabled

        self.online_cat_id = None  # None = all ZZZ
        self.online_cat_zh = "绝区零其他"
        self.online_page = 1
        self.online_loading = False
        self.online_has_next = False
        self.online_seq = 0
        self.online_loaded_once = False
        self.active_downloads = {}  # mod_id -> {name, progress, ...}
        self.failed_downloads = {}  # mod_id -> {name, error, retry_ctx}
        self.online_cards = {}      # mod_id -> OnlineModCard
        self.installed_urls = set()
        self.installed_names = set()
        self.installed_file_ids = set()

        self.setWindowTitle("ZenBox")
        if os.path.isfile(APP_ICON_PATH):
            self.setWindowIcon(QIcon(APP_ICON_PATH))
        self.resize(1380, 860)
        self.setMinimumSize(1080, 680)
        self.setAcceptDrops(True)
        enable_dark_titlebar(self)

        self._build_ui()
        self.toast = ToastOverlay(self)
        self.download_dock = DownloadDockWidget(self)
        self.download_dock.cancel_all_requested.connect(self._on_cancel_all_downloads)
        self.download_dock.cancel_one_requested.connect(self._on_cancel_by_id)
        self.download_dock.retry_one_requested.connect(self._on_retry_download)
        self.download_dock.dismiss_one_requested.connect(self._on_dismiss_failed_download)
        if self.cfg.get("game_folder"):
            sync_xxmi_game_folder(self.cfg.get("xxmi_root"), self.cfg["game_folder"])
        self.reload_local_mods()
        QTimer.singleShot(350, self._check_first_run)

    def _check_first_run(self):
        game_ok = bool(self.cfg.get("game_folder") and os.path.isfile(os.path.join(self.cfg["game_folder"], "ZenlessZoneZero.exe")))
        if not self.cfg.get("first_run_guide_shown", False):
            self.cfg["first_run_guide_shown"] = True
            save_settings(self.cfg)
            if not game_ok:
                self.switch_tab(2)
                self.toast.show_toast("⚠ 未自动找到《绝区零》，请在设置页点击「更改」选择游戏目录", 6000)
            HelpGuideDialog(self).exec()
        elif not game_ok:
            self.toast.show_toast("⚠ 尚未配置《绝区零》游戏目录，请到「⚙️ 设置与状态」里选择", 5500)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "download_dock"):
            self.download_dock.reposition()
        if hasattr(self, "toast") and self.toast.isVisible():
            pr = self.rect()
            self.toast.move(pr.center().x() - self.toast.width() // 2, pr.height() - self.toast.height() - 28)

    # ------------------------------------------------------------------
    # Drag & Drop archive import anywhere on the window
    # ------------------------------------------------------------------
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            for u in event.mimeData().urls():
                lp = u.toLocalFile()
                if os.path.isdir(lp) or lp.lower().endswith((".zip", ".rar", ".7z")):
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event):
        archives, folders = [], []
        for u in event.mimeData().urls():
            lp = u.toLocalFile()
            if os.path.isdir(lp):
                folders.append(lp)
            elif lp.lower().endswith((".zip", ".rar", ".7z")):
                archives.append(lp)
        if archives:
            self._import_archives_interactive(archives)
        if folders:
            self._import_folders_interactive(folders)

    # ------------------------------------------------------------------
    # UI Layout
    # ------------------------------------------------------------------
    def _build_ui(self):
        root = QWidget()
        root.setObjectName("RootWidget")
        self.setCentralWidget(root)
        main_lay = QVBoxLayout(root)
        main_lay.setContentsMargins(0, 0, 0, 0)
        main_lay.setSpacing(0)

        # === Top Header Bar ===
        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        top_bar.setFixedHeight(64)
        top_lay = QHBoxLayout(top_bar)
        top_lay.setContentsMargins(20, 0, 20, 0)
        top_lay.setSpacing(14)

        # Brand (strictly vertically centered)
        brand_widget = QWidget()
        brand_widget.setFixedHeight(40)
        brand_box = QHBoxLayout(brand_widget)
        brand_box.setContentsMargins(0, 0, 0, 0)
        brand_box.setSpacing(10)
        brand_box.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        logo = LogoBadge(36)
        brand_box.addWidget(logo, 0, Qt.AlignmentFlag.AlignVCenter)

        title_widget = QWidget()
        title_widget.setFixedHeight(36)
        title_col = QVBoxLayout(title_widget)
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(1)
        title_col.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        t1 = QLabel("ZENBOX")
        t1.setStyleSheet("font-size: 14px; font-weight: 900; letter-spacing: 0.8px; color: #ffffff;")
        t2 = QLabel("绝区零 Mod 管理")
        t2.setStyleSheet("font-size: 10px; color: #7f8a9c;")
        title_col.addWidget(t1)
        title_col.addWidget(t2)
        brand_box.addWidget(title_widget, 0, Qt.AlignmentFlag.AlignVCenter)
        top_lay.addWidget(brand_widget, 0, Qt.AlignmentFlag.AlignVCenter)
        top_lay.addSpacing(20)

        # Navigation tabs
        self.nav_local = QPushButton("📦 本地库")
        self.nav_online = QPushButton("🌐 在线发现")
        self.nav_settings = QPushButton("⚙️ 设置")
        for idx, btn in enumerate((self.nav_local, self.nav_online, self.nav_settings)):
            btn.setObjectName("NavTab")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, i=idx: self.switch_tab(i))
            top_lay.addWidget(btn)

        guide_btn = QPushButton("📖 教程")
        guide_btn.setObjectName("NavTab")
        guide_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        guide_btn.setToolTip("打开新手快速上手教程")
        guide_btn.clicked.connect(lambda: HelpGuideDialog(self).exec())
        top_lay.addWidget(guide_btn)

        top_lay.addStretch()

        # Right action controls
        self.enabled_pill = QLabel("已启用 0")
        self.enabled_pill.setFixedHeight(32)
        self.enabled_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.enabled_pill.setStyleSheet(
            "background-color: rgba(197, 240, 34, 0.12); color: #c5f022; "
            "border: 1px solid rgba(197, 240, 34, 0.35); border-radius: 10px; "
            "padding: 0px 14px; font-size: 13px; font-weight: 700;"
        )
        top_lay.addWidget(self.enabled_pill)

        f10_btn = QPushButton("🔄 F10 刷新")
        f10_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        f10_btn.setToolTip("向游戏发送 F10 立即重载 Mod")
        f10_btn.clicked.connect(self.on_manual_f10)
        top_lay.addWidget(f10_btn)

        launch_btn = QPushButton("🚀 启动绝区零")
        launch_btn.setObjectName("LaunchBtn")
        launch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        launch_btn.setToolTip("通过开源 XXMI 加载所有已启用的 Mod 并启动游戏")
        launch_btn.clicked.connect(lambda _=False: self.on_launch_game(nogui=True))
        top_lay.addWidget(launch_btn)

        main_lay.addWidget(top_bar)

        # === Stacked Pages ===
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_local_page())
        self.stack.addWidget(self._build_online_page())
        self.stack.addWidget(self._build_settings_page())
        main_lay.addWidget(self.stack, 1)

        self.switch_tab(0)

    def switch_tab(self, idx):
        self.stack.setCurrentIndex(idx)
        for i, btn in enumerate((self.nav_local, self.nav_online, self.nav_settings)):
            btn.setProperty("active", "true" if i == idx else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        if idx == 1 and not self.online_loaded_once:
            self.online_loaded_once = True
            self.fetch_online_mods()
        elif idx == 2:
            self._refresh_settings_stats()

    # ------------------------------------------------------------------
    # Page 1: Local Mod Library
    # ------------------------------------------------------------------
    def _build_local_page(self):
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # Left character sidebar
        side = QFrame()
        side.setObjectName("SideBar")
        side.setFixedWidth(238)
        slay = QVBoxLayout(side)
        slay.setContentsMargins(10, 12, 10, 10)
        slay.setSpacing(8)

        self.local_char_search = QLineEdit()
        self.local_char_search.setPlaceholderText("筛选角色...")
        self.local_char_search.setClearButtonEnabled(True)
        self.local_char_search.textChanged.connect(self._filter_local_sidebar)
        slay.addWidget(self.local_char_search)

        self.local_char_list = QListWidget()
        self.local_char_list.setObjectName("CharSidebar")
        self.local_char_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.local_char_list.setIconSize(QSize(26, 26))
        self.local_char_list.currentItemChanged.connect(self._on_local_char_selected)
        slay.addWidget(self.local_char_list, 1)
        lay.addWidget(side)

        # Right main area
        right = QWidget()
        rlay = QVBoxLayout(right)
        rlay.setContentsMargins(0, 0, 0, 0)
        rlay.setSpacing(0)

        # Toolbar
        tb = QFrame()
        tb.setObjectName("ToolBar")
        tb.setFixedHeight(58)
        tbl = QHBoxLayout(tb)
        tbl.setContentsMargins(18, 0, 18, 0)
        tbl.setSpacing(10)

        self.local_search = QLineEdit()
        self.local_search.setPlaceholderText("搜索 Mod 或角色，支持拖入压缩包")
        self.local_search.setClearButtonEnabled(True)
        self.local_search.textChanged.connect(self._render_local_grid)
        tbl.addWidget(self.local_search, 1)

        self.local_sort = QComboBox()
        self.local_sort.addItem("最新下载优先", "newest")
        self.local_sort.addItem("收藏置顶优先", "favorite")
        self.local_sort.addItem("按角色顺序", "character")
        self.local_sort.addItem("按名称 A-Z", "name")
        self.local_sort.setToolTip("调整本地 Mod 排序方式")
        self.local_sort.currentIndexChanged.connect(self._render_local_grid)
        tbl.addWidget(self.local_sort)

        self.pill_all = QPushButton("全部")
        self.pill_en = QPushButton("已启用")
        self.pill_fav = QPushButton("★ 收藏")
        self.pill_dis = QPushButton("未启用")
        for key, btn in (("all", self.pill_all), ("enabled", self.pill_en), ("fav", self.pill_fav), ("disabled", self.pill_dis)):
            btn.setObjectName("FilterPill")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, k=key: self._set_local_state_filter(k))
            tbl.addWidget(btn)

        self.opt_btn = QPushButton("⚡ 性能体检")
        self.opt_btn.setToolTip("扫描本地 Mod 的 8K 贴图、未压缩 RGBA、缺失 Mipmap 与着色器空转并一键优化")
        self.opt_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.opt_btn.clicked.connect(self._open_optimizer_dialog)
        tbl.addWidget(self.opt_btn)

        self.imp_btn = QPushButton("＋ 导入")
        self.imp_btn.setToolTip("导入 Mod 压缩包，或一键导入已有 Mod 文件夹（兼容 Rocket 两层结构）")
        self.imp_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.imp_btn.clicked.connect(self._on_import_clicked)
        tbl.addWidget(self.imp_btn)

        dis_all_btn = QPushButton("全部禁用")
        dis_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        dis_all_btn.clicked.connect(self._on_disable_all)
        tbl.addWidget(dis_all_btn)

        ref_btn = QPushButton("↻ 刷新")
        ref_btn.setToolTip("重新扫描本地 Mod 文件夹")
        ref_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ref_btn.clicked.connect(self.reload_local_mods)
        tbl.addWidget(ref_btn)

        rlay.addWidget(tb)

        # Compact Preset Bar (One-click outfit preset switching)
        pbar = QFrame()
        pbar.setFixedHeight(44)
        pbar.setStyleSheet("QFrame { background-color: #10131a; border-bottom: 1px solid #1b202d; }")
        play = QHBoxLayout(pbar)
        play.setContentsMargins(18, 0, 18, 0)
        play.setSpacing(8)

        plbl = QLabel("🎭 套装：")
        plbl.setStyleSheet("font-size: 12px; color: #8b95a5; font-weight: 600;")
        play.addWidget(plbl)

        self.preset_combo = QComboBox()
        self.preset_combo.setMinimumWidth(180)
        self._refresh_preset_combo()
        play.addWidget(self.preset_combo)

        apply_p = QPushButton("应用")
        apply_p.setCursor(Qt.CursorShape.PointingHandCursor)
        apply_p.setStyleSheet("QPushButton { padding: 4px 12px; font-size: 12px; }")
        apply_p.clicked.connect(self._on_apply_preset)
        play.addWidget(apply_p)

        save_p = QPushButton("保存套装")
        save_p.setCursor(Qt.CursorShape.PointingHandCursor)
        save_p.setStyleSheet("QPushButton { padding: 4px 12px; font-size: 12px; }")
        save_p.clicked.connect(self._on_save_preset)
        play.addWidget(save_p)

        del_p = QPushButton("删除")
        del_p.setCursor(Qt.CursorShape.PointingHandCursor)
        del_p.setStyleSheet("QPushButton { padding: 4px 10px; font-size: 12px; color: #9ea8b8; } QPushButton:hover { color: #ff7b7b; border-color: #ff5d5d; }")
        del_p.clicked.connect(self._on_delete_preset)
        play.addWidget(del_p)

        play.addStretch()
        self.mutex_hint = QLabel("智能皮肤互斥已开启")
        self.mutex_hint.setStyleSheet("font-size: 12px; color: #7f8a9c;")
        play.addWidget(self.mutex_hint)
        rlay.addWidget(pbar)

        # Card Grid (exact same dimensions as Online tab)
        self.local_grid = QListWidget()
        self.local_grid.setObjectName("CardGrid")
        self.local_grid.setViewMode(QListView.ViewMode.IconMode)
        self.local_grid.setResizeMode(QListView.ResizeMode.Adjust)
        self.local_grid.setMovement(QListView.Movement.Static)
        self.local_grid.setSpacing(10)
        self.local_grid.setUniformItemSizes(True)
        self.local_grid.setGridSize(QSize(270, 312))
        self.local_grid.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.local_grid.verticalScrollBar().setSingleStep(28)
        rlay.addWidget(self.local_grid, 1)

        lay.addWidget(right, 1)
        self._update_local_filter_pills()
        return page

    def _set_local_state_filter(self, key):
        self.local_state_filter = key
        self._update_local_filter_pills()
        self._render_local_grid()

    def _update_local_filter_pills(self):
        for key, btn in (("all", self.pill_all), ("enabled", self.pill_en), ("fav", self.pill_fav), ("disabled", self.pill_dis)):
            btn.setProperty("active", "true" if self.local_state_filter == key else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _refresh_preset_combo(self):
        cur = self.preset_combo.currentData() if hasattr(self, "preset_combo") else None
        self.preset_combo.clear()
        self.preset_combo.addItem("选择已保存的套装...", None)
        for name, mods in sorted(self.presets.items()):
            self.preset_combo.addItem(f"{name} ({len(mods)}个)", name)
        if cur:
            idx = self.preset_combo.findData(cur)
            if idx >= 0:
                self.preset_combo.setCurrentIndex(idx)

    def _on_save_preset(self):
        enabled_folders = [m["folder_name"] for m in self.local_mods if m["enabled"]]
        if not enabled_folders:
            self.toast.show_toast("请先启用至少 1 个 Mod 再保存预设")
            return
        name, ok = QInputDialog.getText(self, "保存套装预设", f"当前已启用 {len(enabled_folders)} 个 Mod，请输入预设名称（如 日常套 / 泳装套）：")
        if ok and name.strip():
            key = name.strip()
            self.presets[key] = enabled_folders
            save_presets(self.presets)
            self._refresh_preset_combo()
            idx = self.preset_combo.findData(key)
            if idx >= 0:
                self.preset_combo.setCurrentIndex(idx)
            self.toast.show_toast(f"✓ 已保存预设「{key}」（{len(enabled_folders)} 个 Mod）")

    def _on_apply_preset(self):
        key = self.preset_combo.currentData()
        if not key or key not in self.presets:
            self.toast.show_toast("请先在下拉框里选择一个已保存的预设")
            return
        wanted = set(self.presets[key])
        disable_all_mods(self.cfg["mods_source"], self.cfg["mods_target"])
        applied = 0
        for m in self.local_mods:
            if m["folder_name"] in wanted:
                try:
                    set_mod_enabled(m, self.cfg["mods_target"], True, trigger_f10=False)
                    applied += 1
                except Exception:
                    pass
            else:
                m["enabled"] = False
        self.reload_local_mods()
        if self.cfg.get("auto_f10_on_toggle", True):
            simulate_f10()
        self.toast.show_toast(f"🎭 已应用套装「{key}」（共启用 {applied} 个 Mod，进游戏按 F10 生效）", 3800)

    def _on_delete_preset(self):
        key = self.preset_combo.currentData()
        if not key or key not in self.presets:
            self.toast.show_toast("请先选择要删除的预设")
            return
        self.presets.pop(key, None)
        save_presets(self.presets)
        self._refresh_preset_combo()
        self.toast.show_toast(f"已删除预设「{key}」")

    def reload_local_mods(self):
        self.local_mods = scan_local_mods(self.cfg["mods_source"], self.cfg["mods_target"])
        for m in self.local_mods:
            m["character"] = normalize_character_zh(m["character"])
        self.installed_urls = {m["url"].strip().lower() for m in self.local_mods if m.get("url")}
        self.installed_names = {m["mod_name"].strip().lower() for m in self.local_mods if m.get("mod_name")}
        self.installed_file_ids = {m["file_id"] for m in self.local_mods if m.get("file_id")}
        self._update_counts()
        self._populate_local_sidebar()
        self._render_local_grid()

    def _update_counts(self):
        total = len(self.local_mods)
        en = sum(1 for m in self.local_mods if m["enabled"])
        self.nav_local.setText(f"📦 本地库 {total}")
        self.enabled_pill.setText(f"已启用 {en}")

    def _populate_local_sidebar(self):
        prev = self.local_char_filter
        self.local_char_list.blockSignals(True)
        self.local_char_list.clear()

        total = len(self.local_mods)
        en = sum(1 for m in self.local_mods if m["enabled"])

        it_all = QListWidgetItem(f"全部角色  {total}")
        it_all.setData(Qt.ItemDataRole.UserRole, "__ALL__")
        self.local_char_list.addItem(it_all)

        it_en = QListWidgetItem(f"✓ 已启用  {en}")
        it_en.setData(Qt.ItemDataRole.UserRole, "__ENABLED__")
        self.local_char_list.addItem(it_en)

        counts = Counter(m["character"] for m in self.local_mods)
        other_cnt = counts.pop("绝区零其他", 0)
        it_other = QListWidgetItem(f"⚙ 其他 / 全局  {other_cnt}")
        it_other.setData(Qt.ItemDataRole.UserRole, "绝区零其他")
        it_other.setToolTip("功能性 / 全局 Mod（如去虚化、去黑边、滤镜等），快捷键冲突检测以这里的全局 Mod 为基准")
        self.local_char_list.addItem(it_other)

        for char, cnt in sorted(counts.items(), key=lambda x: get_character_sort_key(x[0])):
            it = QListWidgetItem(f"{char}  {cnt}")
            it.setData(Qt.ItemDataRole.UserRole, char)
            icon_p = find_character_icon(char)
            if icon_p:
                it.setIcon(make_avatar_icon(icon_p, 26))
            self.local_char_list.addItem(it)

        # Restore selection
        matched = False
        for i in range(self.local_char_list.count()):
            item = self.local_char_list.item(i)
            if item.data(Qt.ItemDataRole.UserRole) == prev:
                self.local_char_list.setCurrentRow(i)
                matched = True
                break
        if not matched:
            self.local_char_list.setCurrentRow(0)
            self.local_char_filter = "__ALL__"

        self.local_char_list.blockSignals(False)
        self._filter_local_sidebar()

    def _filter_local_sidebar(self):
        q = self.local_char_search.text().strip().lower()
        for i in range(self.local_char_list.count()):
            item = self.local_char_list.item(i)
            key = item.data(Qt.ItemDataRole.UserRole)
            if key in ("__ALL__", "__ENABLED__", "绝区零其他") or not q:
                item.setHidden(False)
            else:
                item.setHidden(q not in item.text().lower())

    def _on_local_char_selected(self, cur, prev):
        if not cur:
            return
        self.local_char_filter = cur.data(Qt.ItemDataRole.UserRole)
        self._render_local_grid()

    def _render_local_grid(self):
        self.local_cards.clear()
        self.local_grid.clear()
        q = self.local_search.text().strip().lower()
        filtered = []
        for m in self.local_mods:
            if self.local_char_filter == "__ENABLED__" and not m["enabled"]:
                continue
            elif self.local_char_filter not in ("__ALL__", "__ENABLED__") and m["character"] != self.local_char_filter:
                continue
            if self.local_state_filter == "enabled" and not m["enabled"]:
                continue
            if self.local_state_filter == "fav" and not m.get("favorite", False):
                continue
            if self.local_state_filter == "disabled" and m["enabled"]:
                continue
            if q and (q not in m["mod_name"].lower() and q not in m["character"].lower() and q not in m["folder_name"].lower()):
                continue
            filtered.append(m)

        sort_mode = self.local_sort.currentData() if hasattr(self, "local_sort") else "newest"
        if sort_mode == "newest":
            # Enabled first -> Newest downloaded/added FIRST so newly downloaded mods always show at the front!
            filtered.sort(key=lambda x: (not x["enabled"], -float(x.get("added_at", 0.0)), x["mod_name"].lower()))
        elif sort_mode == "favorite":
            filtered.sort(key=lambda x: (not x["enabled"], not x.get("favorite", False), -float(x.get("added_at", 0.0)), x["mod_name"].lower()))
        elif sort_mode == "character":
            filtered.sort(key=lambda x: (not x["enabled"], not x.get("favorite", False), get_character_sort_key(x["character"]), -float(x.get("added_at", 0.0))))
        else:
            filtered.sort(key=lambda x: (not x["enabled"], x["mod_name"].lower()))

        # Group multi-version variants with identical (character, base_title) into one merged card
        grouped = []
        group_map = {}
        for m in filtered:
            base_t = re.sub(r"\s*\[[^\]]+\]\s*$", "", m["mod_name"]).strip()
            gkey = (m["character"], base_t.lower())
            if gkey not in group_map:
                group_map[gkey] = []
                grouped.append((gkey, group_map[gkey]))
            group_map[gkey].append(m)

        for gkey, variants in grouped:
            # Pick active representative: enabled variant > user-picked variant > first (newest)
            active_m = None
            en_vars = [v for v in variants if v.get("enabled")]
            if en_vars:
                # Prefer an enabled variant that has hotkeys so the key badge stays visible
                with_hk = [v for v in en_vars if v.get("hotkeys")]
                active_m = with_hk[0] if with_hk else en_vars[0]
            if active_m is None:
                pref_folder = self.selected_group_variants.get(gkey)
                if pref_folder:
                    for v in variants:
                        if v["folder_name"] == pref_folder:
                            active_m = v
                            break
            if active_m is None:
                active_m = variants[0]

            item = QListWidgetItem()
            card = LocalModCard(active_m, variants=variants)
            card.toggle_requested.connect(lambda info, c=card: self._on_toggle_local_mod(info, c))
            card.preview_requested.connect(lambda info, c=card: self._on_preview_local_mod(info, c))
            card.open_folder_requested.connect(open_folder)
            card.hotkeys_requested.connect(self._open_hotkeys_dialog)
            card.delete_requested.connect(self._on_delete_local_mod)
            card.favorite_requested.connect(self._on_favorite_local_mod)
            card.rename_requested.connect(self._on_rename_local_mod)
            card.change_char_requested.connect(self._on_change_char_local_mod)
            card.change_preview_requested.connect(self._on_change_preview_local_mod)
            card.variant_selected.connect(self._on_switch_card_variant)
            for v in variants:
                self.local_cards[v["folder_name"]] = card
            item.setSizeHint(card.size())
            self.local_grid.addItem(item)
            self.local_grid.setItemWidget(item, card)

    def _open_hotkeys_dialog(self, info):
        dlg = HotkeysDialog(info, self, all_mods=self.local_mods)
        dlg.hotkeys_updated.connect(lambda m: (self._render_local_grid(), self.toast.show_toast(f"✓ 已更新「{m['mod_name']}」快捷键（{len(m.get('hotkeys', []))} 组，进游戏按 F10 生效）")))
        dlg.exec()

    def _open_optimizer_dialog(self):
        from optimizer_dialog import ModOptimizerDialog
        dlg = ModOptimizerDialog(self.local_mods, self.cfg["mods_source"], self.cfg.get("xxmi_root", ""), self)
        dlg.optimization_done.connect(self.reload_local_mods)
        dlg.exec()

    def _on_switch_card_variant(self, old_mod, new_mod):
        if old_mod is new_mod and new_mod.get("character") != "绝区零其他":
            return
        base_t = re.sub(r"\s*\[[^\]]+\]\s*$", "", new_mod["mod_name"]).strip()
        gkey = (new_mod["character"], base_t.lower())
        self.selected_group_variants[gkey] = new_mod["folder_name"]
        # For '绝区零其他' utility/companion packs, each sub-item can be enabled/disabled independently (co-exist)
        if new_mod["character"] == "绝区零其他":
            try:
                target_state = not new_mod.get("enabled", False)
                set_mod_enabled(new_mod, self.cfg["mods_target"], target_state, trigger_f10=self.cfg.get("auto_f10_on_toggle", True))
                self._update_counts()
                self._populate_local_sidebar()
                act_s = "启用" if target_state else "禁用"
                self.toast.show_toast(f"已{act_s}子项：{new_mod['mod_name']}", 2600)
            except Exception as e:
                QMessageBox.critical(self, "切换失败", str(e))
        elif old_mod.get("enabled") and not new_mod.get("enabled"):
            try:
                # Only disable old_mod if they share TextureOverride hashes (same skin); otherwise allow both!
                if mods_have_hash_conflict(old_mod, new_mod):
                    set_mod_enabled(old_mod, self.cfg["mods_target"], False, trigger_f10=False)
                set_mod_enabled(new_mod, self.cfg["mods_target"], True, trigger_f10=self.cfg.get("auto_f10_on_toggle", True))
                self._update_counts()
                self._populate_local_sidebar()
                self.toast.show_toast(f"已启用版本：{new_mod['mod_name']}", 2800)
            except Exception as e:
                QMessageBox.critical(self, "切换版本失败", str(e))
        else:
            self.toast.show_toast(f"已选定版本：{new_mod['mod_name']}", 2200)
        self._render_local_grid()

    def _on_toggle_local_mod(self, mod_info, card=None):
        new_state = not mod_info["enabled"]
        auto_disabled = []
        try:
            # Feature 1: Same-character exclusive toggle (prevents overlapping mesh glitches)
            if new_state and self.cfg.get("exclusive_per_character", True) and normalize_character_zh(mod_info["character"]) not in ("绝区零其他", "邦布"):
                for other in self.local_mods:
                    if other is not mod_info and other["enabled"] and other["character"] == mod_info["character"]:
                        # Smart hash check: only disable if both override at least one identical TextureOverride hash (same skin/slot)
                        if mods_have_hash_conflict(mod_info, other):
                            set_mod_enabled(other, self.cfg["mods_target"], False, trigger_f10=False)
                            auto_disabled.append(other["mod_name"])
                            oc = self.local_cards.get(other["folder_name"])
                            if oc:
                                oc.refresh_state()

            set_mod_enabled(mod_info, self.cfg["mods_target"], new_state, trigger_f10=self.cfg.get("auto_f10_on_toggle", True))
            if card:
                card.refresh_state()
            self._update_counts()
            if self.local_char_list.count() > 1:
                en = sum(1 for m in self.local_mods if m["enabled"])
                self.local_char_list.item(1).setText(f"✓ 仅看已启用  ({en})")
            if new_state:
                extra = f"（已自动关闭同角色旧 Mod：{auto_disabled[0]}）" if auto_disabled else "（游戏中按 F10 生效）"
                self.toast.show_toast(f"✓ 已启用：{mod_info['mod_name']}{extra}", 3500)
            else:
                self.toast.show_toast(f"已禁用：{mod_info['mod_name']}")
        except Exception as e:
            QMessageBox.critical(self, "操作失败", str(e))

    def _on_favorite_local_mod(self, mod_info):
        new_fav = not bool(mod_info.get("favorite", False))
        update_local_mod_meta(mod_info, favorite=new_fav)
        self._render_local_grid()
        self.toast.show_toast(f"★ 已收藏置顶：{mod_info['mod_name']}" if new_fav else f"已取消收藏：{mod_info['mod_name']}")

    def _on_rename_local_mod(self, mod_info):
        new_name, ok = QInputDialog.getText(self, "重命名 Mod", "输入新的显示名称：", text=mod_info["mod_name"])
        if ok and new_name.strip():
            update_local_mod_meta(mod_info, modName=new_name.strip())
            self._render_local_grid()
            self.toast.show_toast(f"✓ 已重命名为：{new_name.strip()}")

    def _on_change_char_local_mod(self, mod_info):
        choices = [zh for _, _, zh, _ in ZZZ_CHARACTERS] + ["大挽昼", "中挽昼", "小挽昼", "绝区零其他"]
        cur = mod_info["character"]
        idx = choices.index(cur) if cur in choices else len(choices) - 1
        new_char, ok = QInputDialog.getItem(self, "修改归属角色", f"为「{mod_info['mod_name']}」选择归属角色：", choices, idx, True)
        if ok and new_char.strip():
            update_local_mod_meta(mod_info, character=normalize_character_zh(new_char.strip()))
            self.reload_local_mods()
            self.toast.show_toast(f"✓ 已移动到角色：{mod_info['character']}")

    def _on_change_preview_local_mod(self, mod_info):
        img_p, _ = QFileDialog.getOpenFileName(
            self, "选择新的封面预览图", mod_info["path"], "图片文件 (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if img_p:
            try:
                set_custom_mod_preview(mod_info, img_p)
                # Evict cached thumbs for this mod folder
                for k in [k for k in list(_LOCAL_THUMB_CACHE.keys()) if mod_info["path"].lower() in k[0].lower()]:
                    _LOCAL_THUMB_CACHE.pop(k, None)
                self._render_local_grid()
                self.toast.show_toast(f"✓ 已更换封面图：{mod_info['mod_name']}")
            except Exception as e:
                QMessageBox.critical(self, "更换封面失败", str(e))

    def _on_preview_local_mod(self, mod_info, card):
        dlg = HdLightboxDialog(
            title=mod_info["mod_name"],
            subtitle=f"角色：{mod_info['character']}" + (f" · 作者：{mod_info['author']}" if mod_info.get("author") else ""),
            sources=mod_info.get("previews", []),
            is_online=False,
            mod_data=mod_info,
            web_url=mod_info.get("url") or None,
            local_path=mod_info["path"],
            is_enabled=mod_info["enabled"],
            parent=self,
        )
        dlg.toggle_requested.connect(lambda info: self._on_toggle_local_mod(info, card))
        dlg.open_folder_requested.connect(open_folder)
        dlg.exec()

    def _on_delete_local_mod(self, mod_info):
        res = QMessageBox.question(
            self,
            "确认删除 Mod",
            f"确定要彻底删除本地 Mod 吗？\n\n{mod_info['mod_name']}\n({mod_info['path']})",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if res == QMessageBox.StandardButton.Yes:
            try:
                delete_local_mod(mod_info, self.cfg["mods_target"])
                self.reload_local_mods()
                self.toast.show_toast(f"已删除：{mod_info['mod_name']}")
            except Exception as e:
                QMessageBox.critical(self, "删除失败", str(e))

    def _on_disable_all(self):
        n = disable_all_mods(self.cfg["mods_source"], self.cfg["mods_target"])
        self.reload_local_mods()
        if self.cfg.get("auto_f10_on_toggle", True):
            simulate_f10()
        self.toast.show_toast(f"已一键禁用全部 {n} 个 Mod")

    def _on_import_clicked(self):
        from PyQt6.QtWidgets import QMenu
        menu = QMenu(self)
        a_zip = menu.addAction("📦 导入 Mod 压缩包 (.zip / .rar / .7z)")
        a_dir = menu.addAction("📂 导入已有 Mod 文件夹（兼容 Rocket 整合包结构）")
        chosen = menu.exec(self.imp_btn.mapToGlobal(self.imp_btn.rect().bottomLeft()))
        if chosen == a_zip:
            files, _ = QFileDialog.getOpenFileNames(
                self, "选择要导入的 Mod 压缩包", "", "压缩包 (*.zip *.rar *.7z)"
            )
            if files:
                self._import_archives_interactive(files)
        elif chosen == a_dir:
            folder = QFileDialog.getExistingDirectory(
                self, "选择 Mod 文件夹（可选单个 Mod，或整个按角色分类的 ZZZ 总目录）", ""
            )
            if folder:
                self._import_folders_interactive([folder])

    def _import_folders_interactive(self, folders):
        total_imp = 0
        skipped_all = []
        for fp in folders:
            try:
                cnt, skipped = import_folder_to_library(fp, self.cfg["mods_source"])
                total_imp += cnt
                skipped_all.extend(skipped)
            except Exception as e:
                QMessageBox.warning(self, "导入文件夹失败", f"{os.path.basename(fp)} 导入失败：\n{e}")
        self.reload_local_mods()
        note = f"（已自动过滤 {len(skipped_all)} 个可执行文件）" if skipped_all else ""
        self.toast.show_toast(f"✓ 成功导入 {total_imp} 个 Mod{note}", 4500)

    def _import_archives_interactive(self, paths):
        char_choices = ["绝区零其他"] + sorted({zh for _, _, zh, _ in ZZZ_CHARACTERS})
        default_idx = 0
        if self.local_char_filter in char_choices:
            default_idx = char_choices.index(self.local_char_filter)
        char, ok = QInputDialog.getItem(
            self, "选择归属角色", f"将导入 {len(paths)} 个压缩包，选择对应角色分类：",
            char_choices, default_idx, True,
        )
        if not ok:
            return
        imported = 0
        skipped_all = []
        for p in paths:
            try:
                _, _, skipped = import_archive_to_library(p, self.cfg["mods_source"], character=char.strip() or "绝区零其他")
                imported += 1
                skipped_all.extend(skipped)
            except Exception as e:
                QMessageBox.warning(self, "导入失败", f"{os.path.basename(p)} 导入失败：\n{e}")
        self.reload_local_mods()
        note = f"（已自动过滤 {len(skipped_all)} 个可执行脚本文件）" if skipped_all else ""
        self.toast.show_toast(f"✓ 成功导入 {imported} 个 Mod{note}")

    # ------------------------------------------------------------------
    # Page 2: Online Discovery (GameBanana HD Accelerated)
    # ------------------------------------------------------------------
    def _build_online_page(self):
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # Left character sidebar
        side = QFrame()
        side.setObjectName("SideBar")
        side.setFixedWidth(238)
        slay = QVBoxLayout(side)
        slay.setContentsMargins(10, 12, 10, 10)
        slay.setSpacing(8)

        self.online_char_search = QLineEdit()
        self.online_char_search.setPlaceholderText("筛选角色...")
        self.online_char_search.setClearButtonEnabled(True)
        self.online_char_search.textChanged.connect(self._filter_online_sidebar)
        slay.addWidget(self.online_char_search)

        self.online_char_list = QListWidget()
        self.online_char_list.setObjectName("CharSidebar")
        self.online_char_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.online_char_list.setIconSize(QSize(26, 26))
        self._populate_online_sidebar()
        self.online_char_list.currentItemChanged.connect(self._on_online_char_selected)
        slay.addWidget(self.online_char_list, 1)
        lay.addWidget(side)

        # Right main area
        right = QWidget()
        rlay = QVBoxLayout(right)
        rlay.setContentsMargins(0, 0, 0, 0)
        rlay.setSpacing(0)

        tb = QFrame()
        tb.setObjectName("ToolBar")
        tb.setFixedHeight(58)
        tbl = QHBoxLayout(tb)
        tbl.setContentsMargins(18, 0, 18, 0)
        tbl.setSpacing(10)

        self.online_sort = QComboBox()
        self.online_sort.addItem("最近更新", "_tsDateUpdated,DESC")
        self.online_sort.addItem("最新发布", "_tsDateAdded,DESC")
        self.online_sort.addItem("最多点赞", "_nLikeCount,DESC")
        self.online_sort.currentIndexChanged.connect(self._on_online_filter_changed)
        tbl.addWidget(self.online_sort)

        self.online_search = QLineEdit()
        self.online_search.setPlaceholderText("搜索关键词，按回车")
        self.online_search.setClearButtonEnabled(True)
        self.online_search.returnPressed.connect(self._on_online_filter_changed)
        tbl.addWidget(self.online_search, 1)

        search_go = QPushButton("搜索")
        search_go.setCursor(Qt.CursorShape.PointingHandCursor)
        search_go.clicked.connect(self._on_online_filter_changed)
        tbl.addWidget(search_go)

        self.online_nsfw = QCheckBox("显示 NSFW")
        self.online_nsfw.setChecked(bool(self.cfg.get("show_nsfw", False)))
        self.online_nsfw.stateChanged.connect(self._on_nsfw_changed)
        tbl.addWidget(self.online_nsfw)

        force_ref = QPushButton("↻ 刷新")
        force_ref.setCursor(Qt.CursorShape.PointingHandCursor)
        force_ref.setToolTip("跳过本地缓存重新拉取最新数据")
        force_ref.clicked.connect(lambda: self.fetch_online_mods(force_refresh=True))
        tbl.addWidget(force_ref)

        rlay.addWidget(tb)

        # Grid container with spinner overlay
        self.online_container = QWidget()
        clay = QVBoxLayout(self.online_container)
        clay.setContentsMargins(0, 0, 0, 0)
        self.online_grid = QListWidget()
        self.online_grid.setObjectName("CardGrid")
        self.online_grid.setViewMode(QListView.ViewMode.IconMode)
        self.online_grid.setResizeMode(QListView.ResizeMode.Adjust)
        self.online_grid.setMovement(QListView.Movement.Static)
        self.online_grid.setSpacing(10)
        self.online_grid.setUniformItemSizes(True)
        self.online_grid.setGridSize(QSize(270, 312))
        self.online_grid.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.online_grid.verticalScrollBar().setSingleStep(28)
        clay.addWidget(self.online_grid)

        self.online_spinner = SpinnerWidget(self.online_container, size=56)
        rlay.addWidget(self.online_container, 1)

        # Bottom pagination bar
        pag = QFrame()
        pag.setFixedHeight(48)
        pag.setStyleSheet("background-color: #12151d; border-top: 1px solid #1e2331;")
        play = QHBoxLayout(pag)
        play.setContentsMargins(16, 0, 16, 0)
        self.online_status = QLabel("点击图片可看高清多图原图 · 已启用 350MB 本地加速缓存")
        self.online_status.setStyleSheet("font-size: 12px; color: #7f8a9c;")
        play.addWidget(self.online_status)
        play.addStretch()

        self.prev_page_btn = QPushButton("◀ 上一页")
        self.prev_page_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.prev_page_btn.clicked.connect(self._on_prev_page)
        self.page_lbl = QLabel("第 1 页")
        self.page_lbl.setStyleSheet("font-weight: 700; color: #c5f022; padding: 0 12px;")
        self.next_page_btn = QPushButton("下一页 ▶")
        self.next_page_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_page_btn.clicked.connect(self._on_next_page)

        play.addWidget(self.prev_page_btn)
        play.addWidget(self.page_lbl)
        play.addWidget(self.next_page_btn)
        rlay.addWidget(pag)

        lay.addWidget(right, 1)
        return page

    def _populate_online_sidebar(self):
        self.online_char_list.clear()
        top_entries = [
            (None, "🔥 全部 Mod", "绝区零其他", ""),
            (ZZZ_CAT_BANGBOOS, "🤖 邦布", "绝区零其他", "bangboo 邦布"),
            (ZZZ_CAT_UI, "🎨 界面 UI", "绝区零其他", "ui 界面"),
            (ZZZ_CAT_OTHERS, "✨ 其他", "绝区零其他", "other 其他"),
        ]
        for cid, label, zh, kw in top_entries:
            it = QListWidgetItem(label)
            it.setData(Qt.ItemDataRole.UserRole, (cid, zh, kw))
            self.online_char_list.addItem(it)

        for cid, en, zh, aliases in ZZZ_CHARACTERS:
            it = QListWidgetItem(zh)
            kw = f"{zh} {en} {' '.join(aliases)}".lower()
            it.setData(Qt.ItemDataRole.UserRole, (cid, zh, kw))
            icon_p = find_character_icon(en) or find_character_icon(zh)
            if icon_p:
                it.setIcon(make_avatar_icon(icon_p, 26))
            self.online_char_list.addItem(it)

        self.online_char_list.setCurrentRow(0)

    def _filter_online_sidebar(self):
        q = self.online_char_search.text().strip().lower()
        for i in range(self.online_char_list.count()):
            it = self.online_char_list.item(i)
            cid, zh, kw = it.data(Qt.ItemDataRole.UserRole)
            if i == 0 or not q:
                it.setHidden(False)
            else:
                it.setHidden(q not in kw and q not in it.text().lower())

    def _on_online_char_selected(self, cur, prev):
        if not cur:
            return
        cid, zh, _ = cur.data(Qt.ItemDataRole.UserRole)
        self.online_cat_id = cid
        self.online_cat_zh = zh
        self.online_page = 1
        if self.online_loaded_once:
            self.fetch_online_mods()

    def _on_nsfw_changed(self):
        self.cfg["show_nsfw"] = self.online_nsfw.isChecked()
        save_settings(self.cfg)
        self._on_online_filter_changed()

    def _on_online_filter_changed(self):
        self.online_page = 1
        self.fetch_online_mods()

    def _on_prev_page(self):
        if not self.online_loading and self.online_page > 1:
            self.online_page -= 1
            self.fetch_online_mods()

    def _on_next_page(self):
        if not self.online_loading and self.online_has_next:
            self.online_page += 1
            self.fetch_online_mods()

    def fetch_online_mods(self, force_refresh=False):
        self.online_seq += 1
        seq = self.online_seq
        self.online_loading = True
        self.online_cards.clear()
        self.online_grid.clear()
        self.online_spinner.start()
        self.online_status.setText("正在极速拉取 GameBanana Mod 列表...")
        self._update_online_pag()

        worker = BgWorker(
            fetch_gb_mods,
            category_id=self.online_cat_id,
            page=self.online_page,
            per_page=20,
            sort_order=self.online_sort.currentData(),
            search_text=self.online_search.text().strip(),
            show_nsfw=self.online_nsfw.isChecked(),
            force_refresh=force_refresh,
        )
        worker.signals.result.connect(lambda res, s=seq: self._on_online_loaded(res, s))
        worker.signals.error.connect(lambda err, s=seq: self._on_online_error(err, s))
        worker.signals.finished.connect(lambda s=seq: self._on_online_finished(s))
        run_in_pool(worker)

    def _on_online_loaded(self, payload, seq):
        if seq != self.online_seq:
            return
        mods = payload.get("mods", [])
        self.online_has_next = payload.get("has_next", False)
        eff_q = payload.get("effective_query", "")
        if not mods:
            self.online_status.setText("未找到匹配的 Mod，试试更换关键词或开启显示 NSFW")
        else:
            q_hint = f"（已按“{eff_q}”搜索）" if eff_q and eff_q != self.online_search.text().strip() else ""
            self.online_status.setText(f"本页共 {len(mods)} 个 Mod {q_hint} · 点击图片看高清原图")
            for m in mods:
                it = QListWidgetItem()
                mid = str(m.get("_idRow") or m.get("_sName"))
                url_l = (m.get("_sProfileUrl") or "").strip().lower()
                name_l = (m.get("_sName") or "").strip().lower()
                is_inst = (url_l and url_l in self.installed_urls) or (name_l and name_l in self.installed_names)
                active_prog = self.active_downloads[mid]["progress"] if mid in self.active_downloads else None
                card = OnlineModCard(m, self.image_manager, is_installed=is_inst, active_progress=active_prog)
                if active_prog is None and mid in self.failed_downloads:
                    card.set_download_state("failed", note=self.failed_downloads[mid].get("error", ""))
                card.download_requested.connect(self._on_online_download_request)
                card.cancel_requested.connect(self._on_cancel_single_download)
                card.preview_requested.connect(self._on_online_preview_request)
                self.online_cards[mid] = card
                it.setSizeHint(card.size())
                self.online_grid.addItem(it)
                self.online_grid.setItemWidget(it, card)

            # Prefetch next page in background
            if self.online_has_next and not self.online_search.text().strip():
                QTimer.singleShot(250, self._prefetch_next_online)

    def _prefetch_next_online(self):
        worker = BgWorker(
            fetch_gb_mods,
            category_id=self.online_cat_id,
            page=self.online_page + 1,
            per_page=20,
            sort_order=self.online_sort.currentData(),
            search_text="",
            show_nsfw=self.online_nsfw.isChecked(),
            force_refresh=False,
        )
        run_in_pool(worker)

    def _on_online_error(self, err, seq):
        if seq != self.online_seq:
            return
        self.online_status.setText(f"加载失败：{err}")
        self.toast.show_toast(f"网络请求失败：{err}", 4500)

    def _on_online_finished(self, seq):
        if seq != self.online_seq:
            return
        self.online_loading = False
        self.online_spinner.stop()
        self._update_online_pag()

    def _update_online_pag(self):
        self.page_lbl.setText(f"第 {self.online_page} 页")
        self.prev_page_btn.setEnabled(not self.online_loading and self.online_page > 1)
        self.next_page_btn.setEnabled(not self.online_loading and self.online_has_next)

    def _on_online_preview_request(self, mod_data, hd_urls):
        get_logger().info("Open HD lightbox: %s (%d images)", mod_data.get("_sName"), len(hd_urls))
        creator = mod_data.get("_aSubmitter", {}).get("_sName", "Unknown")
        likes = mod_data.get("_nLikeCount", 0)
        dls = mod_data.get("_nDownloadCount", 0)
        dlg = HdLightboxDialog(
            title=mod_data.get("_sName", "Mod 预览"),
            subtitle=f"作者：{creator}  ·  👍 {likes}  ·  ⬇ {dls}",
            sources=hd_urls,
            is_online=True,
            image_manager=self.image_manager,
            mod_data=mod_data,
            web_url=mod_data.get("_sProfileUrl"),
            parent=self,
        )
        dlg.download_requested.connect(self._on_online_download_request)
        dlg.exec()

    def _on_online_download_request(self, mod_data):
        mid = str(mod_data.get("_idRow") or mod_data.get("_sName"))
        if mid in self.active_downloads:
            self.toast.show_toast("该 Mod 正在后台下载中，请稍候...")
            return
        if mid in self.failed_downloads and self.failed_downloads[mid].get("ctx"):
            self._on_retry_download(mid)
            return

        files = mod_data.get("_aFiles", [])
        if not files:
            QMessageBox.warning(self, "无法下载", "该 Mod 没有可下载的文件。")
            return

        url_l = (mod_data.get("_sProfileUrl") or "").strip().lower()
        name_l = (mod_data.get("_sName") or "").strip().lower()
        already_has_mod = (url_l and url_l in self.installed_urls) or (name_l and name_l in self.installed_names)

        chosen_list = [files[0]]
        if len(files) > 1:
            picker = FilePickerDialog(mod_data.get("_sName", "Mod"), files, self.installed_file_ids, self)
            if not picker.exec() or not picker.selected_files:
                return
            chosen_list = picker.selected_files
        elif already_has_mod:
            ans = QMessageBox.question(
                self,
                "本地库已存在该 Mod",
                f"「{mod_data.get('_sName', '该 Mod')}」已经在你的本地 Mod 库中了。\n确定还要再下载一份吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return

        dup_files = [c for c in chosen_list if len(files) > 1 and str(c.get("_idRow") or "") in self.installed_file_ids]
        if dup_files:
            names_preview = "、".join(c.get("_sFile", "") for c in dup_files[:3])
            ans = QMessageBox.question(
                self,
                "部分版本已下载过",
                f"以下版本已存在于本地库：{names_preview}\n确定要继续下载吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                chosen_list = [c for c in chosen_list if c not in dup_files]
                if not chosen_list:
                    return

        cat_en = mod_data.get("_aCategory", {}).get("_sName", "")
        char_zh = get_zh_name_for_en(cat_en) if cat_en else self.online_cat_zh
        if char_zh == cat_en and self.online_cat_zh != "绝区零其他":
            char_zh = self.online_cat_zh
        char_zh = normalize_character_zh(char_zh)

        queued = 0
        for chosen in chosen_list:
            url = chosen.get("_sDownloadUrl")
            if not url:
                continue
            chosen_fid = str(chosen.get("_idRow") or "")
            fn = chosen.get("_sFile", "mod.zip")
            fn_stem, ext = os.path.splitext(fn)
            ext = ext.lower()
            if ext not in (".zip", ".rar", ".7z"):
                ext = ".zip"
            base_title = mod_data.get("_sName", fn_stem)
            mod_title = f"{base_title} [{fn_stem}]" if len(files) > 1 else base_title
            task_mid = f"{mid}::{chosen_fid}" if (len(chosen_list) > 1 and chosen_fid) else mid
            if task_mid in self.active_downloads:
                continue
            ctx = {
                "mid": task_mid,
                "mod_data": mod_data,
                "url": url,
                "ext": ext,
                "char_zh": char_zh,
                "mod_title": mod_title,
                "chosen_fid": chosen_fid,
                "fn": fn,
            }
            self._start_download_ctx(ctx)
            queued += 1
        if queued > 1:
            self.toast.show_toast(f"⬇ 已批量加入 {queued} 个版本到后台下载队列", 3000)

    def _start_download_ctx(self, ctx):
        mid = ctx["mid"]
        mod_data = ctx["mod_data"]
        url = ctx["url"]
        ext = ctx["ext"]
        char_zh = ctx["char_zh"]
        mod_title = ctx["mod_title"]
        chosen_fid = ctx["chosen_fid"]
        fn = ctx["fn"]

        self.failed_downloads.pop(mid, None)
        cancel_ev = threading.Event()
        self.active_downloads[mid] = {
            "name": mod_title,
            "status": "downloading",
            "progress": 0,
            "speed": 0.0,
            "done_mb": 0.0,
            "total_mb": 0.0,
            "cancel": cancel_ev,
            "ctx": ctx,
        }
        self.download_dock.update_tasks(self.active_downloads, self.failed_downloads)
        if mid in self.online_cards:
            self.online_cards[mid].set_download_state("downloading", 0, 0.0)
        self.toast.show_toast(f"⬇ 已加入后台下载：{mod_title}（支持断点续传，点击按钮或右下角可随时取消）", 2600)

        def _do_dl(progress_cb=None):
            arch = download_file_with_progress(url, suffix=ext, progress_cb=progress_cb, cancel_event=cancel_ev, max_retries=5)
            try:
                if cancel_ev.is_set():
                    raise RuntimeError("用户已取消下载")
                pbytes, pext = download_preview_bytes(mod_data)
                dest, folder_name, skipped = import_archive_to_library(
                    arch,
                    self.cfg["mods_source"],
                    character=char_zh,
                    mod_name=mod_title,
                    author=mod_data.get("_aSubmitter", {}).get("_sName", ""),
                    url=mod_data.get("_sProfileUrl", ""),
                    preview_bytes=pbytes,
                    preview_ext=pext,
                    file_id=chosen_fid,
                    file_name=fn,
                )
                return {"mid": mid, "dest": dest, "folder_name": folder_name, "name": mod_title, "skipped": skipped}
            finally:
                if os.path.exists(arch):
                    os.remove(arch)

        worker = BgWorker(_do_dl, pass_progress=True)
        worker.signals.progress.connect(lambda val, m=mid: self._on_download_progress(m, val))
        worker.signals.result.connect(self._on_download_done)
        worker.signals.error.connect(lambda err, m=mid, t=mod_title, c=ctx: self._on_download_fail(m, t, err, c))
        get_logger().info("Start background download: %s -> %s", mod_title, url)
        run_in_pool(worker)

    def _on_retry_download(self, mid):
        finfo = self.failed_downloads.get(mid)
        if not finfo or not finfo.get("ctx"):
            return
        if mid in self.active_downloads:
            return
        get_logger().info("User retrying failed download: %s", finfo["name"])
        self._start_download_ctx(finfo["ctx"])

    def _on_dismiss_failed_download(self, mid):
        self.failed_downloads.pop(mid, None)
        self.download_dock.update_tasks(self.active_downloads, self.failed_downloads)
        if mid in self.online_cards:
            card = self.online_cards[mid]
            card.set_download_state("done" if card.is_installed else "idle")

    def _on_cancel_single_download(self, mod_data):
        mid = str(mod_data.get("_idRow") or mod_data.get("_sName"))
        self._on_cancel_by_id(mid)

    def _on_cancel_by_id(self, mid):
        info = self.active_downloads.get(mid)
        if info:
            info["cancel"].set()
            get_logger().info("User cancelled download: %s", info["name"])
            self.toast.show_toast(f"正在取消下载：{info['name']}...")

    def _on_cancel_all_downloads(self):
        if self.active_downloads:
            for info in list(self.active_downloads.values()):
                info["cancel"].set()
            get_logger().info("User cancelled all %d active downloads.", len(self.active_downloads))
            self.toast.show_toast("正在取消全部后台下载...")
        elif self.failed_downloads:
            for mid in list(self.failed_downloads.keys()):
                self._on_dismiss_failed_download(mid)
            self.toast.show_toast("已清空失败记录")

    def _on_download_progress(self, mid, payload):
        if mid not in self.active_downloads:
            return
        if self.active_downloads[mid]["cancel"].is_set():
            return
        st = "downloading"
        note = ""
        if isinstance(payload, dict):
            pct = payload.get("pct", 0)
            spd = payload.get("speed", 0.0)
            st = payload.get("status", "downloading")
            self.active_downloads[mid]["status"] = st
            self.active_downloads[mid]["progress"] = pct
            self.active_downloads[mid]["speed"] = spd
            self.active_downloads[mid]["done_mb"] = payload.get("done_mb", 0.0)
            self.active_downloads[mid]["total_mb"] = payload.get("total_mb", 0.0)
            if st == "retrying":
                att = payload.get("attempt", 2)
                m_att = payload.get("max_attempts", 5)
                self.active_downloads[mid]["attempt"] = att
                self.active_downloads[mid]["max_attempts"] = m_att
                note = f"续传中 {att}/{m_att}"
        else:
            pct, spd = int(payload), 0.0
            self.active_downloads[mid]["progress"] = pct
        self.download_dock.update_tasks(self.active_downloads, self.failed_downloads)
        if mid in self.online_cards:
            if st == "retrying":
                self.online_cards[mid].set_download_state("retrying", pct, 0.0, note=note)
            else:
                self.online_cards[mid].set_download_state("downloading", pct, spd)

    def _on_download_done(self, res):
        mid = res["mid"]
        self.active_downloads.pop(mid, None)
        self.failed_downloads.pop(mid, None)
        self.download_dock.update_tasks(self.active_downloads, self.failed_downloads)
        if mid in self.online_cards:
            self.online_cards[mid].set_download_state("done")
        self.reload_local_mods()
        if self.cfg.get("auto_enable_after_download", True):
            for m in self.local_mods:
                if m["folder_name"] == res["folder_name"]:
                    try:
                        # Respect same-character exclusivity when auto-enabling downloaded mod
                        if self.cfg.get("exclusive_per_character", True) and normalize_character_zh(m["character"]) not in ("绝区零其他", "邦布"):
                            for other in self.local_mods:
                                if other is not m and other["enabled"] and other["character"] == m["character"] and mods_have_hash_conflict(m, other):
                                    set_mod_enabled(other, self.cfg["mods_target"], False, trigger_f10=False)
                        set_mod_enabled(m, self.cfg["mods_target"], True, trigger_f10=self.cfg.get("auto_f10_on_toggle", True))
                        self.reload_local_mods()
                    except Exception:
                        pass
                    break
        extra = f"（已自动过滤 {len(res['skipped'])} 个可执行文件）" if res.get("skipped") else ""
        self.toast.show_toast(f"✓ 已下载并置顶入库：{res['name']}{extra}", 4000)

    def _on_download_fail(self, mid, title, err, ctx=None):
        self.active_downloads.pop(mid, None)
        if "取消" in str(err):
            self.download_dock.update_tasks(self.active_downloads, self.failed_downloads)
            if mid in self.online_cards:
                card = self.online_cards[mid]
                card.set_download_state("done" if card.is_installed else "idle")
            self.toast.show_toast(f"已取消下载：{title}", 3000)
        else:
            # Keep failed task persistently in dock + card with 1-click Retry (NEVER silently vanish!)
            self.failed_downloads[mid] = {"name": title, "error": str(err), "ctx": ctx}
            self.download_dock.update_tasks(self.active_downloads, self.failed_downloads, auto_expand_failed=True)
            if mid in self.online_cards:
                self.online_cards[mid].set_download_state("failed", note=str(err))
            self.toast.show_toast(f"⚠ 下载失败：{title}（右下角可一键重试）", 5500)

    # ------------------------------------------------------------------
    # Page 3: Settings & Status Dashboard
    # ------------------------------------------------------------------
    def _build_settings_page(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { background-color: #0e1015; border: none; }")
        inner = QWidget()
        inner.setStyleSheet("background-color: #0e1015;")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(32, 26, 32, 26)
        lay.setSpacing(16)

        hdr = QLabel("设置")
        hdr.setStyleSheet("font-size: 20px; font-weight: 800; color: #ffffff;")
        lay.addWidget(hdr)

        sub = QLabel("本地路径、运行偏好与缓存维护")
        sub.setStyleSheet("font-size: 13px; color: #8b95a5;")
        lay.addWidget(sub)

        def make_card(title, desc):
            f = QFrame()
            f.setStyleSheet("QFrame { background-color: #151923; border: 1px solid #242b3c; border-radius: 12px; }")
            fl = QVBoxLayout(f)
            fl.setContentsMargins(18, 16, 18, 16)
            fl.setSpacing(10)
            tl = QLabel(title)
            tl.setStyleSheet("font-size: 14px; font-weight: 700; color: #ffffff;")
            dl = QLabel(desc)
            dl.setStyleSheet("font-size: 12px; color: #838e9e;")
            fl.addWidget(tl)
            fl.addWidget(dl)
            return f, fl

        # Card 1: Paths with live status hints
        c1, l1 = make_card("路径配置", "只需确认绝区零游戏目录，其余路径已自动配置")
        self.path_edits = {}
        self.path_status_lbls = {}
        path_specs = (
            ("mods_source", "本地 Mod 仓库", "Mod 存放目录，直接放入文件夹即可识别"),
            ("mods_target", "XXMI 生效目录", "启用 Mod 映射目录，默认即可"),
            ("xxmi_exe", "XXMI 启动器", "XXMI 启动程序，默认即可"),
            ("game_folder", "绝区零游戏目录", "需指向包含 ZenlessZoneZero.exe 的目录"),
        )
        for key, label, tip in path_specs:
            box = QVBoxLayout()
            box.setSpacing(3)
            row = QHBoxLayout()
            lb = QLabel(label)
            lb.setFixedWidth(120)
            lb.setStyleSheet("color: #e4e9f2; font-size: 13px; font-weight: 600;")
            ed = QLineEdit(self.cfg.get(key, ""))
            ed.setReadOnly(True)
            self.path_edits[key] = ed
            st = QLabel("")
            st.setFixedWidth(74)
            st.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.path_status_lbls[key] = st
            open_b = QPushButton("打开")
            open_b.setCursor(Qt.CursorShape.PointingHandCursor)
            open_b.clicked.connect(lambda _, k=key: open_folder(os.path.dirname(self.cfg[k]) if k == "xxmi_exe" else self.cfg[k]))
            chg_b = QPushButton("更改")
            chg_b.setCursor(Qt.CursorShape.PointingHandCursor)
            chg_b.clicked.connect(lambda _, k=key: self._change_path(k))
            row.addWidget(lb)
            row.addWidget(ed, 1)
            row.addWidget(st)
            row.addWidget(open_b)
            row.addWidget(chg_b)
            tip_lbl = QLabel(f"    {tip}")
            tip_lbl.setStyleSheet("font-size: 11px; color: #788396;")
            box.addLayout(row)
            box.addWidget(tip_lbl)
            l1.addLayout(box)
        lay.addWidget(c1)

        # Card 2: Preferences
        c2, l2 = make_card("使用习惯", "自动互斥、启用与刷新偏好")
        self.cb_mutex = QCheckBox("智能皮肤互斥 · 仅禁用冲突皮肤，同角色多皮肤可共存")
        self.cb_mutex.setChecked(bool(self.cfg.get("exclusive_per_character", True)))
        self.cb_mutex.stateChanged.connect(self._save_prefs)
        self.cb_auto_en = QCheckBox("下载完成后自动启用")
        self.cb_auto_en.setChecked(bool(self.cfg.get("auto_enable_after_download", True)))
        self.cb_auto_en.stateChanged.connect(self._save_prefs)
        self.cb_auto_f10 = QCheckBox("启停 Mod 后自动按 F10 刷新")
        self.cb_auto_f10.setChecked(bool(self.cfg.get("auto_f10_on_toggle", True)))
        self.cb_auto_f10.stateChanged.connect(self._save_prefs)
        l2.addWidget(self.cb_mutex)
        l2.addWidget(self.cb_auto_en)
        l2.addWidget(self.cb_auto_f10)
        lay.addWidget(c2)

        # Card 3: Cache & XXMI
        c3, l3 = make_card("缓存与维护", "清理缓存或查看运行日志")
        crow = QHBoxLayout()
        self.cache_lbl = QLabel("正在统计缓存...")
        self.cache_lbl.setStyleSheet("color: #c5f022; font-weight: 600;")
        clr_btn = QPushButton("清理缓存")
        clr_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clr_btn.clicked.connect(self._on_clear_cache)
        xxmi_ui_btn = QPushButton("打开 XXMI 设置")
        xxmi_ui_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        xxmi_ui_btn.clicked.connect(lambda: self.on_launch_game(nogui=False))
        log_btn = QPushButton("📄 打开运行日志")
        log_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        log_btn.setToolTip(f"日志目录：{LOG_DIR}")
        log_btn.clicked.connect(lambda: open_folder(LOG_FILE if os.path.isfile(LOG_FILE) else LOG_DIR))
        crow.addWidget(self.cache_lbl)
        crow.addStretch()
        crow.addWidget(log_btn)
        crow.addWidget(xxmi_ui_btn)
        crow.addWidget(clr_btn)
        l3.addLayout(crow)
        lay.addWidget(c3)

        lay.addStretch()
        scroll.setWidget(inner)
        return scroll

    def _change_path(self, key):
        if key == "xxmi_exe":
            p, _ = QFileDialog.getOpenFileName(self, "选择 XXMI Launcher.exe", self.cfg.get(key, ""), "可执行文件 (*.exe)")
        else:
            p = QFileDialog.getExistingDirectory(self, "选择文件夹", self.cfg.get(key, ""))
        if p:
            self.cfg[key] = os.path.normpath(p)
            save_settings(self.cfg)
            self.path_edits[key].setText(self.cfg[key])
            if key == "game_folder":
                sync_xxmi_game_folder(self.cfg.get("xxmi_root"), self.cfg[key])
            self._refresh_settings_stats()
            self.reload_local_mods()
            self.toast.show_toast("✓ 路径已保存并同步到 XXMI")

    def _save_prefs(self):
        self.cfg["exclusive_per_character"] = self.cb_mutex.isChecked()
        self.cfg["auto_enable_after_download"] = self.cb_auto_en.isChecked()
        self.cfg["auto_f10_on_toggle"] = self.cb_auto_f10.isChecked()
        save_settings(self.cfg)
        if hasattr(self, "mutex_hint"):
            self.mutex_hint.setText("✓ 同角色互斥防穿模已开启" if self.cfg["exclusive_per_character"] else "同角色互斥已关闭（允许多 Mod 叠加）")

    def _refresh_settings_stats(self):
        mb = dir_size_mb(CACHE_DIR)
        self.cache_lbl.setText(f"本地缓存 {mb:.1f} MB / 350 MB")
        checks = {
            "mods_source": os.path.isdir(self.cfg.get("mods_source", "")),
            "mods_target": os.path.isdir(self.cfg.get("mods_target", "")),
            "xxmi_exe": os.path.isfile(self.cfg.get("xxmi_exe", "")),
            "game_folder": os.path.isfile(os.path.join(self.cfg.get("game_folder", ""), "ZenlessZoneZero.exe")),
        }
        for k, ok in checks.items():
            lbl = self.path_status_lbls.get(k)
            if lbl:
                if ok:
                    lbl.setText("✓ 正常")
                    lbl.setStyleSheet("color: #c5f022; font-size: 11px; font-weight: 700; background-color: rgba(197,240,34,0.12); border-radius: 6px; padding: 3px 6px;")
                else:
                    lbl.setText("⚠ 需设置")
                    lbl.setStyleSheet("color: #ff7b7b; font-size: 11px; font-weight: 700; background-color: rgba(255,93,93,0.16); border-radius: 6px; padding: 3px 6px;")

    def _on_clear_cache(self):
        clear_all_caches()
        self._refresh_settings_stats()
        self.toast.show_toast("✓ 已清理全部图片与接口缓存")

    # ------------------------------------------------------------------
    # Top Bar Actions
    # ------------------------------------------------------------------
    def on_manual_f10(self):
        if simulate_f10():
            self.toast.show_toast("已发送 F10 刷新信号（请切回游戏窗口查看）")
        else:
            self.toast.show_toast("无法发送快捷键，请在游戏内手动按 F10")

    def on_launch_game(self, nogui=True):
        try:
            ok = launch_xxmi_zzz(self.cfg["xxmi_exe"], nogui=nogui)
            if ok:
                en = sum(1 for m in self.local_mods if m["enabled"])
                get_logger().info("Launched XXMI ZZMI (nogui=%s) with %d enabled mods.", nogui, en)
                if nogui:
                    self.toast.show_toast(f"🚀 正在静默加载 {en} 个 Mod 并直启《绝区零》...", 4500)
                else:
                    self.toast.show_toast("正在打开 XXMI 原生设置窗口...", 3000)
            else:
                self.toast.show_toast("已取消启动游戏")
        except Exception as e:
            get_logger().error("Launch XXMI failed: %s", e)
            QMessageBox.critical(self, "启动失败", str(e))


def main():
    logger = setup_logging()
    app = QApplication(sys.argv)
    app.setStyleSheet(APP_STYLESHEET)
    win = ZenModHubWindow()
    win.show()
    logger.info("Main window shown successfully.")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
