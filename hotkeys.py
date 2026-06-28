"""全局快捷键：会议进行中不用切窗口，按组合键就能显隐悬浮窗、翻看历史答案。

用 keyboard 库注册系统级热键（即使焦点在会议软件里也生效）。
回调跑在 keyboard 自己的线程里，所以回调里只做「emit Qt 信号」，
真正的 UI 操作交回 UI 线程（见 overlay 的信号槽）。

如果 keyboard 不可用（没装/无权限），优雅降级：热键失效但程序照常跑。
"""
try:
    import keyboard
    _HAS_KEYBOARD = True
except Exception:
    _HAS_KEYBOARD = False


class HotkeyManager:
    def __init__(self, bindings: dict):
        """bindings: {热键字符串: 无参回调}，如 {'ctrl+alt+h': fn}"""
        self.bindings = bindings
        self.available = _HAS_KEYBOARD
        self._registered = []

    def start(self) -> bool:
        if not self.available:
            return False
        for hk, cb in self.bindings.items():
            if not hk:
                continue
            try:
                keyboard.add_hotkey(hk, cb)
                self._registered.append(hk)
            except Exception:
                pass
        return bool(self._registered)

    def add_hold(self, key, on_down, on_up) -> bool:
        """注册一个『按住/松手』键：按下触发 on_down，松开触发 on_up。
        按住时系统会重复触发按下事件，on_down 需做成幂等（重复调用无副作用）。"""
        if not self.available or not key:
            return False
        try:
            keyboard.on_press_key(key, lambda e: on_down())
            keyboard.on_release_key(key, lambda e: on_up())
            self._registered.append(key)
            return True
        except Exception:
            return False

    def stop(self):
        if not self.available:
            return
        try:
            keyboard.unhook_all()  # 同时清掉 add_hotkey 和 on_press/on_release 钩子
        except Exception:
            pass
        self._registered.clear()
