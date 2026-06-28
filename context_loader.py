"""把「背景资料」拼成给大模型的 context：
- config.json 里的 inline `context` 字段
- `context_files` 列出的文本文件（简历、岗位 JD 等），自动读进来

支持 .txt / .md。文件不存在就跳过，不报错。
（.pdf / .docx 需要额外依赖，暂不内置；可先另存为 .md/.txt。）
"""
from pathlib import Path

ROOT = Path(__file__).parent
_TEXT_EXT = {".txt", ".md", ".markdown"}


def build_context(cfg: dict) -> str:
    parts = []

    inline = (cfg.get("context") or "").strip()
    if inline:
        parts.append(inline)

    for fp in cfg.get("context_files", []) or []:
        p = Path(fp)
        if not p.is_absolute():
            p = ROOT / p
        if p.exists() and p.suffix.lower() in _TEXT_EXT:
            try:
                text = p.read_text(encoding="utf-8").strip()
                if text:
                    parts.append(text)
            except Exception:
                pass

    return "\n\n".join(parts)
