# -*- coding: utf-8 -*-
"""Mod Performance Audit & One-Click Optimization Dialog for ZenMod Hub."""
import os
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QCheckBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QProgressBar,
    QMessageBox,
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor

from widgets import enable_dark_titlebar
import mod_optimizer as opt


class _OptWorker(QThread):
    progress = pyqtSignal(int, int, str)
    finished_all = pyqtSignal(int, int, float, str)

    def __init__(self, reports, mods_library, downscale_8k, xxmi_root):
        super().__init__()
        self.reports = reports
        self.mods_library = mods_library
        self.downscale_8k = downscale_8k
        self.xxmi_root = xxmi_root

    def run(self):
        tot_ok = tot_fail = 0
        tot_saved = 0.0
        last_msg = ""
        n_mods = len(self.reports)
        for idx, rep in enumerate(self.reports):
            def _cb(done, total, text, m_idx=idx):
                pct_base = int(m_idx * 100 / max(1, n_mods))
                pct_step = int((done / max(1, total)) * (100 / max(1, n_mods)))
                self.progress.emit(min(99, pct_base + pct_step), 100, text)
            ok, fail, saved, msg = opt.optimize_mod_report(
                rep, self.mods_library, downscale_8k=self.downscale_8k,
                xxmi_root=self.xxmi_root, progress_cb=_cb,
            )
            tot_ok += ok
            tot_fail += fail
            tot_saved += saved
            last_msg = msg
        self.progress.emit(100, 100, "优化完成")
        self.finished_all.emit(tot_ok, tot_fail, tot_saved, last_msg)


class ModOptimizerDialog(QDialog):
    optimization_done = pyqtSignal()

    def __init__(self, local_mods, mods_library, xxmi_root="", parent=None):
        super().__init__(parent)
        self.local_mods = local_mods
        self.mods_library = mods_library
        self.xxmi_root = xxmi_root
        self.reports = []
        self._worker = None

        self.setWindowTitle("⚡ Mod 性能体检与一键优化")
        self.resize(860, 560)
        self.setMinimumSize(680, 440)
        enable_dark_titlebar(self)
        self.setStyleSheet("""
            QDialog { background-color: #141720; color: #eef2f6; }
            QTableWidget {
                background-color: #0e1015; alternate-background-color: #131620;
                border: 1px solid #262d3d; border-radius: 8px;
                gridline-color: #1f2535; color: #dce3ee; font-size: 12px;
            }
            QHeaderView::section {
                background-color: #1a1f2e; color: #a7b4cc; border: none;
                border-bottom: 1px solid #262d3d; padding: 7px 8px; font-weight: bold;
            }
            QPushButton {
                background-color: #22293a; color: #eef2f6; border: 1px solid #323c54;
                border-radius: 6px; padding: 6px 14px; font-size: 13px;
            }
            QPushButton:hover { background-color: #2c354b; border-color: #4b5a7d; }
            QPushButton:disabled { opacity: 0.45; color: #6e788d; }
            QPushButton#PrimaryBtn { background-color: #c5f022; color: #111318; border: none; font-weight: bold; }
            QPushButton#PrimaryBtn:hover { background-color: #d6fb4c; }
            QProgressBar {
                background-color: #0e1015; border: 1px solid #2a3142; border-radius: 6px;
                height: 16px; text-align: center; color: #eef2f6; font-size: 11px;
            }
            QProgressBar::chunk { background-color: #c5f022; border-radius: 5px; }
        """)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        top = QHBoxLayout()
        self.summary_lbl = QLabel("正在扫描本地 Mod 贴图与着色器...")
        self.summary_lbl.setStyleSheet("font-size: 13px; color: #eef2f6;")
        top.addWidget(self.summary_lbl, 1)

        self.only_enabled_cb = QCheckBox("仅显示已启用")
        self.only_enabled_cb.setChecked(True)
        self.only_enabled_cb.stateChanged.connect(self._render_table)
        top.addWidget(self.only_enabled_cb)

        self.downscale_8k_cb = QCheckBox("8K 贴图降至 4K")
        self.downscale_8k_cb.setChecked(True)
        top.addWidget(self.downscale_8k_cb)

        rescan_btn = QPushButton("↻ 重新体检")
        rescan_btn.clicked.connect(self._run_audit)
        top.addWidget(rescan_btn)
        lay.addLayout(top)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["选择", "Mod 名称", "状态", "资源体积", "检测到的问题", "操作"])
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        lay.addWidget(self.table, 1)

        self.prog_bar = QProgressBar()
        self.prog_bar.setVisible(False)
        lay.addWidget(self.prog_bar)

        self.status_lbl = QLabel("支持 DX11 显卡加速与 CPU 自动兜底，优化前自动备份原文件")
        self.status_lbl.setStyleSheet("font-size: 12px; color: #8a95ad;")
        lay.addWidget(self.status_lbl)

        ftr = QHBoxLayout()
        sel_all_btn = QPushButton("全选待优化项")
        sel_all_btn.clicked.connect(lambda: self._toggle_checks(True))
        ftr.addWidget(sel_all_btn)

        clr_btn = QPushButton("取消全选")
        clr_btn.clicked.connect(lambda: self._toggle_checks(False))
        ftr.addWidget(clr_btn)

        ftr.addStretch(1)
        self.run_btn = QPushButton("⚡ 一键优化选中项")
        self.run_btn.setObjectName("PrimaryBtn")
        self.run_btn.clicked.connect(self._start_optimize)
        ftr.addWidget(self.run_btn)

        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        ftr.addWidget(close_btn)
        lay.addLayout(ftr)

        self._run_audit()

    def _run_audit(self):
        self.reports = [opt.audit_single_mod(m, self.mods_library) for m in self.local_mods]
        self._render_table()

    def _has_issues(self, rep):
        return bool(rep["oversized_dds"] or rep["uncompressed_dds"] or rep["nomip_dds"] or rep["hlsl_stalls"])

    def _render_table(self):
        only_en = self.only_enabled_cb.isChecked()
        shown = [r for r in self.reports if (not only_en or r["mod_info"].get("enabled"))]
        # Put mods with issues first
        shown.sort(key=lambda r: (not self._has_issues(r), not r["mod_info"].get("enabled"), -r["dds_mb"]))

        issue_mods = sum(1 for r in shown if self._has_issues(r))
        est_save = sum(r["est_save_mb"] for r in shown)
        tc_ok = bool(opt.find_texconv())
        tc_hint = "texconv 就绪" if tc_ok else "⚠ 未检测到 bin/texconv.exe"
        self.summary_lbl.setText(
            f"共体检 <b>{len(shown)}</b> 个 Mod · <b>{issue_mods}</b> 个可优化 · "
            f"预计可省显存约 <b>{est_save:.0f} MB</b> <span style='color:#8a95ad;'>({tc_hint})</span>"
        )

        self.table.setRowCount(0)
        for rep in shown:
            m = rep["mod_info"]
            has_iss = self._has_issues(rep)
            row = self.table.rowCount()
            self.table.insertRow(row)

            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            chk.setCheckState(Qt.CheckState.Checked if has_iss else Qt.CheckState.Unchecked)
            chk.setData(Qt.ItemDataRole.UserRole, rep)
            self.table.setItem(row, 0, chk)

            it_name = QTableWidgetItem(m["mod_name"])
            it_name.setToolTip(m["mod_name"])
            self.table.setItem(row, 1, it_name)

            st_txt = "已启用" if m.get("enabled") else "未启用"
            it_st = QTableWidgetItem(st_txt)
            it_st.setForeground(QColor("#c5f022" if m.get("enabled") else "#7d889e"))
            self.table.setItem(row, 2, it_st)

            tot_mb = rep["dds_mb"] + rep["buf_mb"]
            self.table.setItem(row, 3, QTableWidgetItem(f"{tot_mb:.1f} MB"))

            parts = []
            if rep["oversized_dds"]:
                parts.append(f"🔴 {len(rep['oversized_dds'])}张8K贴图")
            if rep["uncompressed_dds"]:
                parts.append(f"🟠 {len(rep['uncompressed_dds'])}张未压缩RGBA")
            if rep["nomip_dds"]:
                parts.append(f"🟡 {len(rep['nomip_dds'])}张缺Mipmap")
            if rep["hlsl_stalls"]:
                parts.append(f"🔴 {len(rep['hlsl_stalls'])}处着色器1×1空转")
            iss_txt = " · ".join(parts) if parts else "✓ 健康（无需优化）"
            it_iss = QTableWidgetItem(iss_txt)
            it_iss.setForeground(QColor("#ffb86c" if has_iss else "#6ee7b7"))
            self.table.setItem(row, 4, it_iss)

            if rep["has_backup"]:
                rb = QPushButton("↺ 还原备份")
                rb.setStyleSheet("padding: 4px 8px; font-size: 12px;")
                rb.clicked.connect(lambda _, mod_i=m: self._restore_one(mod_i))
                self.table.setCellWidget(row, 5, rb)
            else:
                self.table.setItem(row, 5, QTableWidgetItem("—"))
            self.table.setRowHeight(row, 34)

    def _toggle_checks(self, checked):
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            rep = it.data(Qt.ItemDataRole.UserRole)
            if checked and not self._has_issues(rep):
                it.setCheckState(Qt.CheckState.Unchecked)
            else:
                it.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)

    def _restore_one(self, mod_info):
        cnt = opt.restore_mod_backup(mod_info, self.mods_library)
        QMessageBox.information(self, "已还原备份", f"已还原「{mod_info['mod_name']}」共 {cnt} 个原文件。")
        self._run_audit()
        self.optimization_done.emit()

    def _start_optimize(self):
        selected = []
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if it.checkState() == Qt.CheckState.Checked:
                rep = it.data(Qt.ItemDataRole.UserRole)
                if self._has_issues(rep):
                    selected.append(rep)
        if not selected:
            QMessageBox.information(self, "无需优化", "请先勾选至少一个存在可优化项的 Mod。")
            return
        self.run_btn.setEnabled(False)
        self.prog_bar.setVisible(True)
        self.prog_bar.setValue(0)
        self._worker = _OptWorker(selected, self.mods_library, self.downscale_8k_cb.isChecked(), self.xxmi_root)
        self._worker.progress.connect(self._on_prog)
        self._worker.finished_all.connect(self._on_done)
        self._worker.start()

    def _on_prog(self, val, mx, text):
        self.prog_bar.setMaximum(mx)
        self.prog_bar.setValue(val)
        self.status_lbl.setText(f"正在优化：{text}")

    def _on_done(self, ok, fail, saved_mb, msg):
        self.run_btn.setEnabled(True)
        self.prog_bar.setVisible(False)
        self.status_lbl.setText(f"✓ {msg}，净省显存 {saved_mb:.1f} MB（进游戏按 F10 生效）")
        self._run_audit()
        self.optimization_done.emit()
        QMessageBox.information(
            self, "优化完成",
            f"本次共优化 {ok} 项（失败 {fail} 项），净省显存 {saved_mb:.1f} MB。\n"
            f"原文件已自动备份，可随时在列表中点击「还原备份」。\n进游戏按 F10 热重载即可生效！"
        )
