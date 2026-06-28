"""配置加载：优先读 config.json，没有就回退到 config.example.json。
API KEY 支持从环境变量 LLM_API_KEY 读取（优先级高于文件里的 api_key）。"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).parent
_USER_CFG = ROOT / "config.json"
_EXAMPLE_CFG = ROOT / "config.example.json"


def load_config() -> dict:
    path = _USER_CFG if _USER_CFG.exists() else _EXAMPLE_CFG
    with open(path, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    # 环境变量覆盖 api_key，避免把密钥写进文件
    env_key = os.environ.get("LLM_API_KEY")
    if env_key:
        cfg["llm"]["api_key"] = env_key

    cfg["_config_path"] = str(path)
    return cfg


if __name__ == "__main__":
    import pprint
    pprint.pprint(load_config())
