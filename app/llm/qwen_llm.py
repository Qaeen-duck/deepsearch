from typing import Iterator
from openai import OpenAI
from app.llm.base import BaseLLM


class QWenLLM(BaseLLM):
    """
    QWen LLM Implementation
    """
    def __init__(
            self,
            api_key: str,
            model: str = "qwen-plus",
            base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1",
            **kwargs
    ):
        super().__init__(api_key, model, **kwargs)
        self.client = OpenAI(api_key=api_key, base_url=base_url)

    def generate(self, prompt: str, **kwargs) -> str:
        """
        Generate text using QWen API.
        Args:
            prompt: Input prompt
            **kwargs: Additional parameters (temperature, max_tokens, etc.)
        Returns:
            Generated text
        """
        params = {**self.config, **kwargs}  # 合并默认配置和kwargs
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            **params
        )
        return response.choices[0].message.content

    def stream_generate(self, prompt: str, **kwargs) -> Iterator[str]:
        """
        Stream generate text using QWen API.
        Args:
            prompt: Input prompt
            **kwargs: Additional parameters
        Yields:
            Text chunks
        """
        params = {**self.config, **kwargs}  # 合并默认配置和kwargs
        stream = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            stream=True,
            **params
        )

        for chunk in stream:
            if chunk.choices[0].delta.content is not None:
                yield chunk.choices[0].delta.content