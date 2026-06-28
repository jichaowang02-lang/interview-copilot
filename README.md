# 面试宝典 · 实时面试副驾

> 抓 **Windows 系统播放声**（听面试官在说什么）→ **本地 Whisper 流式转写** → **大模型秒级作答** → 显示在**桌面置顶半透明悬浮窗**上。专为线上面试设计的实时提词器。

混合架构：录音转写全程在**本地**（隐私、零延迟、免费），只有答题走云端大模型（按量付费、几乎不花钱）。普通笔记本即可运行，无需独立显卡。

## ✨ 功能特性

- 🎧 **抓系统声**：WASAPI loopback 录"对方在说什么"，戴耳机也能抓（抓的是输出流本身）
- ⌨️ **本地流式转写**：faster-whisper 边说边出字（🎤 实时听写），说完即转完，不上传音频
- ⚡ **双答案**：每题同时给两版——「通用速答」（第一人称、轻背景、先读）+「结合简历」（调你完整背景、深入），两路独立连接、互不拖累
- 🚀 **秒级响应**：默认小米 MiMo flash（关思考模式），首字 ~0.3 秒，端到端约 1.5 秒
- 🧩 **卡顿合并**：面试官边想边问、中途停顿，自动把碎句合并成一个完整问题作答，不会拆成两个
- 🔒 **按住定格**：读到一半按住一个键，画面定住慢慢读，后台继续听新问题；松手跳回最新
- 🪟 **顺手的悬浮窗**：置顶 / 半透明 / 可拖动 / 可调大小 / 记住尺寸 / 启动落主屏 / 历史回看
- 🖱️ **一键启动**：桌面图标双击即开，无黑窗口；单实例（再点一次=把窗口召回最前）
- 🛡️ **不瞎编**：提示词约束——只依据你提供的背景作答，不编造经历/数字；口语化、简短不啰嗦
- 🔌 **模型可换**：OpenAI 兼容，MiMo / DeepSeek / 通义 等改配置即可切换

## 🏗️ 工作原理

```
系统扬声器输出
   │  WASAPI loopback (pyaudiowpatch)
   ▼
audio_capture ──帧──▶ transcriber (faster-whisper)
                          │  🎤 部分转写(实时显示)  +  整句转写(触发答题)
                          ▼
                      pipeline (合并碎句 / 代次控制 / 双路并发)
                          │
                ┌─────────┴─────────┐
                ▼ ⚡通用(轻背景)      ▼ 📋结合简历(完整背景)
                  llm (MiMo, 关思考, 流式)
                          ▼
                      overlay (PyQt6 置顶悬浮窗：双答案 + 定格 + 历史)
```

## 🚀 快速开始

需要 **Windows + Python 3.9~3.12**。

### 1. 安装

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

> `Activate.ps1` 被安全策略拦下时，先执行：`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`

### 2. 配置

复制配置模板，填上大模型 API：

```powershell
Copy-Item config.example.json config.json
```

编辑 `config.json` 的 `llm` 段。默认是**小米 MiMo**（首字最快）：

```json
"base_url": "https://api.xiaomimimo.com/v1",
"model": "mimo-v2-flash",
"api_key": "你的KEY",
"extra_body": {"thinking": {"type": "disabled"}}
```

> ⚠️ MiMo 是思考型模型，必须用 `extra_body` 关掉思考链，否则它会先吐一大段思考、正文很慢。

换 **DeepSeek**：`base_url` 改 `https://api.deepseek.com/v1`、`model` 改 `deepseek-v4-flash`、`extra_body` 改成 `{}`。
换 **通义**：`base_url` 改 `https://dashscope.aliyuncs.com/compatible-mode/v1`、`model` 改 `qwen-plus`、`extra_body` 改成 `{}`。

API KEY 也可用环境变量（不写进文件）：`$env:LLM_API_KEY = "你的key"`

### 3. 填你的背景（让答案贴合你）

```powershell
Copy-Item resume.example.md resume.md
```

把 `resume.md` 改成你的真实经历（教育/项目/实习/技能等）。答题时「结合简历」那路会用它。
> 建议**只写真实做过的事、别写你答不上来的数字**——提示词会要求 AI 不编造，但源头干净最稳。

### 4. 运行

- **方式一（推荐）**：双击桌面「面试宝典」图标（见下方"创建桌面快捷方式"）。无黑窗口、单实例。
- **方式二**：双击 `启动.bat`（带控制台，方便看报错）。
- **方式三**：`.\.venv\Scripts\python.exe main.py`

启动后悬浮窗出现在主屏左上角。**让电脑播放有人说话的声音**（视频/真实面试对方），停顿一下，悬浮窗就会显示问题和两版答案。

#### 创建桌面快捷方式
```powershell
$d = [Environment]::GetFolderPath('Desktop'); $p = (Resolve-Path .).Path
$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut("$d\面试宝典.lnk")
$sc.TargetPath = "$p\启动.vbs"; $sc.WorkingDirectory = $p; $sc.IconLocation = "$p\app.ico"; $sc.Save()
```

## ⌨️ 快捷键

| 键 | 作用 |
|------|------|
| **按住 右Ctrl** | 定格当前答案（后台继续听新问题），松手跳回最新 |
| `Ctrl+Alt+H` | 显示 / 隐藏悬浮窗 |
| `Ctrl+Alt+←/→` | 回看上一条 / 下一条答案 |

均可在 `config.json` 的 `hotkeys` 改。定格键建议用不输入字符的键（右Ctrl/F8 等），别用空格。

## ⚙️ 调优（config.json）

| 参数 | 说明 |
|------|------|
| `asr.model_size` | `base` 最快、`small` 更准、`medium` 最准但慢 |
| `asr.cpu_threads` | 多核机器调大加速转写（如 8）；0=自动 |
| `asr.partial_interval_sec` | 实时听写刷新间隔，调小出字更勤但更吃 CPU |
| `audio.silence_duration_sec` | 停顿多久算说完一句（小=快但易拆句） |
| `detector.merge_window_sec` | 卡顿后多少秒内的续说算同一句 |
| `llm.fast_context` | 「通用速答」用的精简背景（比完整简历短） |
| `llm.fast_api_key` | 可选：给通用那路单独的 key 分摊限流（高频时用不同账号更有效） |

### 延迟说明
端到端 ≈ 停顿等待 + 本地转写 + 大模型首字。本地转写很快（base+多线程约 0.5 秒），**主要看大模型首字延迟**（MiMo 关思考 ~0.3 秒；DeepSeek ~3 秒）。答案本身是逐字流式输出。

## 📁 项目结构

| 文件 | 作用 |
|------|------|
| `main.py` | 入口（单实例 + 召回 + 快捷键） |
| `pipeline.py` | 总调度（抓声→转写→合并→双路答题） |
| `audio_capture.py` | 抓系统播放声（WASAPI loopback） |
| `transcriber.py` | 本地 Whisper，流式 + 整句转写 |
| `llm.py` | 大模型客户端（OpenAI 兼容，关思考/重试） |
| `context_loader.py` | 读入简历/JD 作为答题背景 |
| `overlay.py` | 置顶悬浮窗（双答案/定格/历史/可调大小） |
| `hotkeys.py` | 全局快捷键（含按住/松手） |
| `config.example.json` | 配置模板 |
| `resume.example.md` | 背景资料模板 |
| `make_icon.py` | 生成图标（可选） |

## 🔒 隐私

- 录音与转写**全程本地**，音频不上传；只有识别出的文字会发给大模型答题。
- `config.json`（含 API key）和 `resume.md`（含个人背景）已在 `.gitignore`，不会被提交。

## ⚠️ 免责声明

请仅在**获得对方知情同意**的会议、或**自己练习/模拟面试**等合规场景使用；多地法律要求录制他人语音需对方同意。请勿用于作弊或任何违反对方规定的场合，使用后果自负。

## 📄 License

[MIT](LICENSE) © 2026 Wang Jichao（王继超）
