"""调用大模型答题（OpenAI 兼容：小米 MiMo / DeepSeek / 通义 等通用）。

封装成可替换接口：只依赖 base_url / api_key / model；不同家差异用 extra_body 兜住
（如 MiMo 需要 extra_body={'thinking':{'type':'disabled'}} 关掉思考、直接快速出答案）。

两套系统提示：
- system_prompt：结合简历的「📋 个性化」回答
- fast_system_prompt：不带简历的「⚡ 通用速答」
"""
import time

from openai import OpenAI, RateLimitError


class LLMClient:
    def __init__(self, llm_cfg: dict):
        self.model = llm_cfg["model"]
        self.system_prompt = llm_cfg.get("system_prompt", "你是一个有帮助的助手。")
        self.fast_system_prompt = llm_cfg.get("fast_system_prompt", self.system_prompt)
        self.extra_body = llm_cfg.get("extra_body") or {}
        api_key = llm_cfg.get("api_key", "")
        if not api_key or api_key.startswith("在这里填"):
            raise ValueError(
                "未配置 API KEY。请在 config.json 的 llm.api_key 填写，"
                "或设置环境变量 LLM_API_KEY。"
            )
        self.client = OpenAI(api_key=api_key, base_url=llm_cfg["base_url"])

    def stream_answer(self, question: str, context: str = "", system_prompt: str = None):
        """流式生成答案，逐段 yield 文本片段。context 为空即「不带简历的通用回答」。"""
        sp = system_prompt or self.system_prompt
        if context:
            user_content = f"【背景资料】\n{context}\n\n【面试官的问题】\n{question}"
        else:
            user_content = question

        kwargs = dict(
            model=self.model,
            messages=[
                {"role": "system", "content": sp},
                {"role": "user", "content": user_content},
            ],
            stream=True,
            temperature=0.4,
        )
        if self.extra_body:
            kwargs["extra_body"] = self.extra_body

        # 限流(429)时快速重试，避免某一路被卡住
        stream = None
        for attempt in range(3):
            try:
                stream = self.client.chat.completions.create(**kwargs)
                break
            except RateLimitError:
                if attempt == 2:
                    raise
                time.sleep(0.4 * (attempt + 1))
        for chunk in stream:
            if chunk.choices and chunk.choices[0].delta and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    def answer(self, question: str, context: str = "", system_prompt: str = None) -> str:
        return "".join(self.stream_answer(question, context, system_prompt))
