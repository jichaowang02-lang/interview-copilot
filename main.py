"""程序入口：启动悬浮窗 + 后台流水线 + 全局快捷键。

单实例：用本地端口 49231 既做锁又做 IPC——已在运行时，再点一次快捷方式
会通知正在跑的实例把悬浮窗拉回主屏最前，而不是开第二个或弹个死提示。

默认快捷键（config.json 可改）：
    Ctrl+Alt+H        显示/隐藏悬浮窗
    Ctrl+Alt+←/→      回看上一条/下一条答案

退出：点悬浮窗右上角 ✕，或在终端按 Ctrl+C。
"""
import sys
import signal

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QTimer
from PyQt6.QtNetwork import QTcpServer, QTcpSocket, QHostAddress

from config import load_config
from overlay import OverlayWindow
from pipeline import Pipeline
from hotkeys import HotkeyManager

_LOCK_PORT = 49231


def main():
    cfg = load_config()
    app = QApplication(sys.argv)

    # 单实例锁 + 召回：监听本地端口。监听失败=已有实例在跑，
    # 这时连上去发一声，让正在跑的那个把窗口拉到前台，自己安静退出。
    server = QTcpServer()
    if not server.listen(QHostAddress("127.0.0.1"), _LOCK_PORT):
        sock = QTcpSocket()
        sock.connectToHost(QHostAddress("127.0.0.1"), _LOCK_PORT)
        if sock.waitForConnected(800):
            sock.write(b"show")
            sock.waitForBytesWritten(800)
            sock.disconnectFromHost()
        return 0

    overlay = OverlayWindow(cfg["overlay"])

    def _on_reopen():
        # 有第二个实例来敲门 -> 把窗口拉回主屏最前
        while server.hasPendingConnections():
            server.nextPendingConnection().close()
        overlay.show_and_raise()
    server.newConnection.connect(_on_reopen)
    app._singleton_server = server  # 保持引用

    overlay.show()
    overlay.raise_()

    # 全局快捷键 -> Qt 信号（回调在别的线程，只能 emit 信号）
    hk_cfg = cfg.get("hotkeys", {})
    hotkeys = HotkeyManager({
        hk_cfg.get("toggle_overlay", ""): overlay.sig_toggle_visibility.emit,
        hk_cfg.get("prev_answer", ""): overlay.sig_prev.emit,
        hk_cfg.get("next_answer", ""): overlay.sig_next.emit,
    })
    if hotkeys.start():
        tip = hk_cfg.get("toggle_overlay", "")
        overlay.sig_status.emit(f"● 快捷键已启用（{tip} 显隐）")
    # 按住 = 定格当前答案（后台继续听新问题），松手 = 跳回最新
    hotkeys.add_hold(hk_cfg.get("freeze_hold", ""),
                     overlay.sig_freeze.emit, overlay.sig_unfreeze.emit)

    try:
        pipeline = Pipeline(cfg, overlay)
    except Exception as e:
        overlay.sig_status.emit("● 启动失败")
        overlay.sig_question.emit("启动失败，请看下方")
        overlay.sig_answer_chunk.emit(str(e))
        return app.exec()

    pipeline.start()

    # 让 Ctrl+C 能正常退出（Qt 默认会吞掉信号）
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    timer = QTimer()
    timer.start(200)
    timer.timeout.connect(lambda: None)

    def _cleanup():
        pipeline.stop()
        hotkeys.stop()

    app.aboutToQuit.connect(_cleanup)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
