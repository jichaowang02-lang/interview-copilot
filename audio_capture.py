"""抓取「系统播放声」（对方在说什么），而不是麦克风。

原理：Windows WASAPI loopback —— 把默认扬声器的输出当成一个输入设备录下来。
PyAudioWPatch 在标准 PyAudio 基础上加了 loopback 支持。

对外提供 AudioCapture：在后台线程持续录音，重采样成 16kHz 单声道 float32，
通过回调把每一小帧（约 100ms）交给上层。
"""
import threading
import numpy as np

try:
    import pyaudiowpatch as pyaudio
except ImportError as e:  # 友好报错
    raise ImportError(
        "缺少 PyAudioWPatch。请先安装：pip install PyAudioWPatch\n"
        "（注意是 PyAudioWPatch，不是普通的 pyaudio，后者抓不到系统声音）"
    ) from e


class AudioCapture:
    def __init__(self, target_rate: int = 16000, frame_ms: int = 100, on_frame=None):
        self.target_rate = target_rate
        self.frame_ms = frame_ms
        self.on_frame = on_frame  # 回调：on_frame(np.float32 mono @ target_rate)

        self._pa = pyaudio.PyAudio()
        self._stream = None
        self._thread = None
        self._running = False

        self._device = self._pick_loopback_device()
        self._src_rate = int(self._device["defaultSampleRate"])
        self._channels = int(self._device["maxInputChannels"])
        # 每次从设备读取的帧数（按源采样率算）
        self._frames_per_read = max(1, int(self._src_rate * self.frame_ms / 1000))

    # ---------- 设备选择 ----------
    def _pick_loopback_device(self) -> dict:
        """找到「默认扬声器」对应的 loopback 录音设备。"""
        try:
            wasapi = self._pa.get_host_api_info_by_type(pyaudio.paWASAPI)
        except OSError as e:
            raise RuntimeError("当前系统不支持 WASAPI，无法抓系统声音。") from e

        default_speaker = self._pa.get_device_info_by_index(
            wasapi["defaultOutputDevice"]
        )

        # 优先：和默认扬声器同名的 loopback 设备
        for i in range(self._pa.get_device_count()):
            info = self._pa.get_device_info_by_index(i)
            if info.get("isLoopbackDevice", False) and default_speaker["name"] in info["name"]:
                return info

        # 兜底：任意一个 loopback 设备
        for i in range(self._pa.get_device_count()):
            info = self._pa.get_device_info_by_index(i)
            if info.get("isLoopbackDevice", False):
                return info

        raise RuntimeError(
            "没找到 loopback 录音设备。请确认正在用 Windows，且系统有正在输出声音的扬声器。"
        )

    @property
    def device_name(self) -> str:
        return self._device["name"]

    # ---------- 录音循环 ----------
    def start(self):
        if self._running:
            return
        self._stream = self._pa.open(
            format=pyaudio.paInt16,
            channels=self._channels,
            rate=self._src_rate,
            frames_per_buffer=self._frames_per_read,
            input=True,
            input_device_index=self._device["index"],
        )
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        while self._running:
            try:
                raw = self._stream.read(self._frames_per_read, exception_on_overflow=False)
            except Exception:
                continue
            mono16k = self._to_mono_16k(raw)
            if self.on_frame and mono16k.size:
                self.on_frame(mono16k)

    def _to_mono_16k(self, raw: bytes) -> np.ndarray:
        audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if self._channels > 1:
            audio = audio.reshape(-1, self._channels).mean(axis=1)  # 立体声 -> 单声道
        if self._src_rate != self.target_rate:
            audio = self._resample(audio, self._src_rate, self.target_rate)
        return audio

    @staticmethod
    def _resample(x: np.ndarray, src: int, dst: int) -> np.ndarray:
        """线性插值重采样，无需 scipy。对语音质量足够。"""
        if x.size == 0:
            return x
        n_dst = int(round(x.size * dst / src))
        if n_dst <= 0:
            return np.zeros(0, dtype=np.float32)
        idx = np.linspace(0, x.size - 1, n_dst)
        return np.interp(idx, np.arange(x.size), x).astype(np.float32)

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=1.0)
        if self._stream:
            self._stream.stop_stream()
            self._stream.close()
            self._stream = None
        self._pa.terminate()


if __name__ == "__main__":
    # 自测：打印识别到的设备，并实时显示音量条
    import time

    def show(frame):
        rms = float(np.sqrt(np.mean(frame ** 2)))
        bar = "#" * int(rms * 200)
        print(f"\r音量 {rms:.4f} |{bar:<40}", end="")

    cap = AudioCapture(on_frame=show)
    print("录音设备:", cap.device_name)
    print("放点声音试试（按 Ctrl+C 停止）...")
    cap.start()
    try:
        while True:
            time.sleep(0.1)
    except KeyboardInterrupt:
        cap.stop()
        print("\n已停止")
