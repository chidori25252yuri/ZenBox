import re
import os
import sys
import ctypes
from datetime import datetime
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QDialog,
    QListWidget, QListWidgetItem, QProgressBar, QFrame, QSizePolicy,
    QApplication, QGraphicsDropShadowEffect, QScrollArea, QPlainTextEdit, QMenu,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
)
from PyQt6.QtCore import (
    Qt, QSize, QUrl, QRectF, pyqtSignal, QPropertyAnimation, QEasingCurve,
    pyqtProperty, QTimer, QThreadPool, QRunnable, QObject
)
from PyQt6.QtGui import (
    QPixmap, QImage, QPainter, QPainterPath, QColor, QBrush, QPen,
    QDesktopServices, QCursor, QIcon, QFontMetrics
)
from PyQt6.QtNetwork import QNetworkReply

from config import APP_DIR
from net import (
    make_cached_request, extract_gb_previews, fetch_cached_image_bytes,
    fetch_gb_mod_profile, BgWorker, run_in_pool,
)

_ASSETS_DIR = os.path.join(APP_DIR, "assets").replace("\\", "/")
_CHECK_SVG = f"{_ASSETS_DIR}/check.svg"
_CHEVRON_SVG = f"{_ASSETS_DIR}/chevron_down.svg"


def enable_dark_titlebar(widget):
    """Enable native Windows 10/11 dark title bar via DWM API."""
    if sys.platform != "win32":
        return
    try:
        hwnd = int(widget.winId())
        val = ctypes.c_int(1)
        dwm = ctypes.windll.dwmapi
        # DWMWA_USE_IMMERSIVE_DARK_MODE = 20 (Win11 & Win10 20H1+), fallback 19
        res = dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val))
        if res != 0:
            dwm.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(val), ctypes.sizeof(val))
        # Also set caption color to match #141720 on Win11 (DWMWA_CAPTION_COLOR = 35, COLORREF BGR)
        bgr = ctypes.c_int(0x00201714)
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(bgr), ctypes.sizeof(bgr))
    except Exception:
        pass


APP_STYLESHEET = """
* {
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    outline: none;
}
QMainWindow, QWidget#RootWidget {
    background-color: #0e1015;
    color: #eef2f6;
}
QFrame#TopBar {
    background-color: #141720;
    border-bottom: 1px solid #222736;
}
QFrame#SideBar {
    background-color: #12151d;
    border-right: 1px solid #202534;
}
QFrame#ToolBar {
    background-color: #12151d;
    border-bottom: 1px solid #1e2331;
}
QLabel {
    color: #eef2f6;
    background: transparent;
}
QLineEdit {
    background-color: #1a1e29;
    color: #eef2f6;
    border: 1px solid #2a3142;
    border-radius: 10px;
    padding: 7px 12px;
    font-size: 13px;
    selection-background-color: #c5f022;
    selection-color: #0e1015;
}
QLineEdit:focus {
    border: 1px solid #c5f022;
    background-color: #1e2330;
}
QComboBox {
    background-color: #1a1e29;
    color: #eef2f6;
    border: 1px solid #2a3142;
    border-radius: 10px;
    padding: 6px 12px;
    font-size: 13px;
    min-width: 110px;
}
QComboBox:hover, QComboBox:focus {
    border-color: #c5f022;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox::down-arrow {
    image: url("__CHEVRON_SVG__");
    width: 13px;
    height: 13px;
}
QComboBox QAbstractItemView {
    background-color: #1a1e29;
    color: #eef2f6;
    border: 1px solid #2e364a;
    border-radius: 8px;
    selection-background-color: #2c3448;
    selection-color: #c5f022;
    padding: 4px;
}
QPushButton {
    background-color: #1e2330;
    color: #e4e9f2;
    border: 1px solid #2c3345;
    border-radius: 9px;
    padding: 7px 14px;
    font-size: 13px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #272e3f;
    border-color: #3f4963;
}
QPushButton:pressed {
    background-color: #191d27;
}
QPushButton:disabled {
    color: #5b6475;
    background-color: #161922;
    border-color: #202532;
}
QPushButton#NavTab {
    background-color: transparent;
    color: #939dae;
    border: none;
    border-radius: 10px;
    padding: 8px 18px;
    font-size: 13px;
    font-weight: 600;
}
QPushButton#NavTab:hover {
    color: #ffffff;
    background-color: rgba(255, 255, 255, 0.06);
}
QPushButton#NavTab[active="true"] {
    background-color: #232938;
    color: #c5f022;
    border: 1px solid rgba(197, 240, 34, 0.35);
}
QPushButton#LaunchBtn {
    background-color: #c5f022;
    color: #0e1015;
    border: none;
    border-radius: 10px;
    padding: 9px 20px;
    font-size: 13px;
    font-weight: 800;
}
QPushButton#LaunchBtn:hover {
    background-color: #d6fb49;
}
QPushButton#LaunchBtn:pressed {
    background-color: #a9d116;
}
QPushButton#FilterPill {
    background-color: #191d27;
    color: #9ba5b5;
    border: 1px solid #262d3d;
    border-radius: 14px;
    padding: 5px 14px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#FilterPill:hover {
    color: #ffffff;
    border-color: #3c465e;
}
QPushButton#FilterPill[active="true"] {
    background-color: rgba(197, 240, 34, 0.14);
    color: #c5f022;
    border: 1px solid rgba(197, 240, 34, 0.5);
}
QCheckBox {
    color: #b5becc;
    spacing: 7px;
    font-size: 13px;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1px solid #3a4358;
    background-color: #181c26;
}
QCheckBox::indicator:hover {
    border-color: #c5f022;
}
QCheckBox::indicator:checked {
    background-color: #c5f022;
    border-color: #c5f022;
    image: url("__CHECK_SVG__");
}
QListWidget#CharSidebar {
    background-color: transparent;
    border: none;
    padding: 4px 6px;
}
QListWidget#CharSidebar::item {
    color: #c6cedb;
    padding: 7px 10px;
    margin: 2px 0px;
    border-radius: 9px;
    font-size: 13px;
}
QListWidget#CharSidebar::item:hover {
    background-color: rgba(255, 255, 255, 0.06);
    color: #ffffff;
}
QListWidget#CharSidebar::item:selected {
    background-color: rgba(197, 240, 34, 0.15);
    color: #c5f022;
    font-weight: 700;
}
QListWidget#CardGrid {
    background-color: #0e1015;
    border: none;
    padding: 12px;
}
QListWidget#CardGrid::item {
    border: none;
    background: transparent;
}
QListWidget#CardGrid::item:selected {
    background: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 4px 2px 4px 0px;
}
QScrollBar::handle:vertical {
    background: #2b3245;
    border-radius: 4px;
    min-height: 32px;
}
QScrollBar::handle:vertical:hover {
    background: #3f4a66;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
    height: 0px;
}
QScrollBar:horizontal {
    background: transparent;
    height: 8px;
}
QScrollBar::handle:horizontal {
    background: #2b3245;
    border-radius: 4px;
}
QMessageBox {
    background-color: #161a24;
    color: #eef2f6;
}
QMenu {
    background-color: #171c26;
    color: #eef2f6;
    border: 1px solid #2e364a;
    border-radius: 9px;
    padding: 5px;
}
QMenu::item {
    padding: 7px 16px;
    border-radius: 6px;
    font-size: 13px;
}
QMenu::item:selected {
    background-color: rgba(197, 240, 34, 0.16);
    color: #c5f022;
}
QMenu::separator {
    height: 1px;
    background-color: #252c3c;
    margin: 4px 8px;
}
""".replace("__CHECK_SVG__", _CHECK_SVG).replace("__CHEVRON_SVG__", _CHEVRON_SVG)


def make_rounded_pixmap(src_pixmap, target_w, target_h, dpr=1.0, radius=8, cover=False):
    """Scale pixmap cleanly at HiDPI physical resolution with smooth antialiasing & rounded corners."""
    if src_pixmap.isNull():
        return QPixmap()
    pw = max(1, int(target_w * dpr))
    ph = max(1, int(target_h * dpr))
    mode = Qt.AspectRatioMode.KeepAspectRatioByExpanding if cover else Qt.AspectRatioMode.KeepAspectRatio
    scaled = src_pixmap.scaled(QSize(pw, ph), mode, Qt.TransformationMode.SmoothTransformation)

    canvas = QPixmap(pw, ph)
    canvas.fill(QColor("#0b0d12"))
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

    path = QPainterPath()
    r = radius * dpr
    path.addRoundedRect(QRectF(0, 0, pw, ph), r, r)
    painter.setClipPath(path)

    x = (pw - scaled.width()) // 2
    y = (ph - scaled.height()) // 2
    painter.drawPixmap(x, y, scaled)
    painter.end()

    canvas.setDevicePixelRatio(dpr)
    return canvas


def make_avatar_icon(icon_path, size=28):
    if not icon_path or not os.path.isfile(icon_path):
        return QIcon()
    pix = QPixmap(icon_path)
    if pix.isNull():
        return QIcon()
    dpr = 2.0
    rounded = make_rounded_pixmap(pix, size, size, dpr=dpr, radius=size // 2, cover=True)
    return QIcon(rounded)


# Background local image loader so 90 cards render at 60 FPS without UI stalls
_LOCAL_THUMB_CACHE = {}  # (path, w, h, dpr) -> QPixmap
_ACTIVE_LOCAL_IMG_TASKS = set()


class _LocalImgSignals(QObject):
    loaded = pyqtSignal(str, QImage)
    finished = pyqtSignal()


class _LocalImgTask(QRunnable):
    def __init__(self, path, pw, ph):
        super().__init__()
        self.setAutoDelete(False)
        self.path = path
        self.pw = pw
        self.ph = ph
        self.signals = _LocalImgSignals()

    def run(self):
        try:
            img = QImage(self.path)
            if not img.isNull():
                img = img.scaled(
                    QSize(self.pw, self.ph),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            self.signals.loaded.emit(self.path, img)
        finally:
            self.signals.finished.emit()


def _start_local_img_task(task):
    _ACTIVE_LOCAL_IMG_TASKS.add(task)
    task.signals.finished.connect(lambda t=task: _ACTIVE_LOCAL_IMG_TASKS.discard(t))
    QThreadPool.globalInstance().start(task)


class SpinnerWidget(QWidget):
    def __init__(self, parent=None, size=44, color="#c5f022"):
        super().__init__(parent)
        self._angle = 0
        self._color = QColor(color)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setHidden(True)
        self.anim = QPropertyAnimation(self, b"angle", self)
        self.anim.setDuration(900)
        self.anim.setStartValue(0)
        self.anim.setEndValue(360)
        self.anim.setLoopCount(-1)

    def get_angle(self):
        return self._angle

    def set_angle(self, v):
        self._angle = v
        self.update()

    angle = pyqtProperty(int, get_angle, set_angle)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(self._color, 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        r = self.rect().adjusted(4, 4, -4, -4)
        p.drawArc(r, self._angle * 16, 105 * 16)

    def start(self):
        self.recenter()
        self.show()
        self.anim.start()

    def stop(self):
        self.anim.stop()
        self.hide()

    def recenter(self):
        if self.parentWidget():
            pr = self.parentWidget().rect()
            self.move(pr.center().x() - self.width() // 2, pr.center().y() - self.height() // 2)


class LogoBadge(QWidget):
    """Crisp geometrically-centered Z logo badge drawn with QPainter."""
    def __init__(self, size=36, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, self.width(), self.height()), 9, 9)
        p.fillPath(path, QBrush(QColor("#c5f022")))
        font = p.font()
        font.setFamily("Segoe UI")
        font.setPixelSize(21)
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor("#0e1015"))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Z")
        p.end()


class ClickableImageLabel(QLabel):
    clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class HdLightboxDialog(QDialog):
    """Unified full-resolution HD multi-image lightbox for both local files & online GameBanana mods."""
    download_requested = pyqtSignal(dict)
    toggle_requested = pyqtSignal(dict)
    open_folder_requested = pyqtSignal(str)

    def __init__(self, title, subtitle, sources, is_online=False, image_manager=None, mod_data=None, web_url=None, local_path=None, is_enabled=False, parent=None):
        super().__init__(parent)
        self.sources = sources or []
        self.is_online = is_online
        self.image_manager = image_manager
        self.mod_data = mod_data
        self.web_url = web_url
        self.local_path = local_path
        self.is_enabled = is_enabled
        self.idx = 0
        self.cur_pixmap = None
        self._alive = True
        self._titlebar_styled = False

        self.setWindowTitle(f"高清原图预览 · {title}")
        self.setModal(True)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.destroyed.connect(self._mark_dead)

        scr = QApplication.primaryScreen()
        if scr:
            g = scr.availableGeometry()
            self.resize(min(1240, int(g.width() * 0.84)), min(860, int(g.height() * 0.86)))
        else:
            self.resize(1120, 780)
        self.setMinimumSize(760, 540)
        self.setStyleSheet("""
            QDialog { background-color: #0e1015; color: #eef2f6; }
            QLabel { color: #eef2f6; }
            QPushButton {
                background-color: #1e2330; color: #eef2f6; border: 1px solid #2e364a;
                border-radius: 9px; padding: 8px 16px; font-size: 13px; font-weight: 600;
            }
            QPushButton:hover { background-color: #293042; border-color: #c5f022; }
            QPushButton:disabled { color: #565f70; background-color: #151821; border-color: #202532; }
        """)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(12)

        top = QHBoxLayout()
        t_lbl = QLabel(f"<b style='font-size:15px;'>{title}</b>  <span style='color:#8e98a8; font-size:12px;'>{subtitle}</span>")
        t_lbl.setWordWrap(True)
        top.addWidget(t_lbl, 1)
        self.res_lbl = QLabel("")
        self.res_lbl.setMinimumWidth(165)
        self.res_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.res_lbl.setStyleSheet("color: #c5f022; font-size: 12px; font-weight: 600;")
        top.addWidget(self.res_lbl)
        lay.addLayout(top)

        # Center row: HD image viewport + optional collapsible Author Info panel (for online mods)
        center_row = QHBoxLayout()
        center_row.setSpacing(12)

        self.viewport = QLabel("正在加载高清原图...")
        self.viewport.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.viewport.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.viewport.setStyleSheet("background-color: #090b0f; border: 1px solid #222837; border-radius: 12px;")
        center_row.addWidget(self.viewport, 1)

        self.spinner = SpinnerWidget(self.viewport, size=56)

        self.info_panel = None
        if self.is_online and self.mod_data and self.mod_data.get("_idRow"):
            self.info_panel = QFrame()
            self.info_panel.setFixedWidth(310)
            self.info_panel.setStyleSheet(
                "QFrame { background-color: #141822; border: 1px solid #232a3b; border-radius: 12px; }"
                "QLabel { border: none; background: transparent; }"
            )
            ilay = QVBoxLayout(self.info_panel)
            ilay.setContentsMargins(14, 12, 14, 12)
            ilay.setSpacing(8)
            ihdr = QLabel("📋 作者原帖简介与文件")
            ihdr.setStyleSheet("font-size: 13px; font-weight: 800; color: #c5f022;")
            ilay.addWidget(ihdr)
            self.info_date_lbl = QLabel("正在读取原帖详情...")
            self.info_date_lbl.setStyleSheet("font-size: 11px; color: #8b95a5;")
            ilay.addWidget(self.info_date_lbl)
            self.info_files_lbl = QLabel("")
            self.info_files_lbl.setWordWrap(True)
            self.info_files_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
            self.info_files_lbl.setMinimumHeight(44)
            self.info_files_lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            self.info_files_lbl.setStyleSheet(
                "font-size: 11px; color: #c6cedb; background-color: #0e1118; "
                "border: 1px solid #222838; border-radius: 7px; padding: 8px;"
            )
            ilay.addWidget(self.info_files_lbl)
            self.info_text = QPlainTextEdit()
            self.info_text.setReadOnly(True)
            self.info_text.setPlainText("正在加载作者说明...")
            self.info_text.setStyleSheet(
                "QPlainTextEdit { background-color: #0e1118; color: #dce3ee; "
                "border: 1px solid #222838; border-radius: 7px; padding: 8px; font-size: 12px; }"
            )
            ilay.addWidget(self.info_text, 1)
            center_row.addWidget(self.info_panel)

        lay.addLayout(center_row, 1)

        bot = QHBoxLayout()
        bot.setSpacing(10)
        self.prev_btn = QPushButton("◀ 上一张 (←)")
        self.prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.prev_btn.clicked.connect(self.show_prev)

        self.cnt_lbl = QLabel("")
        self.cnt_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cnt_lbl.setMinimumWidth(84)
        self.cnt_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #c5f022;")

        self.next_btn = QPushButton("下一张 (→) ▶")
        self.next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_btn.clicked.connect(self.show_next)

        bot.addWidget(self.prev_btn)
        bot.addWidget(self.cnt_lbl)
        bot.addWidget(self.next_btn)
        bot.addStretch()

        if self.info_panel is not None:
            self.info_toggle_btn = QPushButton("📋 收起简介")
            self.info_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.info_toggle_btn.clicked.connect(self._toggle_info_panel)
            bot.addWidget(self.info_toggle_btn)

        if self.web_url:
            web_btn = QPushButton("🌐 浏览器查看原帖")
            web_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            web_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.web_url)))
            bot.addWidget(web_btn)

        if self.local_path:
            dir_btn = QPushButton("📂 打开文件夹")
            dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            dir_btn.clicked.connect(lambda: self.open_folder_requested.emit(self.local_path))
            bot.addWidget(dir_btn)

        if self.is_online and self.mod_data:
            dl_btn = QPushButton("下载并导入本地库")
            dl_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            dl_btn.setStyleSheet("""
                QPushButton { background-color: #c5f022; color: #0e1015; border: none; border-radius: 9px; padding: 8px 18px; font-weight: 800; }
                QPushButton:hover { background-color: #d6fb49; }
            """)
            dl_btn.clicked.connect(self._on_download)
            bot.addWidget(dl_btn)
        elif (not self.is_online) and self.mod_data:
            self.tog_btn = QPushButton("✓ 已启用（点击禁用）" if self.is_enabled else "启用此 Mod")
            self.tog_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self._style_toggle()
            self.tog_btn.clicked.connect(self._on_toggle)
            bot.addWidget(self.tog_btn)

        lay.addLayout(bot)

        if self.sources:
            self._update_nav()
            QTimer.singleShot(0, lambda: self._alive and self.load_index(0))
        else:
            self.viewport.setText("该 Mod 暂无预览图")
            self._update_nav()

        if self.info_panel is not None:
            QTimer.singleShot(20, self._load_online_profile_info)

    def _toggle_info_panel(self):
        if self.info_panel is None:
            return
        vis = not self.info_panel.isVisible()
        self.info_panel.setVisible(vis)
        self.info_toggle_btn.setText("📋 收起简介" if vis else "📋 查看简介")
        QTimer.singleShot(10, self._render_current)

    def _load_online_profile_info(self):
        if not self._alive or not self.mod_data or not self.mod_data.get("_idRow"):
            return
        mid = self.mod_data["_idRow"]
        w = BgWorker(fetch_gb_mod_profile, mid)
        w.signals.result.connect(self._on_profile_info_loaded)
        w.signals.error.connect(self._on_profile_info_error)
        run_in_pool(w)

    def _on_profile_info_loaded(self, info):
        if not self._alive or self.info_panel is None:
            return
        try:
            ts = info.get("updated") or self.mod_data.get("_tsDateUpdated") or self.mod_data.get("_tsDateAdded")
            dt_s = datetime.fromtimestamp(ts).strftime("%Y-%m-%d") if ts else "未知"
            self.info_date_lbl.setText(f"最后更新：{dt_s}   ·   共 {len(info.get('files', []))} 个可下载压缩包")
            files = info.get("files", [])
            if files:
                lines = []
                for f in files[:6]:
                    ln = f"• {f['name']} ({f['size_mb']} MB)"
                    if f.get("desc"):
                        ln += f"\n  {f['desc']}"
                    lines.append(ln)
                self.info_files_lbl.setText("\n".join(lines))
            else:
                self.info_files_lbl.setText("无附件列表")
            self.info_files_lbl.adjustSize()
            self.info_text.setPlainText(info.get("text", "作者未填写说明。"))
        except RuntimeError:
            pass

    def _on_profile_info_error(self, err):
        if not self._alive or self.info_panel is None:
            return
        try:
            self.info_date_lbl.setText("原帖说明读取失败（可点下方浏览器查看）")
            self.info_text.setPlainText(str(err))
        except RuntimeError:
            pass

    def _mark_dead(self):
        self._alive = False

    def showEvent(self, event):
        super().showEvent(event)
        if not self._titlebar_styled:
            self._titlebar_styled = True
            enable_dark_titlebar(self)

    def _style_toggle(self):
        if self.is_enabled:
            self.tog_btn.setText("✓ 已启用（点击禁用）")
            self.tog_btn.setStyleSheet("QPushButton { background-color: #c5f022; color: #0e1015; border: none; font-weight: 800; } QPushButton:hover { background-color: #d6fb49; }")
        else:
            self.tog_btn.setText("启用此 Mod")
            self.tog_btn.setStyleSheet("QPushButton { background-color: #252c3d; color: #eef2f6; border: 1px solid #3a455e; font-weight: 700; } QPushButton:hover { border-color: #c5f022; color: #c5f022; }")

    def _on_toggle(self):
        self.is_enabled = not self.is_enabled
        self._style_toggle()
        self.toggle_requested.emit(self.mod_data)

    def _on_download(self):
        self.download_requested.emit(self.mod_data)
        self.accept()

    def _update_nav(self):
        n = len(self.sources)
        self.cnt_lbl.setText(f"{self.idx + 1} / {n}" if n else "0 / 0")
        self.prev_btn.setEnabled(n > 1)
        self.next_btn.setEnabled(n > 1)

    def show_prev(self):
        if len(self.sources) > 1:
            self.load_index((self.idx - 1) % len(self.sources))

    def show_next(self):
        if len(self.sources) > 1:
            self.load_index((self.idx + 1) % len(self.sources))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Left:
            self.show_prev()
        elif event.key() == Qt.Key.Key_Right:
            self.show_next()
        elif event.key() == Qt.Key.Key_Escape:
            self.reject()
        else:
            super().keyPressEvent(event)

    def wheelEvent(self, event):
        if len(self.sources) > 1:
            if event.angleDelta().y() < 0:
                self.show_next()
            elif event.angleDelta().y() > 0:
                self.show_prev()
        else:
            super().wheelEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.spinner.recenter()
        self._render_current()

    def _render_current(self):
        if self.cur_pixmap and not self.cur_pixmap.isNull():
            dpr = self.viewport.devicePixelRatioF() or 1.0
            w = max(1, int((self.viewport.width() - 8) * dpr))
            h = max(1, int((self.viewport.height() - 8) * dpr))
            sc = self.cur_pixmap.scaled(QSize(w, h), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            sc.setDevicePixelRatio(dpr)
            self.viewport.setPixmap(sc)

    def closeEvent(self, event):
        self._alive = False
        super().closeEvent(event)

    def load_index(self, i):
        if not self._alive or not self.sources:
            return
        self.idx = i
        self.cur_pixmap = None
        self._update_nav()
        src = self.sources[i]

        if not self.is_online:
            pix = QPixmap(src)
            if not pix.isNull():
                self.cur_pixmap = pix
                self.res_lbl.setText(f"原图分辨率 {pix.width()} × {pix.height()}")
                self._render_current()
            else:
                self.res_lbl.setText("")
                self.viewport.setText("无法读取图片文件")
            return

        # Online HD fetch via pooled requests.Session + persistent disk cache (inherits system proxy!)
        self.res_lbl.setText("正在加载原图...")
        self.viewport.clear()
        self.spinner.start()

        worker = BgWorker(fetch_cached_image_bytes, src, timeout=25)
        worker.signals.result.connect(lambda data, exp=i: self._on_bytes_loaded(data, exp))
        worker.signals.error.connect(lambda err, exp=i: self._on_bytes_error(err, exp))
        run_in_pool(worker)

        # Prefetch next HD image into persistent disk cache (safely pinned!)
        if len(self.sources) > 1:
            nxt = self.sources[(i + 1) % len(self.sources)]
            run_in_pool(BgWorker(fetch_cached_image_bytes, nxt, timeout=25))

    def _on_bytes_loaded(self, data, exp):
        if not self._alive or exp != self.idx:
            return
        try:
            self.spinner.stop()
            pix = QPixmap()
            if data and pix.loadFromData(data):
                self.cur_pixmap = pix
                self.res_lbl.setText(f"原图分辨率 {pix.width()} × {pix.height()}")
                self._render_current()
            else:
                self.res_lbl.setText("")
                self.viewport.setText("图片格式解析失败")
        except RuntimeError:
            pass

    def _on_bytes_error(self, err, exp):
        if not self._alive or exp != self.idx:
            return
        try:
            self.spinner.stop()
            self.res_lbl.setText("")
            self.viewport.setText(f"加载失败：{err}")
        except RuntimeError:
            pass


class LocalModCard(QFrame):
    toggle_requested = pyqtSignal(dict)
    preview_requested = pyqtSignal(dict)
    open_folder_requested = pyqtSignal(str)
    hotkeys_requested = pyqtSignal(dict)
    delete_requested = pyqtSignal(dict)
    favorite_requested = pyqtSignal(dict)
    rename_requested = pyqtSignal(dict)
    change_char_requested = pyqtSignal(dict)
    change_preview_requested = pyqtSignal(dict)
    variant_selected = pyqtSignal(dict, dict)

    def __init__(self, mod_info, parent=None, variants=None):
        super().__init__(parent)
        self.mod_info = mod_info
        self.variants = variants if (variants and len(variants) > 1) else [mod_info]
        self._alive = True
        self.setFixedSize(258, 304)
        self.setObjectName("ModCard")
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        self.destroyed.connect(self._mark_dead)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(7)

        # Preview image box
        self.img_lbl = ClickableImageLabel()
        self.img_lbl.setFixedSize(236, 140)
        self.img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.img_lbl.setStyleSheet("background-color: #0b0d12; border-radius: 8px; color: #5b6475; font-size: 12px;")
        self.img_lbl.clicked.connect(lambda: self.preview_requested.emit(self.mod_info))

        # Status badge (top-left)
        self.status_badge = QLabel("已启用", self.img_lbl)
        self.status_badge.setStyleSheet(
            "background-color: #c5f022; color: #0e1015; font-size: 10px; font-weight: 800; "
            "padding: 2px 7px; border-radius: 5px;"
        )
        self.status_badge.adjustSize()
        self.status_badge.move(7, 7)
        self.status_badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        # Clickable Favorite star button (top-right of preview)
        self.fav_btn = QPushButton("★" if mod_info.get("favorite", False) else "☆", self.img_lbl)
        self.fav_btn.setFixedSize(26, 24)
        self.fav_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fav_btn.setToolTip("取消收藏" if mod_info.get("favorite", False) else "收藏置顶")
        self.fav_btn.move(236 - 26 - 6, 6)
        self.fav_btn.clicked.connect(lambda: self.favorite_requested.emit(self.mod_info))

        # Image count badge (bottom-right)
        n_img = len(mod_info.get("previews", []))
        if n_img > 0:
            self.img_lbl.setToolTip(f"点击查看高清大图（共 {n_img} 张）")
            cnt_badge = QLabel(f"🔍 {n_img}P" if n_img > 1 else "🔍 大图", self.img_lbl)
            cnt_badge.setStyleSheet(
                "background-color: rgba(10, 12, 18, 175); color: #eef2f6; font-size: 10px; font-weight: 600; "
                "padding: 2px 6px; border-radius: 5px;"
            )
            cnt_badge.adjustSize()
            cnt_badge.move(236 - cnt_badge.width() - 6, 140 - cnt_badge.height() - 6)
            cnt_badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        lay.addWidget(self.img_lbl)
        self._load_thumb()

        # Clean 1-line elided title + optional 1-line version subtitle (never clipped)
        raw_name = mod_info["mod_name"]
        m_var = re.search(r"\s*\[([^\]]+)\]\s*$", raw_name)
        disp_name = raw_name[:m_var.start()].strip() if m_var else raw_name
        var_tag = m_var.group(1).strip() if m_var else ""

        tip_lines = [raw_name]
        if mod_info.get("author"):
            tip_lines.append(f"作者：{mod_info['author']}")
        if mod_info.get("size_mb"):
            tip_lines.append(f"体积：{mod_info['size_mb']:.1f} MB")
        full_tip = "\n".join(tip_lines)

        t_lbl = QLabel()
        t_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #f1f5f9;")
        t_lbl.setFixedHeight(20)
        fm_t = QFontMetrics(t_lbl.font())
        t_lbl.setText(fm_t.elidedText(disp_name, Qt.TextElideMode.ElideRight, 232))
        t_lbl.setToolTip(full_tip)
        lay.addWidget(t_lbl)

        if var_tag:
            v_lbl = QLabel()
            v_lbl.setStyleSheet("font-size: 11px; font-weight: 500; color: #7dd3fc;")
            v_lbl.setFixedHeight(16)
            fm_v = QFontMetrics(v_lbl.font())
            v_lbl.setText(fm_v.elidedText(var_tag, Qt.TextElideMode.ElideRight, 232))
            v_lbl.setToolTip(f"当前版本：{var_tag}")
            lay.addWidget(v_lbl)

        # Character + Hotkeys meta row
        meta_row = QHBoxLayout()
        meta_row.setSpacing(4)
        char_pill = QLabel(mod_info["character"])
        char_pill.setStyleSheet(
            "background-color: rgba(88, 166, 255, 0.14); color: #79b8ff; "
            "font-size: 11px; font-weight: 600; padding: 2px 6px; border-radius: 5px;"
        )
        meta_row.addWidget(char_pill)

        hk_cnt = len(mod_info.get("hotkeys", []))
        if hk_cnt > 0:
            hk_btn = QPushButton(f"{hk_cnt}键")
            hk_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            hk_btn.setToolTip("查看此 Mod 游戏内切换快捷键")
            hk_btn.setStyleSheet(
                "QPushButton { background-color: #212634; color: #9ea8b8; border: none; "
                "font-size: 11px; padding: 2px 6px; border-radius: 5px; font-weight: 600; }"
                "QPushButton:hover { color: #c5f022; background-color: #2a3142; }"
            )
            hk_btn.clicked.connect(lambda: self.hotkeys_requested.emit(self.mod_info))
            meta_row.addWidget(hk_btn)

        if len(self.variants) > 1:
            ver_btn = QPushButton(f"{len(self.variants)}版 ▾")
            ver_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            ver_btn.setToolTip(f"此 Mod 有 {len(self.variants)} 个版本已合并，点击快速切换版本")
            ver_btn.setStyleSheet(
                "QPushButton { background-color: rgba(197, 240, 34, 0.14); color: #c5f022; "
                "border: 1px solid rgba(197, 240, 34, 0.35); font-size: 11px; padding: 2px 6px; "
                "border-radius: 5px; font-weight: 700; }"
                "QPushButton:hover { background-color: rgba(197, 240, 34, 0.28); }"
            )
            ver_btn.clicked.connect(lambda: self._show_variants_menu(ver_btn))
            meta_row.addWidget(ver_btn)

        sz_mb = float(mod_info.get("size_mb") or 0.0)
        if sz_mb > 0.1 and not (hk_cnt > 0 and len(self.variants) > 1):
            sz_lbl = QLabel(f"{sz_mb:.0f}M" if sz_mb >= 10 else f"{sz_mb:.1f}M")
            sz_lbl.setStyleSheet("color: #7d889e; font-size: 11px; font-weight: 600;")
            sz_lbl.setToolTip(f"磁盘占用约 {sz_mb:.1f} MB")
            meta_row.addWidget(sz_lbl)
        meta_row.addStretch()
        lay.addLayout(meta_row)
        lay.addStretch()

        # Bottom controls row
        act = QHBoxLayout()
        act.setSpacing(6)
        self.toggle_btn = QPushButton()
        self.toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_btn.clicked.connect(lambda: self.toggle_requested.emit(self.mod_info))
        act.addWidget(self.toggle_btn, 1)

        dir_btn = QPushButton("📂")
        dir_btn.setFixedSize(34, 32)
        dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        dir_btn.setToolTip("打开 Mod 所在文件夹")
        dir_btn.setStyleSheet("QPushButton { padding: 0; font-size: 13px; background-color: #202533; border: 1px solid #2d3548; border-radius: 8px; } QPushButton:hover { border-color: #58a6ff; }")
        dir_btn.clicked.connect(lambda: self.open_folder_requested.emit(self.mod_info["path"]))
        act.addWidget(dir_btn)

        del_btn = QPushButton("🗑")
        del_btn.setFixedSize(34, 32)
        del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        del_btn.setToolTip("彻底删除此 Mod")
        del_btn.setStyleSheet("QPushButton { padding: 0; font-size: 13px; background-color: #202533; border: 1px solid #2d3548; border-radius: 8px; } QPushButton:hover { border-color: #ff5d5d; color: #ff6b6b; }")
        del_btn.clicked.connect(lambda: self.delete_requested.emit(self.mod_info))
        act.addWidget(del_btn)
        lay.addLayout(act)

        self.refresh_state()

    def _show_variants_menu(self, anchor_btn):
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background-color: #161a24; color: #eef2f6; border: 1px solid #323c54; border-radius: 8px; padding: 4px; }"
            "QMenu::item { padding: 7px 14px; border-radius: 5px; font-size: 12px; }"
            "QMenu::item:selected { background-color: #26314a; color: #c5f022; }"
        )
        is_coexist = self.mod_info.get("character") == "绝区零其他"
        for v in self.variants:
            vn = v["mod_name"]
            m_v = re.search(r"\s*\[([^\]]+)\]\s*$", vn)
            label = m_v.group(1).strip() if m_v else (v.get("file_name") or vn)
            sz = float(v.get("size_mb") or 0.0)
            sz_s = f" · {sz:.0f}M" if sz >= 1 else ""
            if is_coexist:
                chk = "☑ " if v.get("enabled") else "☐ "
                act = menu.addAction(f"{chk}{label}{sz_s}")
            else:
                prefix = "● " if v is self.mod_info else "   "
                en_s = "  ✓ 已启用" if v.get("enabled") else ""
                act = menu.addAction(f"{prefix}{label}{sz_s}{en_s}")
            act.triggered.connect(lambda _, target=v: self.variant_selected.emit(self.mod_info, target))
        menu.exec(anchor_btn.mapToGlobal(anchor_btn.rect().bottomLeft()))

    def _show_context_menu(self, pos):
        menu = QMenu(self)
        a_ren = menu.addAction("✏️ 重命名显示名称")
        a_chr = menu.addAction("🏷️ 修改归属角色")
        a_cov = menu.addAction("🖼️ 更换封面预览图")
        chosen = menu.exec(self.mapToGlobal(pos))
        if chosen == a_ren:
            self.rename_requested.emit(self.mod_info)
        elif chosen == a_chr:
            self.change_char_requested.emit(self.mod_info)
        elif chosen == a_cov:
            self.change_preview_requested.emit(self.mod_info)

    def _mark_dead(self):
        self._alive = False

    def refresh_state(self):
        en = self.mod_info.get("enabled", False)
        fav = bool(self.mod_info.get("favorite", False))
        self.status_badge.setVisible(en)
        self.fav_btn.setText("★" if fav else "☆")
        self.fav_btn.setToolTip("取消收藏" if fav else "收藏置顶")
        if fav:
            self.fav_btn.setStyleSheet(
                "QPushButton { background-color: rgba(10, 12, 18, 210); color: #f6c945; border: 1px solid rgba(246, 201, 69, 0.55); border-radius: 6px; padding: 0; font-size: 13px; font-weight: 800; }"
                "QPushButton:hover { background-color: rgba(10, 12, 18, 240); }"
            )
        else:
            self.fav_btn.setStyleSheet(
                "QPushButton { background-color: rgba(10, 12, 18, 130); color: rgba(238, 242, 246, 175); border: 1px solid rgba(255, 255, 255, 30); border-radius: 6px; padding: 0; font-size: 13px; }"
                "QPushButton:hover { background-color: rgba(10, 12, 18, 210); color: #f6c945; border-color: rgba(246, 201, 69, 0.6); }"
            )
        if en:
            self.setStyleSheet(
                "QFrame#ModCard { background-color: #1b2122; border: 2px solid #c5f022; border-radius: 12px; }"
                "QFrame#ModCard:hover { background-color: #202829; }"
            )
            self.toggle_btn.setText("✓ 已启用")
            self.toggle_btn.setStyleSheet(
                "QPushButton { background-color: #c5f022; color: #0e1015; border: none; border-radius: 8px; padding: 6px 10px; font-weight: 800; font-size: 12px; }"
                "QPushButton:hover { background-color: #d6fb49; }"
            )
        else:
            self.setStyleSheet(
                "QFrame#ModCard { background-color: #171b24; border: 1px solid #242b3b; border-radius: 12px; }"
                "QFrame#ModCard:hover { background-color: #1d222e; border-color: #39445e; }"
            )
            self.toggle_btn.setText("启用")
            self.toggle_btn.setStyleSheet(
                "QPushButton { background-color: #232938; color: #dce3ee; border: 1px solid #313a4f; border-radius: 8px; padding: 6px 10px; font-weight: 700; font-size: 12px; }"
                "QPushButton:hover { background-color: #2c3447; border-color: #c5f022; color: #c5f022; }"
            )

    def _load_thumb(self):
        thumb = self.mod_info.get("thumb")
        if not thumb or not os.path.isfile(thumb):
            self.img_lbl.setText("暂无预览图")
            return
        dpr = self.img_lbl.devicePixelRatioF() or 1.0
        key = (thumb, 236, 140, round(dpr, 2))
        cached = _LOCAL_THUMB_CACHE.get(key)
        if cached:
            self.img_lbl.setPixmap(cached)
            return
        self.img_lbl.setText("加载中...")
        task = _LocalImgTask(thumb, int(236 * dpr), int(140 * dpr))
        task.signals.loaded.connect(lambda p, img, k=key, d=dpr: self._on_thumb_loaded(img, k, d))
        _start_local_img_task(task)

    def _on_thumb_loaded(self, qimg, cache_key, dpr):
        if not self._alive:
            return
        try:
            if not qimg.isNull():
                pix = make_rounded_pixmap(QPixmap.fromImage(qimg), 236, 140, dpr=dpr, radius=8, cover=False)
                _LOCAL_THUMB_CACHE[cache_key] = pix
                self.img_lbl.setPixmap(pix)
            else:
                self.img_lbl.setText("预览图损坏")
        except RuntimeError:
            pass


class OnlineModCard(QFrame):
    download_requested = pyqtSignal(dict)
    cancel_requested = pyqtSignal(dict)
    preview_requested = pyqtSignal(dict, list)

    def __init__(self, mod_data, image_manager, is_installed=False, active_progress=None, parent=None):
        super().__init__(parent)
        self.mod_data = mod_data
        self.image_manager = image_manager
        self.is_installed = is_installed
        self._dl_state = "idle"
        self._alive = True
        self._active_reply = None
        self.card_url, self.hd_urls = extract_gb_previews(mod_data)

        self.setFixedSize(258, 300)
        self.setObjectName("OnlineCard")
        self.setStyleSheet(
            "QFrame#OnlineCard { background-color: #171b24; border: 1px solid #242b3b; border-radius: 12px; }"
            "QFrame#OnlineCard:hover { background-color: #1d222e; border-color: #465375; }"
        )
        self.destroyed.connect(self._on_destroyed)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(6)

        self.img_lbl = ClickableImageLabel()
        self.img_lbl.setFixedSize(236, 140)
        self.img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.img_lbl.setStyleSheet("background-color: #0b0d12; border-radius: 8px; color: #5b6475; font-size: 12px;")

        # Installed badge (top-left)
        self.installed_badge = QLabel("✓ 已在本地库", self.img_lbl)
        self.installed_badge.setStyleSheet(
            "background-color: rgba(197, 240, 34, 225); color: #0e1015; font-size: 10px; font-weight: 800; "
            "padding: 2px 7px; border-radius: 5px;"
        )
        self.installed_badge.adjustSize()
        self.installed_badge.move(7, 7)
        self.installed_badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.installed_badge.setVisible(is_installed)

        if self.hd_urls:
            self.img_lbl.setToolTip(f"点击查看高清原图（共 {len(self.hd_urls)} 张）")
            self.img_lbl.clicked.connect(lambda: self.preview_requested.emit(self.mod_data, self.hd_urls))
            badge = QLabel(f"🔍 高清 {len(self.hd_urls)}P" if len(self.hd_urls) > 1 else "🔍 高清大图", self.img_lbl)
            badge.setStyleSheet(
                "background-color: rgba(10, 12, 18, 175); color: #eef2f6; font-size: 10px; font-weight: 600; "
                "padding: 2px 6px; border-radius: 5px;"
            )
            badge.adjustSize()
            badge.move(236 - badge.width() - 6, 140 - badge.height() - 6)
            badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self.spinner = SpinnerWidget(self.img_lbl, size=36, color="#58a6ff")
        lay.addWidget(self.img_lbl)
        self._load_thumb()

        name = mod_data.get("_sName", "未命名 Mod")
        short_name = name if len(name) <= 34 else name[:33] + "…"
        t_lbl = QLabel(short_name)
        t_lbl.setToolTip(name)
        t_lbl.setWordWrap(True)
        t_lbl.setMaximumHeight(36)
        t_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #eef2f6;")
        lay.addWidget(t_lbl)

        creator = mod_data.get("_aSubmitter", {}).get("_sName", "Unknown")
        cat_name = mod_data.get("_aCategory", {}).get("_sName", "")
        sub_lbl = QLabel(f"作者: {creator}" + (f"  ·  {cat_name}" if cat_name else ""))
        sub_lbl.setStyleSheet("font-size: 11px; color: #838e9e;")
        lay.addWidget(sub_lbl)

        likes = mod_data.get("_nLikeCount", 0)
        dls = mod_data.get("_nDownloadCount", 0)
        ts = mod_data.get("_tsDateUpdated") or mod_data.get("_tsDateAdded") or 0
        date_str = datetime.fromtimestamp(ts).strftime("%y-%m-%d") if ts else ""
        import time as _t
        is_old = bool(ts and (_t.time() - ts) > 180 * 86400)
        stats_txt = f"👍 {likes}   ⬇ {dls}" + (f"   🕒 {date_str}" if date_str else "")
        if is_old:
            stats_txt += " · 较旧"
        stats = QLabel(stats_txt)
        stats.setStyleSheet(f"font-size: 11px; color: {'#e3b341' if is_old else '#9ea8b8'};")
        if is_old:
            stats.setToolTip("该 Mod 超过半年未更新，请留意是否适配当前游戏版本")
        lay.addWidget(stats)
        lay.addStretch()

        self.dl_btn = QPushButton("下载并导入")
        self.dl_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dl_btn.clicked.connect(self._on_dl_btn_clicked)
        lay.addWidget(self.dl_btn)

        if active_progress is not None:
            self.set_download_state("downloading", active_progress)
        else:
            self.set_download_state("done" if is_installed else "idle")

    def _on_dl_btn_clicked(self):
        if self._dl_state in ("downloading", "retrying"):
            self.cancel_requested.emit(self.mod_data)
        else:
            self.download_requested.emit(self.mod_data)

    def set_download_state(self, state, progress=0, speed=0.0, note=""):
        if not self._alive:
            return
        self._dl_state = state
        try:
            if state == "retrying":
                self.dl_btn.setEnabled(True)
                self.dl_btn.setText(f"↻ {note or f'自动续传 {progress}%'} · 取消")
                self.dl_btn.setStyleSheet(
                    "QPushButton { background-color: #312819; color: #f5b942; border: 1px solid rgba(245, 185, 66, 0.55); border-radius: 8px; padding: 7px 12px; font-weight: 700; font-size: 12px; }"
                    "QPushButton:hover { background-color: rgba(255, 93, 93, 0.22); color: #ff7b7b; border-color: #ff5d5d; }"
                )
            elif state == "failed":
                self.dl_btn.setEnabled(True)
                self.dl_btn.setText("⚠ 下载失败 · 点击重试")
                self.dl_btn.setToolTip(note or "下载失败，点击重新下载")
                self.dl_btn.setStyleSheet(
                    "QPushButton { background-color: rgba(255, 93, 93, 0.18); color: #ff8585; border: 1px solid rgba(255, 93, 93, 0.55); border-radius: 8px; padding: 7px 12px; font-weight: 700; font-size: 12px; }"
                    "QPushButton:hover { background-color: rgba(255, 93, 93, 0.34); color: #ffffff; border-color: #ff5d5d; }"
                )
            elif state == "downloading":
                if progress >= 100:
                    self.dl_btn.setEnabled(False)
                    self.dl_btn.setText("📦 解压导入中...")
                    self.dl_btn.setStyleSheet(
                        "QPushButton { background-color: #252d3f; color: #c5f022; border: 1px solid rgba(197, 240, 34, 0.45); border-radius: 8px; padding: 7px 12px; font-weight: 700; font-size: 12px; }"
                    )
                else:
                    self.dl_btn.setEnabled(True)
                    spd = f" · {speed:.1f}MB/s" if speed > 0.05 else ""
                    self.dl_btn.setText(f"⏳ {progress}%{spd} · 取消")
                    self.dl_btn.setStyleSheet(
                        "QPushButton { background-color: #252d3f; color: #c5f022; border: 1px solid rgba(197, 240, 34, 0.45); border-radius: 8px; padding: 7px 12px; font-weight: 700; font-size: 12px; }"
                        "QPushButton:hover { background-color: rgba(255, 93, 93, 0.22); color: #ff7b7b; border-color: #ff5d5d; }"
                    )
            elif state == "done":
                self.is_installed = True
                self.installed_badge.setVisible(True)
                self.dl_btn.setEnabled(True)
                n_files = len(self.mod_data.get("_aFiles", []))
                self.dl_btn.setText("✓ 已入库（可选其他版本）" if n_files > 1 else "✓ 已在本地库")
                self.dl_btn.setStyleSheet(
                    "QPushButton { background-color: rgba(197, 240, 34, 0.14); color: #c5f022; border: 1px solid rgba(197, 240, 34, 0.4); border-radius: 8px; padding: 7px 12px; font-weight: 700; font-size: 12px; }"
                    "QPushButton:hover { background-color: rgba(197, 240, 34, 0.24); }"
                )
            else:
                self.dl_btn.setEnabled(True)
                self.dl_btn.setText("下载并导入")
                self.dl_btn.setStyleSheet(
                    "QPushButton { background-color: #1f6feb; color: #ffffff; border: none; border-radius: 8px; padding: 7px 12px; font-weight: 700; font-size: 12px; }"
                    "QPushButton:hover { background-color: #388bfd; }"
                    "QPushButton:pressed { background-color: #1858bd; }"
                )
        except RuntimeError:
            pass

    def _on_destroyed(self):
        self._alive = False
        if self._active_reply:
            try:
                self._active_reply.abort()
            except Exception:
                pass
            self._active_reply = None

    def _load_thumb(self):
        if not self.card_url:
            self.img_lbl.setText("暂无预览图")
            return
        self.spinner.start()
        worker = BgWorker(fetch_cached_image_bytes, self.card_url, timeout=18)
        worker.signals.result.connect(self._on_bytes_loaded)
        worker.signals.error.connect(self._on_bytes_error)
        run_in_pool(worker)

    def _on_bytes_loaded(self, data):
        if not self._alive:
            return
        try:
            self.spinner.stop()
            pix = QPixmap()
            if data and pix.loadFromData(data):
                dpr = self.img_lbl.devicePixelRatioF() or 1.0
                self.img_lbl.setPixmap(make_rounded_pixmap(pix, 236, 140, dpr=dpr, radius=8, cover=False))
            else:
                self.img_lbl.setText("图片解析失败")
        except RuntimeError:
            pass

    def _on_bytes_error(self, err):
        if not self._alive:
            return
        try:
            self.spinner.stop()
            self.img_lbl.setText("图片加载失败")
        except RuntimeError:
            pass


class FilePickerDialog(QDialog):
    def __init__(self, mod_name, files, installed_file_ids=None, parent=None):
        super().__init__(parent)
        self.selected_file = None
        self.selected_files = []
        self.installed_file_ids = installed_file_ids or set()
        self._rows = []

        self.setWindowTitle(f"选择下载版本 · {mod_name}")
        self.setMinimumSize(580, 410)
        enable_dark_titlebar(self)
        self.setStyleSheet("""
            QDialog { background-color: #141720; color: #eef2f6; }
            QScrollArea { background-color: #0e1015; border: 1px solid #262d3d; border-radius: 10px; }
            QPushButton { background-color: #22293a; color: #eef2f6; border: 1px solid #323c54; border-radius: 6px; padding: 6px 14px; font-size: 13px; }
            QPushButton:hover { background-color: #2c354b; border-color: #4b5a7d; }
        """)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        hint = QLabel("点击任意条目即可勾选，支持多选批量下载")
        hint.setStyleSheet("font-size: 13px; color: #aeb8cc;")
        lay.addWidget(hint)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        container.setStyleSheet("background-color: #0e1015;")
        cl = QVBoxLayout(container)
        cl.setContentsMargins(8, 8, 8, 8)
        cl.setSpacing(6)

        first_unchecked = -1
        for idx, f in enumerate(files):
            fid = str(f.get("_idRow") or "")
            is_inst = bool(fid and fid in self.installed_file_ids)
            if not is_inst and first_unchecked < 0:
                first_unchecked = idx
            row_w = self._make_row(f, is_inst)
            self._rows.append(row_w)
            cl.addWidget(row_w)
        cl.addStretch(1)
        scroll.setWidget(container)
        lay.addWidget(scroll, 1)

        if self._rows:
            default_idx = first_unchecked if first_unchecked >= 0 else 0
            self._set_row_checked(self._rows[default_idx], True)

        btns = QHBoxLayout()
        sel_new_btn = QPushButton("全选未下载")
        sel_new_btn.clicked.connect(self._select_uninstalled)
        btns.addWidget(sel_new_btn)

        clr_btn = QPushButton("清空")
        clr_btn.clicked.connect(self._clear_all)
        btns.addWidget(clr_btn)

        btns.addStretch()
        c_btn = QPushButton("取消")
        c_btn.clicked.connect(self.reject)
        self.ok_btn = QPushButton("开始下载")
        self.ok_btn.setStyleSheet("QPushButton { background-color: #c5f022; color: #0e1015; border: none; font-weight: 800; padding: 8px 18px; border-radius: 6px; } QPushButton:disabled { background-color: #2a3142; color: #6e788d; }")
        self.ok_btn.clicked.connect(self.accept)
        btns.addWidget(c_btn)
        btns.addWidget(self.ok_btn)
        lay.addLayout(btns)
        self._update_ok_text()

    def _make_row(self, f, is_inst):
        card = QFrame()
        card.setObjectName("FileRow")
        card.setCursor(Qt.CursorShape.PointingHandCursor)
        card._file_data = f
        card._is_inst = is_inst
        card._checked = False

        hl = QHBoxLayout(card)
        hl.setContentsMargins(12, 10, 12, 10)
        hl.setSpacing(10)

        chk_lbl = QLabel("☐")
        chk_lbl.setFixedWidth(20)
        chk_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        chk_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        card._chk_lbl = chk_lbl
        hl.addWidget(chk_lbl, 0, Qt.AlignmentFlag.AlignTop)

        vl = QVBoxLayout()
        vl.setSpacing(3)

        fn = f.get("_sFile", "未知文件")
        sz_mb = f.get("_nFilesize", 0) / (1024 * 1024)
        ts = f.get("_tsDateAdded")
        dt_s = datetime.fromtimestamp(ts).strftime("%Y-%m-%d") if ts else ""
        meta_parts = [f"{sz_mb:.2f} MB"]
        if dt_s:
            meta_parts.append(dt_s)
        inst_html = "  <span style='color:#6ee7b7;font-weight:700;'>✓ 已下载</span>" if is_inst else ""
        top_lbl = QLabel(f"<b>{fn}</b>  <span style='color:#8a95ad;font-size:12px;'>· {' · '.join(meta_parts)}</span>{inst_html}")
        top_lbl.setWordWrap(True)
        top_lbl.setStyleSheet("color: #f1f5f9; font-size: 13px; background: transparent;")
        top_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        vl.addWidget(top_lbl)

        desc = (f.get("_sDescription") or "").strip()
        if desc:
            d_lbl = QLabel(desc)
            d_lbl.setWordWrap(True)
            d_lbl.setStyleSheet("color: #9aa6bc; font-size: 12px; background: transparent;")
            d_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            vl.addWidget(d_lbl)

        hl.addLayout(vl, 1)

        def _on_press(ev, c=card):
            if ev.button() == Qt.MouseButton.LeftButton:
                self._set_row_checked(c, not c._checked)
                self._update_ok_text()
        card.mousePressEvent = _on_press
        self._apply_row_style(card)
        return card

    def _apply_row_style(self, card):
        if card._checked:
            card.setStyleSheet(
                "QFrame#FileRow { background-color: rgba(197, 240, 34, 0.12); border: 2px solid #c5f022; border-radius: 8px; }"
                "QFrame#FileRow QLabel { border: none; background: transparent; }"
            )
            card._chk_lbl.setText("☑")
            card._chk_lbl.setStyleSheet("color: #c5f022; font-size: 16px; font-weight: bold; border: none; background: transparent;")
        else:
            card.setStyleSheet(
                "QFrame#FileRow { background-color: #151923; border: 2px solid #242b3c; border-radius: 8px; }"
                "QFrame#FileRow:hover { background-color: #1b202d; border-color: #3a4660; }"
                "QFrame#FileRow QLabel { border: none; background: transparent; }"
            )
            card._chk_lbl.setText("☐")
            card._chk_lbl.setStyleSheet("color: #6b768c; font-size: 16px; border: none; background: transparent;")

    def _set_row_checked(self, card, checked):
        card._checked = checked
        self._apply_row_style(card)

    def _select_uninstalled(self):
        for c in self._rows:
            self._set_row_checked(c, not c._is_inst)
        self._update_ok_text()

    def _clear_all(self):
        for c in self._rows:
            self._set_row_checked(c, False)
        self._update_ok_text()

    def _update_ok_text(self):
        cnt = sum(1 for c in self._rows if c._checked)
        self.ok_btn.setText(f"批量下载 {cnt}" if cnt > 1 else (f"开始下载 {cnt}" if cnt == 1 else "请先勾选"))
        self.ok_btn.setEnabled(cnt > 0)

    def accept(self):
        self.selected_files = [c._file_data for c in self._rows if c._checked]
        self.selected_file = self.selected_files[0] if self.selected_files else None
        if self.selected_files:
            super().accept()

class DownloadProgressDialog(QDialog):
    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setWindowTitle("正在下载并安装 Mod")
        self.setModal(True)
        self.setFixedSize(440, 128)
        self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        self.setStyleSheet("""
            QDialog { background-color: #141720; color: #eef2f6; }
            QProgressBar { background-color: #0e1015; border: 1px solid #2a3142; border-radius: 7px; height: 14px; text-align: center; color: #eef2f6; font-size: 11px; }
            QProgressBar::chunk { background-color: #c5f022; border-radius: 6px; }
        """)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        self.lbl = QLabel(f"正在下载：{title}")
        self.lbl.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        lay.addWidget(self.lbl)
        lay.addWidget(self.bar)

    def set_progress(self, val):
        self.bar.setValue(val)
        if val >= 100:
            self.lbl.setText("下载完成，正在安全解压并导入本地 Mod 库...")


class HelpGuideDialog(QDialog):
    """Clean dark-themed built-in usage guide dialog."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("使用指南 · ZenBox")
        self.setMinimumSize(620, 520)
        self.setStyleSheet("""
            QDialog { background-color: #12151d; color: #eef2f6; }
            QLabel { color: #dce3ee; }
            QFrame#StepCard { background-color: #181c27; border: 1px solid #262e42; border-radius: 10px; }
        """)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        hdr = QLabel("📖 ZenBox 使用指南")
        hdr.setStyleSheet("font-size: 15px; font-weight: 800; color: #c5f022;")
        lay.addWidget(hdr)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        body = QWidget()
        body.setStyleSheet("background: transparent;")
        blay = QVBoxLayout(body)
        blay.setContentsMargins(0, 0, 6, 0)
        blay.setSpacing(10)

        sections = [
            ("1. 确认游戏路径",
             "首次启动会自动查找绝区零目录。如无法启动，进入「设置」确认绝区零游戏目录指向包含 ZenlessZoneZero.exe 的文件夹，其余路径已自动配置。"),
            ("2. 导入与多版本管理",
             "• 直接拖入 .zip / .rar / .7z 压缩包或 Mod 文件夹，或点击「＋ 导入」。\n"
             "• 同标题多版本会自动合并为一张卡片，点击「N个版本 ▾」即可快速切换。\n"
             "• 智能皮肤互斥默认开启，同一角色的不同皮肤可同时启用。"),
            ("3. 在线浏览与批量下载",
             "切换到「在线发现」可按角色筛选或搜索，点击封面查看大图与原帖说明。点击「下载并导入」后台静默下载；多版本 Mod 点击整条卡片即可勾选批量下载。"),
            ("4. 快捷键与性能体检",
             "• 点击卡片上的「N键」查看自动解析的中文按键、全局冲突提示，并支持弹窗内直接改键与恢复默认。\n"
             "• 点击工具栏「⚡ 性能体检」可检测并一键优化 8K 贴图、未压缩贴图、缺失 Mipmap 与着色器空转，优化前自动备份并支持一键还原。"),
            ("5. 启动游戏与画面建议",
             "• 点击右上角「启动绝区零」加载已启用 Mod；游戏内按 F10 热刷新，换装按键请确保为英文输入法。\n"
             "• 画面建议：角色动态质量高、高精角色动画关闭、无边框全屏。\n"
             "• 请勿在公开平台发布带右下角 UID 的截图；从官方启动器进入即可恢复纯净原版。"),
        ]
        for title, text in sections:
            f = QFrame()
            f.setObjectName("StepCard")
            fl = QVBoxLayout(f)
            fl.setContentsMargins(14, 11, 14, 11)
            fl.setSpacing(5)
            tl = QLabel(title)
            tl.setStyleSheet("font-size: 13px; font-weight: 800; color: #ffffff;")
            dl = QLabel(text)
            dl.setWordWrap(True)
            dl.setStyleSheet("font-size: 12px; color: #b7c0cf; line-height: 1.5;")
            fl.addWidget(tl)
            fl.addWidget(dl)
            blay.addWidget(f)

        blay.addStretch()
        scroll.setWidget(body)
        lay.addWidget(scroll, 1)

        ok = QPushButton("我知道了")
        ok.setCursor(Qt.CursorShape.PointingHandCursor)
        ok.setStyleSheet("QPushButton { background-color: #c5f022; color: #0e1015; border: none; border-radius: 6px; font-weight: 800; padding: 8px 22px; } QPushButton:hover { background-color: #d6fb49; }")
        ok.clicked.connect(self.accept)
        lay.addWidget(ok, alignment=Qt.AlignmentFlag.AlignRight)

    def showEvent(self, event):
        super().showEvent(event)
        enable_dark_titlebar(self)


class KeyCaptureDialog(QDialog):
    """Lightweight modal dialog that captures a keyboard shortcut and converts it to 3DMigoto syntax."""
    def __init__(self, action_title, current_key, parent=None):
        super().__init__(parent)
        self.migoto_key = ""
        self.display_key = ""
        self.setWindowTitle(f"修改快捷键 · {action_title}")
        self.setFixedSize(400, 190)
        enable_dark_titlebar(self)
        self.setStyleSheet("""
            QDialog { background-color: #141720; color: #eef2f6; }
            QPushButton { background-color: #22293a; color: #eef2f6; border: 1px solid #323c54; border-radius: 6px; padding: 6px 14px; }
            QPushButton:hover { background-color: #2c354b; }
            QPushButton#OkBtn { background-color: #c5f022; color: #111318; border: none; font-weight: bold; }
            QPushButton#OkBtn:disabled { background-color: #2a3142; color: #6e788d; }
        """)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        lay.addWidget(QLabel(f"当前功能：<b>{action_title}</b>（原键位：{current_key}）"))

        self.preview = QLabel("请直接按下新的键盘组合键（按 Esc 取消）...")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setStyleSheet(
            "background-color: #0e1015; border: 1px dashed #4b5a7d; border-radius: 8px; "
            "padding: 16px; font-size: 15px; font-weight: bold; color: #c5f022;"
        )
        lay.addWidget(self.preview, 1)

        btns = QHBoxLayout()
        btns.addStretch(1)
        c_btn = QPushButton("取消")
        c_btn.clicked.connect(self.reject)
        self.ok_btn = QPushButton("保存新键位")
        self.ok_btn.setObjectName("OkBtn")
        self.ok_btn.setEnabled(False)
        self.ok_btn.clicked.connect(self.accept)
        btns.addWidget(c_btn)
        btns.addWidget(self.ok_btn)
        lay.addLayout(btns)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
            return
        from hotkey_parser import qt_key_to_migoto
        migoto, disp = qt_key_to_migoto(event.key(), int(event.modifiers().value))
        if migoto and disp:
            self.migoto_key = migoto
            self.display_key = disp
            self.preview.setText(f"{disp}\n({migoto})")
            self.ok_btn.setEnabled(True)


class HotkeysDialog(QDialog):
    hotkeys_updated = pyqtSignal(dict)

    def __init__(self, mod_info, parent=None, all_mods=None):
        super().__init__(parent)
        self.mod_info = mod_info
        self.all_mods = all_mods or []
        _clean_wt = re.sub(r"\s*\[[^\]]+\]\s*$", "", mod_info["mod_name"]).strip()
        self.setWindowTitle(f"快捷键 · {_clean_wt}")
        self.resize(820, 540)
        self.setMinimumSize(640, 400)
        enable_dark_titlebar(self)
        self.setStyleSheet("""
            QDialog { background-color: #141720; color: #eef2f6; }
            QTableWidget {
                background-color: #0e1015;
                alternate-background-color: #131620;
                border: 1px solid #262d3d;
                border-radius: 8px;
                gridline-color: #1f2535;
                color: #dce3ee;
                selection-background-color: #24304a;
                font-size: 12px;
            }
            QHeaderView::section {
                background-color: #1a1f2e;
                color: #a7b4cc;
                border: none;
                border-bottom: 1px solid #262d3d;
                padding: 7px 10px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton {
                background-color: #22293a;
                color: #eef2f6;
                border: 1px solid #323c54;
                border-radius: 6px;
                padding: 6px 14px;
                font-size: 13px;
            }
            QPushButton:hover { background-color: #2c354b; border-color: #4b5a7d; }
            QPushButton#PrimaryBtn {
                background-color: #c5f022;
                color: #111318;
                border: none;
                font-weight: bold;
            }
            QPushButton#PrimaryBtn:hover { background-color: #d6fb4c; }
        """)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        hdr = QHBoxLayout()
        self.title_lbl = QLabel()
        self.title_lbl.setStyleSheet("font-size: 15px; color: #eef2f6;")
        hdr.addWidget(self.title_lbl, 1)

        self.refresh_btn = QPushButton("↻ 重新解析")
        self.refresh_btn.setToolTip("重新扫描此 Mod 的 .ini 与 ReadMe 说明文档，更新按键与效果")
        self.refresh_btn.clicked.connect(self._reparse_hotkeys)
        hdr.addWidget(self.refresh_btn)
        lay.addLayout(hdr)

        self.tip_lbl = QLabel()
        self.tip_lbl.setWordWrap(True)
        self.tip_lbl.setStyleSheet(
            "background-color: #1b2218; border: 1px solid #3c5426; border-radius: 6px; "
            "padding: 7px 10px; color: #d4f288; font-size: 12px;"
        )
        self.tip_lbl.setVisible(False)
        lay.addWidget(self.tip_lbl)

        self.conflict_lbl = QLabel()
        self.conflict_lbl.setWordWrap(True)
        self.conflict_lbl.setStyleSheet(
            "background-color: #2a181c; border: 1px solid #7f2f3d; border-radius: 6px; "
            "padding: 7px 10px; color: #fca5a5; font-size: 12px;"
        )
        self.conflict_lbl.setVisible(False)
        lay.addWidget(self.conflict_lbl)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["快捷键组合", "功能 / 效果", "档位说明与冲突检测", "改键"])
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(3, 72)
        lay.addWidget(self.table, 1)

        ftr = QHBoxLayout()
        self.readme_btn = QPushButton("📄 查看原始说明文档")
        self.readme_btn.clicked.connect(self._show_readme)
        self.readme_btn.setVisible(False)
        ftr.addWidget(self.readme_btn)

        self.restore_btn = QPushButton("↺ 恢复原键位")
        self.restore_btn.setToolTip("从 .ini.keybak 备份恢复此 Mod 修改前的原始快捷键")
        self.restore_btn.clicked.connect(self._restore_defaults)
        self.restore_btn.setVisible(False)
        ftr.addWidget(self.restore_btn)

        open_dir_btn = QPushButton("📂 打开目录")
        open_dir_btn.clicked.connect(self._open_mod_dir)
        ftr.addWidget(open_dir_btn)

        ftr.addStretch(1)
        ok = QPushButton("知道了")
        ok.setObjectName("PrimaryBtn")
        ok.clicked.connect(self.accept)
        ftr.addWidget(ok)
        lay.addLayout(ftr)

        self._readme_files = []
        self._populate()

    def _populate(self):
        from hotkey_parser import (
            get_mod_readme_summary, HOTKEY_PARSER_VERSION,
            detect_hotkey_conflicts, has_hotkey_backup,
        )
        from mod_ops import refresh_mod_hotkeys

        mod_path = self.mod_info.get("path", "")
        hks = self.mod_info.get("hotkeys", [])
        if mod_path and hks and int(hks[0].get("parser_ver") or 0) < HOTKEY_PARSER_VERSION:
            hks = refresh_mod_hotkeys(mod_path)
            self.mod_info["hotkeys"] = hks

        base_mn = re.sub(r"\s*\[[^\]]+\]\s*$", "", self.mod_info["mod_name"]).strip()
        if len(base_mn) > 34:
            base_mn = base_mn[:33] + "…"
        self.title_lbl.setText(
            f"<b>{base_mn}</b>  <span style='color:#8a95ad;font-size:12px;'>· {len(hks)} 组快捷键 · 改键后按 F10 生效</span>"
        )
        tips, readme_files = get_mod_readme_summary(mod_path)
        self._readme_files = readme_files
        self.readme_btn.setVisible(bool(readme_files))
        self.restore_btn.setVisible(has_hotkey_backup(mod_path))
        if tips:
            self.tip_lbl.setText("💡 菜单提示：" + "  |  ".join(tips))
            self.tip_lbl.setVisible(True)
        else:
            self.tip_lbl.setVisible(False)

        conflicts = detect_hotkey_conflicts(self.mod_info, self.all_mods) if self.all_mods else {}
        high_cnt = sum(1 for cs in conflicts.values() if any(c["severity"] == "high" for c in cs))
        med_cnt = len(conflicts) - high_cnt
        if high_cnt or med_cnt:
            msg_parts = []
            if high_cnt:
                msg_parts.append(f"与全局/其他 Mod 存在 {high_cnt} 处键位冲突，建议改键")
            if med_cnt:
                msg_parts.append(f"🟠 {med_cnt} 处与其他已启用角色 Mod 同键（同屏/切人时可能同时触发）")
            self.conflict_lbl.setText("⚠ 冲突检测：" + " · ".join(msg_parts))
            self.conflict_lbl.setVisible(True)
        else:
            self.conflict_lbl.setVisible(False)

        self.table.setRowCount(0)
        for hk in hks:
            row = self.table.rowCount()
            self.table.insertRow(row)

            key_str = hk.get("key", "")
            desc_str = hk.get("description", "")
            detail_str = hk.get("detail", "")
            raw_key = hk.get("raw_key", "")
            sigs = hk.get("sigs") or []

            # Collect conflicts for this row
            row_confs = []
            for sg in sigs:
                row_confs.extend(conflicts.get(sg, []))

            has_high = any(c["severity"] == "high" for c in row_confs)
            has_med = bool(row_confs) and not has_high

            it_key = QTableWidgetItem(("🔴 " if has_high else ("🟠 " if has_med else "")) + key_str)
            it_key.setForeground(QColor("#f87171" if has_high else ("#fbbf24" if has_med else "#c5f022")))
            f_key = it_key.font()
            f_key.setBold(True)
            it_key.setFont(f_key)
            if raw_key:
                it_key.setToolTip(f"INI 原始键位: {raw_key}")

            it_desc = QTableWidgetItem(desc_str)
            it_desc.setForeground(QColor("#eef2f6"))
            f_desc = it_desc.font()
            f_desc.setBold(True)
            it_desc.setFont(f_desc)

            full_det = detail_str
            if row_confs:
                c_names = [f"{c['character']}-{c['mod_name']}({c['description']})" for c in row_confs[:3]]
                tag = "🔴 与全局 Mod 冲突: " if has_high else ""
                full_det = tag + ", ".join(c_names) + (f"\n{detail_str}" if detail_str else "")
            it_det = QTableWidgetItem(full_det)
            it_det.setForeground(QColor("#fca5a5" if has_high else ("#fcd34d" if has_med else "#a7b4cc")))
            if full_det:
                it_det.setToolTip(full_det)

            self.table.setItem(row, 0, it_key)
            self.table.setItem(row, 1, it_desc)
            self.table.setItem(row, 2, it_det)

            if hk.get("source_file") and hk.get("section"):
                eb = QPushButton("改键")
                eb.setFixedWidth(56)
                eb.setStyleSheet("padding: 4px 8px; font-size: 12px;")
                eb.clicked.connect(lambda _, h=hk: self._edit_hotkey(h))
                self.table.setCellWidget(row, 3, eb)
            else:
                self.table.setItem(row, 3, QTableWidgetItem("—"))

        # Measure bold text widths explicitly so key combos like "Ctrl + Alt + ," NEVER clip
        max_w0, max_w1 = 110, 110
        for r in range(self.table.rowCount()):
            it0 = self.table.item(r, 0)
            if it0:
                w0 = QFontMetrics(it0.font()).horizontalAdvance(it0.text()) + 34
                if w0 > max_w0:
                    max_w0 = w0
            it1 = self.table.item(r, 1)
            if it1:
                w1 = QFontMetrics(it1.font()).horizontalAdvance(it1.text()) + 28
                if w1 > max_w1:
                    max_w1 = w1
        self.table.setColumnWidth(0, min(max_w0, 240))
        self.table.setColumnWidth(1, min(max_w1, 200))
        self.table.resizeRowsToContents()
        for r in range(self.table.rowCount()):
            if self.table.rowHeight(r) < 36:
                self.table.setRowHeight(r, 36)

    def _edit_hotkey(self, hk):
        from hotkey_parser import update_ini_hotkey
        from mod_ops import refresh_mod_hotkeys
        dlg = KeyCaptureDialog(hk.get("description", hk.get("section", "")), hk.get("key", ""), self)
        if dlg.exec() and dlg.migoto_key:
            ok = update_ini_hotkey(
                self.mod_info.get("path", ""),
                hk.get("source_file", ""),
                hk.get("section", ""),
                dlg.migoto_key,
            )
            if ok:
                self.mod_info["hotkeys"] = refresh_mod_hotkeys(self.mod_info["path"])
                self._populate()
                self.hotkeys_updated.emit(self.mod_info)

    def _restore_defaults(self):
        from hotkey_parser import restore_ini_hotkeys
        from mod_ops import refresh_mod_hotkeys
        mod_path = self.mod_info.get("path", "")
        if restore_ini_hotkeys(mod_path) > 0:
            self.mod_info["hotkeys"] = refresh_mod_hotkeys(mod_path)
            self._populate()
            self.hotkeys_updated.emit(self.mod_info)

    def _reparse_hotkeys(self):
        from mod_ops import refresh_mod_hotkeys
        mod_path = self.mod_info.get("path", "")
        if not mod_path:
            return
        self.mod_info["hotkeys"] = refresh_mod_hotkeys(mod_path)
        self._populate()
        self.hotkeys_updated.emit(self.mod_info)

    def _open_mod_dir(self):
        from mod_ops import open_folder
        mod_path = self.mod_info.get("path", "")
        if mod_path:
            open_folder(mod_path)

    def _show_readme(self):
        if not self._readme_files:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"原始说明文档 · {self.mod_info['mod_name']}")
        dlg.resize(680, 500)
        enable_dark_titlebar(dlg)
        dlg.setStyleSheet("QDialog { background-color: #141720; color: #eef2f6; }")
        v = QVBoxLayout(dlg)
        v.setContentsMargins(14, 14, 14, 14)
        ed = QPlainTextEdit()
        ed.setReadOnly(True)
        ed.setStyleSheet(
            "QPlainTextEdit { background-color: #0e1015; color: #dce3ee; "
            "border: 1px solid #262d3d; border-radius: 8px; padding: 10px; "
            "font-family: Consolas, 'Microsoft YaHei UI', monospace; font-size: 12px; }"
        )
        chunks = []
        for fp in self._readme_files[:3]:
            try:
                with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                    txt = f.read().strip()
                if txt:
                    chunks.append(f"=== {os.path.basename(fp)} ===\n{txt}")
            except OSError:
                pass
        ed.setPlainText("\n\n".join(chunks))
        v.addWidget(ed, 1)
        btn = QPushButton("关闭")
        btn.clicked.connect(dlg.accept)
        v.addWidget(btn, alignment=Qt.AlignmentFlag.AlignRight)
        dlg.exec()

class DownloadDockWidget(QFrame):
    """Expandable non-blocking floating download queue with live speed, retry/resume, and persistent failure recovery."""
    cancel_all_requested = pyqtSignal()
    cancel_one_requested = pyqtSignal(str)
    retry_one_requested = pyqtSignal(str)
    dismiss_one_requested = pyqtSignal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self._expanded = False
        self._last_tasks = {}
        self._failed_tasks = {}
        self.setFixedWidth(410)
        self.setStyleSheet("""
            QFrame#DownloadDock {
                background-color: rgba(20, 24, 34, 248);
                border: 1px solid rgba(197, 240, 34, 0.45);
                border-radius: 12px;
            }
            QLabel { background: transparent; border: none; }
            QProgressBar {
                background-color: #0e1015; border: 1px solid #2a3142;
                border-radius: 4px; height: 7px; text-align: center;
            }
            QProgressBar::chunk { background-color: #c5f022; border-radius: 3px; }
        """)
        self.setObjectName("DownloadDock")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 12)
        lay.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(6)
        self.title_lbl = QLabel("⬇ 后台下载中")
        self.title_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #c5f022;")
        self.speed_lbl = QLabel("")
        self.speed_lbl.setStyleSheet("font-size: 11px; font-weight: 700; color: #eef2f6;")
        self.expand_btn = QPushButton("▲ 展开")
        self.expand_btn.setFixedHeight(24)
        self.expand_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.expand_btn.setStyleSheet(
            "QPushButton { background-color: #232938; color: #dce3ee; border: 1px solid #323b52; border-radius: 6px; padding: 0px 8px; font-size: 11px; font-weight: 600; }"
            "QPushButton:hover { border-color: #c5f022; color: #c5f022; }"
        )
        self.expand_btn.clicked.connect(self._toggle_expand)

        self.cancel_btn = QPushButton("✕ 全部")
        self.cancel_btn.setFixedHeight(24)
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.setStyleSheet(
            "QPushButton { background-color: rgba(255, 93, 93, 0.16); color: #ff8080; border: 1px solid rgba(255, 93, 93, 0.45); border-radius: 6px; padding: 0px 8px; font-size: 11px; font-weight: 700; }"
            "QPushButton:hover { background-color: rgba(255, 93, 93, 0.32); color: #ffffff; border-color: #ff5d5d; }"
        )
        self.cancel_btn.clicked.connect(self.cancel_all_requested.emit)

        top.addWidget(self.title_lbl, 1)
        top.addWidget(self.speed_lbl)
        top.addWidget(self.expand_btn)
        top.addWidget(self.cancel_btn)
        lay.addLayout(top)

        self.summary_name = QLabel("")
        self.summary_name.setStyleSheet("font-size: 11px; color: #9aa3b2;")
        lay.addWidget(self.summary_name)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        lay.addWidget(self.bar)

        # Expandable per-task list container
        self.detail_box = QWidget()
        self.detail_lay = QVBoxLayout(self.detail_box)
        self.detail_lay.setContentsMargins(0, 4, 0, 0)
        self.detail_lay.setSpacing(6)
        self.detail_box.setHidden(True)
        lay.addWidget(self.detail_box)

        self.setHidden(True)

    def _sync_dock_height(self):
        if self._expanded:
            n_act = len(self._last_tasks)
            n_fail = len(self._failed_tasks)
            h = 52 + n_act * 54 + n_fail * 66
            h = min(440, max(96, h))
        else:
            h = 84
        self.setFixedHeight(h)
        self.reposition()

    def _set_expanded(self, flag):
        self._expanded = bool(flag)
        self.expand_btn.setText("▼ 收起" if self._expanded else "▲ 展开")
        self.detail_box.setVisible(self._expanded)
        self.summary_name.setVisible(not self._expanded)
        self.bar.setVisible(not self._expanded and bool(self._last_tasks))
        self._rebuild_detail_rows()
        self._sync_dock_height()

    def _toggle_expand(self):
        self._set_expanded(not self._expanded)

    def _rebuild_detail_rows(self):
        while self.detail_lay.count():
            it = self.detail_lay.takeAt(0)
            w = it.widget()
            if w:
                w.deleteLater()
        if not self._expanded:
            return

        for mid, info in list(self._last_tasks.items()):
            row_f = QFrame()
            row_f.setStyleSheet("QFrame { background-color: #121620; border: 1px solid #22293a; border-radius: 7px; }")
            rl = QVBoxLayout(row_f)
            rl.setContentsMargins(8, 6, 8, 6)
            rl.setSpacing(4)
            rtop = QHBoxLayout()
            nm = info["name"]
            if len(nm) > 25:
                nm = nm[:24] + "…"
            nl = QLabel(nm)
            nl.setStyleSheet("font-size: 11px; font-weight: 600; color: #eef2f6;")
            pct = info.get("progress", 0)
            spd = info.get("speed", 0.0)
            dm, tm = info.get("done_mb", 0.0), info.get("total_mb", 0.0)
            st = info.get("status", "downloading")
            if st == "retrying":
                stat = f"续传重试 ({info.get('attempt', 2)}/{info.get('max_attempts', 5)})"
            elif pct >= 100 or st == "extracting":
                stat = "解压导入中..."
            else:
                stat = f"{pct}% · {spd:.1f}MB/s" if spd > 0.05 else f"{pct}%"
                if tm > 0:
                    stat += f" ({dm:.1f}/{tm:.1f}M)"
            sl = QLabel(stat)
            sl.setStyleSheet("font-size: 10px; color: #f5b942;" if st == "retrying" else "font-size: 10px; color: #8b95a5;")
            cb = QPushButton("✕")
            cb.setFixedSize(20, 20)
            cb.setCursor(Qt.CursorShape.PointingHandCursor)
            cb.setStyleSheet(
                "QPushButton { padding: 0; font-size: 10px; background-color: #252b3b; color: #ff8080; border: none; border-radius: 4px; }"
                "QPushButton:hover { background-color: #ff5d5d; color: #ffffff; }"
            )
            cb.clicked.connect(lambda _, m=mid: self.cancel_one_requested.emit(m))
            rtop.addWidget(nl, 1)
            rtop.addWidget(sl)
            rtop.addWidget(cb)
            rl.addLayout(rtop)
            pb = QProgressBar()
            pb.setRange(0, 100)
            pb.setValue(min(100, pct))
            pb.setTextVisible(False)
            pb.setFixedHeight(5)
            rl.addWidget(pb)
            self.detail_lay.addWidget(row_f)

        # Persistent failed download rows with 1-click Retry & Dismiss
        for mid, finfo in list(self._failed_tasks.items()):
            row_f = QFrame()
            row_f.setStyleSheet("QFrame { background-color: rgba(58, 22, 26, 220); border: 1px solid rgba(255, 93, 93, 0.55); border-radius: 7px; }")
            rl = QVBoxLayout(row_f)
            rl.setContentsMargins(8, 6, 8, 6)
            rl.setSpacing(4)
            rtop = QHBoxLayout()
            nm = finfo.get("name", "Mod")
            if len(nm) > 24:
                nm = nm[:23] + "…"
            nl = QLabel(f"⚠ {nm}")
            nl.setStyleSheet("font-size: 11px; font-weight: 700; color: #ff9d9d;")
            rb = QPushButton("↻ 重试")
            rb.setFixedHeight(22)
            rb.setCursor(Qt.CursorShape.PointingHandCursor)
            rb.setStyleSheet(
                "QPushButton { background-color: #c5f022; color: #0e1015; border: none; border-radius: 5px; padding: 0px 9px; font-size: 10px; font-weight: 800; }"
                "QPushButton:hover { background-color: #d7fb4d; }"
            )
            rb.clicked.connect(lambda _, m=mid: self.retry_one_requested.emit(m))
            db = QPushButton("✕")
            db.setFixedSize(20, 20)
            db.setCursor(Qt.CursorShape.PointingHandCursor)
            db.setStyleSheet(
                "QPushButton { padding: 0; font-size: 10px; background-color: #2f1f23; color: #ff9d9d; border: none; border-radius: 4px; }"
                "QPushButton:hover { background-color: #ff5d5d; color: #ffffff; }"
            )
            db.clicked.connect(lambda _, m=mid: self.dismiss_one_requested.emit(m))
            rtop.addWidget(nl, 1)
            rtop.addWidget(rb)
            rtop.addWidget(db)
            rl.addLayout(rtop)
            err_txt = str(finfo.get("error", "网络中断"))
            if len(err_txt) > 46:
                err_txt = err_txt[:45] + "…"
            el = QLabel(err_txt)
            el.setStyleSheet("font-size: 10px; color: #f0b8b8;")
            rl.addWidget(el)
            self.detail_lay.addWidget(row_f)

    def update_tasks(self, tasks_dict, failed_dict=None, auto_expand_failed=False):
        self._last_tasks = tasks_dict or {}
        if failed_dict is not None:
            self._failed_tasks = failed_dict
        if not self._last_tasks and not self._failed_tasks:
            self.hide()
            return
        if auto_expand_failed and self._failed_tasks:
            self._expanded = True
            self.expand_btn.setText("▼ 收起")
            self.detail_box.setVisible(True)
            self.summary_name.setVisible(False)
            self.bar.setVisible(False)

        cnt = len(self._last_tasks)
        fcnt = len(self._failed_tasks)
        if cnt > 0:
            items = list(self._last_tasks.values())
            avg_pct = int(sum(x.get("progress", 0) for x in items) / cnt)
            total_spd = sum(x.get("speed", 0.0) for x in items)
            cur = items[-1]
            short_name = cur["name"] if len(cur["name"]) <= 34 else cur["name"][:33] + "…"
            fail_suffix = f" · ⚠ {fcnt}失败" if fcnt else ""
            self.title_lbl.setText(f"⬇ 后台下载 ({cnt}){fail_suffix}")
            self.title_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #c5f022;")
            spd_s = f"{total_spd:.1f} MB/s · " if total_spd > 0.05 else ""
            if cur.get("status") == "retrying":
                self.speed_lbl.setText(f"自动续传中...")
            else:
                self.speed_lbl.setText("解压中..." if avg_pct >= 100 else f"{spd_s}{avg_pct}%")
            self.summary_name.setText(short_name)
            self.bar.setValue(min(100, avg_pct))
            self.bar.setVisible(not self._expanded)
            self.cancel_btn.setText("✕ 全部")
        else:
            # Only failed items remain -> keep dock clearly visible so user can 1-click retry!
            self.title_lbl.setText(f"⚠ {fcnt} 个下载失败（可点击重试）")
            self.title_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #ff8585;")
            self.speed_lbl.setText("")
            last_f = list(self._failed_tasks.values())[-1]
            self.summary_name.setText(f"失败：{last_f.get('name', '')}")
            self.bar.setVisible(False)
            self.cancel_btn.setText("✕ 清空")

        if self._expanded:
            self._rebuild_detail_rows()
        self._sync_dock_height()
        self.raise_()
        self.show()

    def reposition(self):
        if self.parentWidget():
            pr = self.parentWidget().rect()
            self.move(pr.width() - self.width() - 22, pr.height() - self.height() - 62)


class ToastOverlay(QLabel):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(
            "background-color: rgba(24, 29, 41, 240); color: #eef2f6; "
            "border: 1px solid rgba(197, 240, 34, 0.55); border-radius: 12px; "
            "padding: 10px 20px; font-size: 13px; font-weight: 600;"
        )
        self.setHidden(True)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)

    def show_toast(self, text, ms=3000):
        self.setText(text)
        self.adjustSize()
        if self.parentWidget():
            pr = self.parentWidget().rect()
            self.move(pr.center().x() - self.width() // 2, pr.height() - self.height() - 28)
        self.raise_()
        self.show()
        self.timer.start(ms)
