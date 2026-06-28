"""本地语音转文字：基于 faster-whisper，支持「边说边出字」的流式显示。

策略：
- 说话过程中，每隔 partial_interval 秒把「当前已说的部分」转一次，回调 on_partial，
  用于悬浮窗实时显示（边说边出字），不触发答题。
- 检测到停顿（silence_duration）后，把整句转一次，回调 on_text，触发答题。

这样体感上「问题边说边出现」，停顿后答案很快开始（输出本身也是流式逐字）。
on_partial 只为显示，可能不如最终结果准；on_text 是最终结果。
"""
import numpy as np

from faster_whisper import WhisperModel


class Transcriber:
    def __init__(self, asr_cfg: dict, audio_cfg: dict, on_text=None, on_partial=None):
        self.rate = audio_cfg["sample_rate"]
        self.silence_threshold = audio_cfg["silence_threshold"]
        self.silence_duration = audio_cfg["silence_duration_sec"]
        self.min_speech = audio_cfg["min_speech_sec"]
        self.max_segment = audio_cfg["max_segment_sec"]
        self.language = asr_cfg.get("language") or None
        # 流式部分转写间隔（秒）；<=0 关闭流式显示
        self.partial_interval = asr_cfg.get("partial_interval_sec", 1.2)
        self.on_text = on_text          # 回调：on_text(str)   最终结果，触发答题
        self.on_partial = on_partial    # 回调：on_partial(str) 实时显示，不答题

        device = asr_cfg.get("device", "auto")
        self.model = WhisperModel(
            asr_cfg["model_size"],
            device=device,
            compute_type=asr_cfg.get("compute_type", "int8"),
            cpu_threads=asr_cfg.get("cpu_threads", 0),  # 0=自动；多核机器调大可加速
        )

        self._buf = []            # 当前句子累积的音频帧
        self._silence_run = 0.0   # 连续静音时长（秒）
        self._has_speech = False  # 当前缓冲区里是否出现过有效说话
        self._since_partial = 0.0 # 距上次部分转写累积的语音时长

    def feed(self, frame: np.ndarray):
        """喂入一帧（16kHz 单声道 float32）。内部决定何时部分转写/最终转写。"""
        frame_sec = frame.size / self.rate
        rms = float(np.sqrt(np.mean(frame ** 2))) if frame.size else 0.0
        is_speech = rms >= self.silence_threshold

        if is_speech:
            self._buf.append(frame)
            self._has_speech = True
            self._silence_run = 0.0
            self._since_partial += frame_sec
        else:
            # 静音：只有当前已经有语音了才累积（避免句首一长串静音）
            if self._has_speech:
                self._buf.append(frame)
                self._silence_run += frame_sec

        buffered_sec = sum(f.size for f in self._buf) / self.rate

        # 说话中、还没到停顿，且攒够了间隔 -> 出一次「部分转写」用于实时显示
        if (self.on_partial and self.partial_interval > 0 and self._has_speech
                and self._silence_run < self.silence_duration
                and self._since_partial >= self.partial_interval):
            self._since_partial = 0.0
            self._emit_partial()

        # 触发最终转录：停顿够久 / 单句太长（防止一直不停顿）
        end_by_silence = self._has_speech and self._silence_run >= self.silence_duration
        end_by_length = buffered_sec >= self.max_segment
        if end_by_silence or end_by_length:
            self._flush()

    def _emit_partial(self):
        audio = np.concatenate(self._buf)
        if audio.size / self.rate < self.min_speech:
            return
        try:
            segments, _ = self.model.transcribe(
                audio,
                language=self.language,
                beam_size=1,
                vad_filter=False,   # 部分转写求快，不再过滤
                initial_prompt="以下是简体中文普通话的内容。",
            )
            text = "".join(s.text for s in segments).strip()
        except Exception:
            return
        if text and self.on_partial:
            self.on_partial(text)

    def _flush(self):
        if not self._buf:
            self._reset()
            return
        audio = np.concatenate(self._buf)
        speech_sec = audio.size / self.rate
        self._reset()

        if speech_sec < self.min_speech:
            return  # 太短，多半是杂音

        segments, _ = self.model.transcribe(
            audio,
            language=self.language,
            beam_size=1,            # 实时优先，beam=1 最快
            vad_filter=True,        # 内置 VAD 再过滤一次静音
            # 关键：Whisper 默认可能输出繁体，这句简体提示把它拉回简体。
            initial_prompt="以下是简体中文普通话的内容。",
        )
        text = "".join(s.text for s in segments).strip()
        if text and self.on_text:
            self.on_text(text)

    def _reset(self):
        self._buf = []
        self._silence_run = 0.0
        self._has_speech = False
        self._since_partial = 0.0
