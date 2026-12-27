import asyncio
import logging
import time
from typing import AsyncIterator
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception
from app.config import Settings

log = logging.getLogger(__name__)

def _retryable(exc: BaseException) -> bool:
    status = getattr(exc, "status_code", None)
    return status == 429 or (isinstance(status, int) and 500 <= status <= 599)

def retry_llm(func):
    """Retry only rate-limit and server errors; authentication/client errors fail fast."""
    return retry(
        retry=retry_if_exception(_retryable),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        stop=stop_after_attempt(5),
        before_sleep=lambda state: log.warning(
            "LLM retry attempt=%s wait=%.2fs error=%s",
            state.attempt_number, state.next_action.sleep, state.outcome.exception()
        ),
        reraise=True,
    )(func)

class ProviderError(RuntimeError):
    pass

class LLMService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._gemini = None
        self._openai = None
        self._anthropic = None

    def _get_gemini(self):
        if not self.settings.gemini_api_key:
            raise ProviderError("Set GEMINI_API_KEY in .env to use the configured Gemini provider.")
        if self._gemini is None:
            from google import genai
            self._gemini = genai.Client(api_key=self.settings.gemini_api_key)
        return self._gemini

    @retry_llm
    async def ask_gemini(self, messages: list[dict]) -> tuple[str, str, int, int]:
        client = self._get_gemini()
        prompt = "\n".join(
            f"{m['role'].upper()}: {m['content']}" for m in messages
        )
        response = await client.aio.models.generate_content(
            model=self.settings.gemini_model,
            contents=prompt,
        )
        answer = response.text or ""
        # Gemini SDK usage metadata may vary by version; use safe fallbacks.
        usage = getattr(response, "usage_metadata", None)
        in_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
        out_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
        return answer, self.settings.gemini_model, in_tokens, out_tokens

    async def stream_gemini(self, messages: list[dict]) -> AsyncIterator[str]:
        client = self._get_gemini()
        prompt = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in messages)
        stream = await client.aio.models.generate_content_stream(
            model=self.settings.gemini_model, contents=prompt
        )
        async for chunk in stream:
            if getattr(chunk, "text", None):
                yield chunk.text

    async def ask_openai(self, prompt: str) -> dict:
        if not self.settings.openai_api_key:
            raise ProviderError("OPENAI_API_KEY is not configured.")
        from openai import AsyncOpenAI
        if self._openai is None:
            self._openai = AsyncOpenAI(api_key=self.settings.openai_api_key)
        response = await self._openai.chat.completions.create(
            model="gpt-4o-mini", messages=[{"role": "user", "content": prompt}]
        )
        usage = response.usage
        return {"answer": response.choices[0].message.content or "", "model": response.model,
                "input_tokens": usage.prompt_tokens, "output_tokens": usage.completion_tokens}

    async def ask_claude(self, prompt: str, system: str = "You are a helpful assistant.") -> dict:
        if not self.settings.anthropic_api_key:
            raise ProviderError("ANTHROPIC_API_KEY is not configured.")
        from anthropic import AsyncAnthropic
        if self._anthropic is None:
            self._anthropic = AsyncAnthropic(api_key=self.settings.anthropic_api_key)
        response = await self._anthropic.messages.create(
            model="claude-3-5-haiku-latest", max_tokens=1000, system=system,
            messages=[{"role": "user", "content": prompt}]
        )
        answer = "".join(x.text for x in response.content if getattr(x, "type", "") == "text")
        return {"answer": answer, "model": response.model,
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens}

async def benchmark_concurrency(questions: list[str], call, concurrency: int = 3) -> dict:
    """Run identical questions sequentially and with bounded parallelism."""
    started = time.perf_counter()
    sequential = []
    for question in questions:
        try:
            sequential.append(await call(question))
        except Exception as exc:
            sequential.append({"error": str(exc)})
    sequential_seconds = time.perf_counter() - started

    semaphore = asyncio.Semaphore(concurrency)
    async def safe_call(question):
        async with semaphore:
            try:
                return await call(question)
            except Exception as exc:
                return {"error": str(exc)}
    started = time.perf_counter()
    parallel = await asyncio.gather(*(safe_call(q) for q in questions))
    parallel_seconds = time.perf_counter() - started
    return {"sequential": sequential, "parallel": parallel,
            "sequential_seconds": round(sequential_seconds, 3),
            "parallel_seconds": round(parallel_seconds, 3),
            "concurrency_limit": concurrency}
