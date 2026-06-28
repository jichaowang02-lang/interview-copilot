"""桌面置顶半透明悬浮窗（PyQt6）。

特性：
- 置顶、无边框、半透明、可拖动、可调大小（右下角）、记住大小、启动落主屏
- 顶部：状态 + 历史导航(◀ 序号 ▶) + 关闭
- 实时听写（🎤 边说边出字）
- 双答案：⚡通用速答（不带简历，先读）+ 📋结合简历（带背景），两路同时流式
- 历史回看：每问存一条（含两路答案）

跨线程安全：后台线程一律通过 pyqtSignal 通知 UI。
"""
import json
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTextEdit, QPushButton,
    QApplication, QSizeGrip,
)

_POS_FILE = Path(__file__).parent / ".window_pos.json"


def _flat_btn(text, size=22, fontpx=14):
    b = QPushButton(text)
    b.setFixedSize(size, size)
    b.setStyleSheet(
        "QPushButton{color:#cfd6e4;border:none;background:transparent;font-size:%dpx;}"
        "QPushButton:hover{color:#fff;}"
        "QPushButton:disabled{color:#555;}" % fontpx
    )
    return b


class OverlayWindow(QWidget):
    sig_status = pyqtSignal(str)
    sig_live = pyqtSignal(str)             # 实时听写
    sig_question = pyqtSignal(str)         # 新问题：新建历史条目
    sig_question_update = pyqtSignal(str)  # 续接：更新当前条目
    sig_answer_start = pyqtSignal()        # 清空两路答案，准备重答
    sig_fast_chunk = pyqtSignal(str)       # ⚡通用速答 流式片段
    sig_full_chunk = pyqtSignal(str)       # 📋结合简历 流式片段
    sig_toggle_visibility = pyqtSignal()
    sig_prev = pyqtSignal()
    sig_next = pyqtSignal()
    sig_freeze = pyqtSignal()    # 按住：定格当前，不跳新问题
    sig_unfreeze = pyqtSignal()  # 松手：跳回最新

    def __init__(self, overlay_cfg: dict):
        super().__init__()
        self._ready = False
        self._drag_pos = None
        self.history = []      # [{"q":str, "fast":str, "full":str}]
        self.view_idx = -1
        self.frozen = False    # 定格：True 时新问题只入历史、不抢当前显示
        fs = overlay_cfg.get("font_size", 15)

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowOpacity(overlay_cfg.get("opacity", 0.92))
        self.resize(overlay_cfg.get("width", 470), overlay_cfg.get("height", 430))
        self.setMinimumSize(300, 240)

        root = QWidget(self)
        root.setObjectName("root")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(root)

        lay = QVBoxLayout(root)
        lay.setContentsMargins(14, 10, 14, 12)
        lay.setSpacing(6)

        # 顶部行
        top = QHBoxLayout()
        self.status = QLabel("● 准备中…")
        self.status.setStyleSheet("color:#7fd1ff; font-weight:600;")
        self.btn_prev = _flat_btn("◀")
        self.counter = QLabel("0/0")
        self.counter.setStyleSheet("color:#9aa4b6; font-size:12px;")
        self.btn_next = _flat_btn("▶")
        close_btn = _flat_btn("✕")
        self.btn_prev.clicked.connect(self.sig_prev.emit)
        self.btn_next.clicked.connect(self.sig_next.emit)
        close_btn.clicked.connect(self.close)
        top.addWidget(self.status)
        top.addStretch(1)
        top.addWidget(self.btn_prev)
        top.addWidget(self.counter)
        top.addWidget(self.btn_next)
        top.addSpacing(4)
        top.addWidget(close_btn)
        lay.addLayout(top)

        # 问题
        self.q_label = QLabel("（等待面试官提问…）")
        self.q_label.setWordWrap(True)
        self.q_label.setFont(QFont("Microsoft YaHei", fs - 1, QFont.Weight.Bold))
        self.q_label.setStyleSheet("color:#ffd47f;")
        lay.addWidget(self.q_label)

        # ⚡ 通用速答（先读这个）
        cap1 = QLabel("⚡ 通用速答")
        cap1.setStyleSheet("color:#8fe3a0; font-size:12px; font-weight:600;")
        lay.addWidget(cap1)
        self.answer_fast = self._make_answer(fs)
        lay.addWidget(self.answer_fast, 1)

        # 📋 结合你的背景
        cap2 = QLabel("📋 结合你的背景")
        cap2.setStyleSheet("color:#9ac4ff; font-size:12px; font-weight:600;")
        lay.addWidget(cap2)
        self.answer_full = self._make_answer(fs)
        lay.addWidget(self.answer_full, 1)

        # 右下角缩放手柄
        grip_row = QHBoxLayout()
        grip_row.setContentsMargins(0, 0, 0, 0)
        grip_row.addStretch(1)
        self._grip = QSizeGrip(root)
        self._grip.setFixedSize(16, 16)
        grip_row.addWidget(self._grip, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
        lay.addLayout(grip_row)

        root.setStyleSheet(
            "#root{background:rgba(20,22,28,235); border:1px solid rgba(120,140,180,90);"
            "border-radius:12px;}"
        )

        self.sig_status.connect(self.status.setText)
        self.sig_live.connect(self._on_live)
        self.sig_question.connect(self._on_question)
        self.sig_question_update.connect(self._on_question_update)
        self.sig_answer_start.connect(self._on_answer_start)
        self.sig_fast_chunk.connect(lambda t: self._on_chunk("fast", t))
        self.sig_full_chunk.connect(lambda t: self._on_chunk("full", t))
        self.sig_toggle_visibility.connect(self._on_toggle)
        self.sig_prev.connect(lambda: self._navigate(-1))
        self.sig_next.connect(lambda: self._navigate(+1))
        self.sig_freeze.connect(self._on_freeze)
        self.sig_unfreeze.connect(self._on_unfreeze)

        self._update_nav()
        self._place_window()
        self._ready = True

    def _make_answer(self, fs):
        a = QTextEdit()
        a.setReadOnly(True)
        a.setFont(QFont("Microsoft YaHei", fs))
        a.setStyleSheet("QTextEdit{color:#f2f2f2;background:transparent;border:none;}")
        return a

    # ---------- 定位/尺寸 ----------
    def _place_window(self):
        if _POS_FILE.exists():
            try:
                d = json.loads(_POS_FILE.read_text(encoding="utf-8"))
                self.resize(max(300, int(d["w"])), max(240, int(d["h"])))
            except Exception:
                pass
        self._move_to_primary()

    def _move_to_primary(self):
        ag = QApplication.primaryScreen().availableGeometry()
        x = max(ag.x() + 10, min(ag.x() + 40, ag.x() + ag.width() - self.width() - 10))
        y = max(ag.y() + 10, min(ag.y() + 40, ag.y() + ag.height() - self.height() - 10))
        self.move(x, y)

    def show_and_raise(self):
        self._move_to_primary()
        self.show()
        self.raise_()
        self.activateWindow()

    def _save_geom(self):
        try:
            g = self.geometry()
            _POS_FILE.write_text(
                json.dumps({"x": g.x(), "y": g.y(), "w": g.width(), "h": g.height()}),
                encoding="utf-8",
            )
        except Exception:
            pass

    # ---------- 工具 ----------
    @property
    def _viewing_latest(self) -> bool:
        return self.view_idx == len(self.history) - 1

    def _update_nav(self):
        n = len(self.history)
        cur = self.view_idx + 1 if n else 0
        prefix = "🔒 " if self.frozen else ""
        self.counter.setText(f"{prefix}{cur}/{n}")
        self.btn_prev.setEnabled(self.view_idx > 0)
        self.btn_next.setEnabled(0 <= self.view_idx < n - 1)

    def _render_current(self):
        if 0 <= self.view_idx < len(self.history):
            item = self.history[self.view_idx]
            self.q_label.setText("Q: " + item["q"])
            self.answer_fast.setPlainText(item["fast"])
            self.answer_full.setPlainText(item["full"])
        self._update_nav()

    # ---------- 槽 ----------
    def _on_live(self, text: str):
        if self.frozen:
            return  # 定格时不被实时听写打扰
        self.q_label.setText("🎤 " + text)

    def _on_question(self, text: str):
        self.history.append({"q": text, "fast": "", "full": ""})
        if self.frozen:
            self._update_nav()  # 只更新计数（新问题在后台攒着），不抢当前显示
            return
        self.view_idx = len(self.history) - 1
        self.q_label.setText("Q: " + text)
        self.answer_fast.clear()
        self.answer_full.clear()
        self._update_nav()

    def _on_freeze(self):
        self.frozen = True
        self._update_nav()

    def _on_unfreeze(self):
        self.frozen = False
        if self.history:
            self.view_idx = len(self.history) - 1  # 跳回最新
            self._render_current()
        else:
            self._update_nav()

    def _on_question_update(self, text: str):
        if not self.history:
            self._on_question(text)
            return
        self.history[-1]["q"] = text
        self.history[-1]["fast"] = ""
        self.history[-1]["full"] = ""
        if self._viewing_latest:
            self.q_label.setText("Q: " + text)
            self.answer_fast.clear()
            self.answer_full.clear()
        self._update_nav()

    def _on_answer_start(self):
        if self.history and self._viewing_latest:
            self.answer_fast.clear()
            self.answer_full.clear()

    def _on_chunk(self, key: str, text: str):
        if not self.history:
            return
        self.history[-1][key] += text
        if self._viewing_latest:
            box = self.answer_fast if key == "fast" else self.answer_full
            cur = box.textCursor()
            cur.movePosition(cur.MoveOperation.End)
            cur.insertText(text)
            box.setTextCursor(cur)
            box.ensureCursorVisible()

    def _navigate(self, step: int):
        if not self.history:
            return
        new_idx = self.view_idx + step
        if 0 <= new_idx < len(self.history):
            self.view_idx = new_idx
            self._render_current()

    def _on_toggle(self):
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()

    # ---------- 拖动 / 缩放 ----------
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag_pos and e.buttons() & Qt.MouseButton.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, e):
        self._drag_pos = None
        self._save_geom()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._ready:
            self._save_geom()

    def closeEvent(self, e):
        # 点 ❌ / 关闭窗口 = 彻底退出整个程序（停止抓音频、不再烧 token）
        app = QApplication.instance()
        if app:
            app.quit()
        super().closeEvent(e)
