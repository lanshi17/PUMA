import asyncio
from urllib.parse import urlsplit

import httpx

from .config import Settings


class ProviderError(RuntimeError):
    def __init__(self, detail: str, status_code: int = 502, calls: int = 0, transient: bool = False):
        super().__init__(detail)
        self.status_code = status_code
        # Transient = the provider never delivered a response (connect timeout, upstream
        # 429/5xx after retries). Such failures censor the item; they are not a model
        # behaviour signal and must not disqualify a strategy from selection.
        self.transient = transient
        self.metrics = {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "calls": calls,
            "usage_complete": False,
        }


class Provider:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self.transport = transport
        self.semaphore = asyncio.Semaphore(settings.max_concurrent_requests)

    def require_configuration(self) -> None:
        if not self.settings.provider_configured:
            raise ProviderError(
                "尚未配置多模态模型。请在服务端设置 PUMA_API_BASE_URL、PUMA_MODEL、PUMA_API_KEY。", 503
            )
        parsed = urlsplit(self.settings.api_base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password:
            raise ProviderError("PUMA_API_BASE_URL 必须是有效的 HTTP(S) 服务地址", 503)

    async def complete(
        self, system: str, prompt: str, image_url: str | None, max_tokens: int | None = None, on_attempt=None
    ):
        self.require_configuration()
        content = [{"type": "text", "text": prompt}]
        if image_url:
            content.append({"type": "image_url", "image_url": {"url": image_url}})
        payload = {
            "model": self.settings.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}],
            "temperature": 0,
            "max_tokens": max_tokens or self.settings.max_output_tokens,
        }
        headers = {"Authorization": "Bearer " + self.settings.api_key.get_secret_value()}
        url = self.settings.api_base_url.rstrip("/") + "/chat/completions"
        try:
            client = httpx.AsyncClient(timeout=self.settings.api_timeout_seconds, transport=self.transport)
        except ImportError as exc:
            # Typically a SOCKS proxy in *_PROXY without the optional socksio package.
            raise ProviderError("HTTP 客户端初始化失败，请检查服务端的代理环境变量", 502) from exc
        async with self.semaphore, client:
            for attempt in range(self.settings.api_retries + 1):
                if on_attempt is not None:
                    on_attempt()
                try:
                    response = await client.post(url, headers=headers, json=payload)
                except httpx.TransportError as exc:
                    if attempt < self.settings.api_retries:
                        await asyncio.sleep(0.5 * (attempt + 1))
                        continue
                    raise ProviderError("模型服务连接超时或网络不可达", 504, attempt + 1, transient=True) from exc
                if response.status_code in {429, 500, 502, 503, 504} and attempt < self.settings.api_retries:
                    await asyncio.sleep(0.5 * (attempt + 1))
                    continue
                if response.status_code in {429, 500, 502, 503, 504}:
                    # Retries exhausted on an upstream server/rate-limit error: still transient.
                    raise ProviderError(
                        f"模型服务返回 HTTP {response.status_code}，请检查模型名与接口兼容性",
                        calls=attempt + 1,
                        transient=True,
                    )
                if response.status_code in {401, 403}:
                    raise ProviderError("模型服务拒绝认证，请检查服务端密钥和模型访问权限", 502, attempt + 1)
                if response.is_error:
                    # Upstream bodies can echo credentials, images or provider internals.
                    raise ProviderError(
                        f"模型服务返回 HTTP {response.status_code}，请检查模型名与接口兼容性",
                        calls=attempt + 1,
                    )
                known_usage = {
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "calls": attempt + 1,
                    "usage_complete": False,
                }
                try:
                    body = response.json()
                    usage = body.get("usage") or {}
                    prompt_tokens = max(0, int(usage.get("prompt_tokens") or 0))
                    completion_tokens = max(0, int(usage.get("completion_tokens") or 0))
                    known_usage = {
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "total_tokens": max(
                            0, int(usage.get("total_tokens") or prompt_tokens + completion_tokens)
                        ),
                        "calls": attempt + 1,
                        "usage_complete": all(k in usage for k in ("prompt_tokens", "completion_tokens"))
                        and attempt == 0,
                    }
                    answer = body["choices"][0]["message"]["content"]
                    if not isinstance(answer, str) or not answer.strip():
                        raise ValueError("empty model response")
                    return answer.strip(), known_usage
                except (KeyError, IndexError, TypeError, ValueError) as exc:
                    error = ProviderError(
                        "模型服务响应缺少有效的 choices[0].message.content", calls=attempt + 1
                    )
                    error.metrics = {**known_usage, "usage_complete": False}
                    raise error from exc
        raise ProviderError("模型请求未完成")
