"""把各模块串起来：抓声音 -> 转文字 -> 双路答题 -> 推给悬浮窗。

- 不判断问句，识别到的内容全部作答。
- 续接合并：merge_window 秒内的多个转录片段算同一句，问题被续接时正在进行的
  作答会中断（靠 gen 代次），改答更完整的版本。
- 双路答题：每个问题同时发两路——⚡通用速答（不带简历，先读）+ 📋结合简历（带背景）。
- 启动预热：开一条空跑预热连接/缓存，让第一题也快。

所有 UI 更新通过 overlay 的 pyqtSignal 发出。
"""
import queue
import threading
import time

from audio_capture import AudioCapture
from transcriber import Transcriber
from llm import LLMClient
from context_loader import build_context


class Pipeline:
    def __init__(self, cfg: dict, overlay):
        self.cfg = cfg
        self.overlay = overlay
        self.merge_window = cfg["detector"].get("merge_window_sec", 4.0)
        self.context = build_context(cfg)
        self.fast_context = cfg["llm"].get("fast_context", "")  # 通用速答用的精简背景

        self.audio_queue = queue.Queue(maxsize=200)
        self._running = False

        # 当前"问题轮"的累积状态
        self._lock = threading.Lock()
        self._buf = ""
        self._buf_t = 0.0
        self._turn_shown = False
        self._gen = 0

        self.capture = AudioCapture(
            target_rate=cfg["audio"]["sample_rate"],
            on_frame=self._on_frame,
        )
        self.transcriber = Transcriber(
            cfg["asr"], cfg["audio"],
            on_text=self._on_text, on_partial=self._on_partial,
        )
        self.llm = LLMClient(cfg["llm"])       # 📋结合简历 这路
        # ⚡通用 这路：独立连接池（避免抢连接）+ 可选独立 key（fast_api_key，分摊限流）
        fast_cfg = dict(cfg["llm"])
        if fast_cfg.get("fast_api_key"):
            fast_cfg["api_key"] = fast_cfg["fast_api_key"]
        self.llm_fast = LLMClient(fast_cfg)

    # ---------- 录音回调 ----------
    def _on_frame(self, frame):
        try:
            self.audio_queue.put_nowait(frame)
        except queue.Full:
            pass

    # ---------- 流式部分转写（仅显示）----------
    def _on_partial(self, text: str):
        now = time.monotonic()
        with self._lock:
            if self._buf and (now - self._buf_t) <= self.merge_window:
                disp = self._buf + text
            else:
                disp = text
        self.overlay.sig_live.emit(disp)

    # ---------- 转录到一个片段：累积 + 触发双路答题 ----------
    def _on_text(self, text: str):
        now = time.monotonic()
        with self._lock:
            if self._buf and (now - self._buf_t) <= self.merge_window:
                self._buf += text
            else:
                self._buf = text
                self._turn_shown = False
            self._buf_t = now
            turn = self._buf
            self._gen += 1
            gen = self._gen
            first = not self._turn_shown
            self._turn_shown = True

        if first:
            self.overlay.sig_question.emit(turn)
        else:
            self.overlay.sig_question_update.emit(turn)
        self.overlay.sig_status.emit(f"● 听到：{turn[-16:]}…")
        self.overlay.sig_answer_start.emit()

        # 两路答（各用独立连接）：⚡通用（精简背景、第一人称，立即发，先给你读）
        # + 📋结合简历（完整背景，错开 0.2s 发，避免和通用挤在一起触发限流）
        threading.Thread(target=self._stream, daemon=True, args=(
            self.llm_fast, gen, turn, self.fast_context, self.llm_fast.fast_system_prompt,
            self.overlay.sig_fast_chunk, 0.0)).start()
        threading.Thread(target=self._stream, daemon=True, args=(
            self.llm, gen, turn, self.context, self.llm.system_prompt,
            self.overlay.sig_full_chunk, 0.2)).start()

    def _stream(self, llm, gen, question, context, system_prompt, sig, delay=0.0):
        if delay:
            time.sleep(delay)
        if gen != self._gen:
            return
        try:
            for chunk in llm.stream_answer(question, context, system_prompt):
                if gen != self._gen:
                    return  # 被续接/新问题取代，停止旧答案
                sig.emit(chunk)
        except Exception as e:
            sig.emit(f"\n[出错] {e}")

    # ---------- 线程 ----------
    def start(self):
        self._running = True
        self.overlay.sig_status.emit(f"● 监听中：{self.capture.device_name[:24]}")
        threading.Thread(target=self._transcribe_loop, daemon=True).start()
        threading.Thread(target=self._warmup, daemon=True).start()
        self.capture.start()

    def _warmup(self):
        # 空跑一次，预热网络连接/上下文缓存，让第一题也快
        try:
            list(self.llm.stream_answer("你好", self.context))        # 预热简历路连接
            list(self.llm_fast.stream_answer("你好", self.fast_context))  # 预热通用路连接
        except Exception:
            pass

    def _transcribe_loop(self):
        while self._running:
            try:
                frame = self.audio_queue.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                self.transcriber.feed(frame)
            except Exception as e:
                self.overlay.sig_status.emit(f"● 转录出错：{e}")

    def stop(self):
        self._running = False
        try:
            self.capture.stop()
        except Exception:
            pass
