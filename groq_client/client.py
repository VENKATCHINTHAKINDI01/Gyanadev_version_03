"""
groq_client/client.py — Sarvam-M LLM client + local MiniLM embeddings.

FIX 1: Strips <think>...</think> reasoning tags from sarvam-m output.
        Sarvam-M has a hybrid thinking mode — reasoning leaks into responses
        unless explicitly stripped.
"""
from __future__ import annotations
import logging
import re
from typing import AsyncIterator
from openai import AsyncOpenAI

logger = logging.getLogger(__name__)

SARVAM_BASE_URL = "https://api.sarvam.ai/v1"

# Strips <think>...</think> blocks that sarvam-m emits in reasoning mode
_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def _strip_think(text: str) -> str:
    """Remove sarvam-m chain-of-thought blocks from output."""
    return _THINK_RE.sub("", text).strip()


class GroqClient:
    """
    Unified client: Sarvam-M for text generation, local MiniLM for embeddings.
    Named GroqClient for backward compatibility with the rest of the codebase.
    """
    _embed_model_instance = None  # shared singleton across instances

    def __init__(
        self,
        api_key: str,
        llm_model: str = "sarvam-m",
        embed_model: str = "all-MiniLM-L6-v2",
        temperature: float = 0.0,
        max_tokens: int = 1500,
        **_kw,
    ):
        self.client      = AsyncOpenAI(api_key=api_key, base_url=SARVAM_BASE_URL)
        self.llm_model   = llm_model
        self.temperature = temperature
        self.max_tokens  = max_tokens
        logger.info(f"Sarvam client ready | model={llm_model}")

    # ── Embeddings (local, never an API call) ──────────────────────

    def _embed_model(self):
        if GroqClient._embed_model_instance is None:
            from sentence_transformers import SentenceTransformer
            logger.info("Loading all-MiniLM-L6-v2 (first run only, ~50 MB)…")
            GroqClient._embed_model_instance = SentenceTransformer("all-MiniLM-L6-v2")
            logger.info("Embedding model ready ✓")
        return GroqClient._embed_model_instance

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vecs = self._embed_model().encode(texts, batch_size=64, show_progress_bar=False)
        return [v.tolist() for v in vecs]

    def embed_query(self, query: str) -> list[float]:
        return self._embed_model().encode([query])[0].tolist()

    def embed_passages(self, passages: list[str]) -> list[list[float]]:
        return self.embed(passages)

    # ── LLM via Sarvam API ─────────────────────────────────────────
    # AsyncOpenAI is used (not the sync OpenAI client) so a live Sarvam-M
    # call doesn't block the event loop for other concurrent requests —
    # see IMPLEMENTATION.md §2.2 / PROGRESS.md Phase 2.

    async def generate(self, system_prompt: str, user_message: str) -> str:
        r = await self.client.chat.completions.create(
            model=self.llm_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_message},
            ],
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )
        return _strip_think(r.choices[0].message.content or "")

    async def generate_with_history(
        self,
        system_prompt: str,
        history: list[dict],
        user_message: str,
    ) -> str:
        msgs = [{"role": "system", "content": system_prompt}]
        msgs += history[-4:]
        msgs.append({"role": "user", "content": user_message})
        r = await self.client.chat.completions.create(
            model=self.llm_model,
            messages=msgs,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )
        return _strip_think(r.choices[0].message.content or "")

    async def stream_with_history(
        self,
        system_prompt: str,
        history: list[dict],
        user_message: str,
    ) -> AsyncIterator[str]:
        """
        Stream tokens, suppressing the <think>…</think> block entirely.
        We buffer tokens until we're sure we're past any thinking block
        before yielding to the frontend.
        """
        msgs = [{"role": "system", "content": system_prompt}]
        msgs += history[-4:]
        msgs.append({"role": "user", "content": user_message})

        stream = await self.client.chat.completions.create(
            model=self.llm_model,
            messages=msgs,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            stream=True,
        )

        buffer     = ""
        in_think   = False
        think_done = False

        async for chunk in stream:
            if not chunk.choices: continue
            delta = chunk.choices[0].delta.content
            if not delta:
                continue

            if think_done:
                # Past the thinking block — stream directly
                yield delta
                continue

            buffer += delta

            # Detect start of thinking block
            if "<think>" in buffer and not in_think:
                in_think = True

            if in_think:
                # Wait for end of thinking block
                if "</think>" in buffer:
                    # Strip everything up to and including </think>
                    after = buffer[buffer.find("</think>") + len("</think>"):]
                    buffer = after.lstrip("\n")
                    in_think   = False
                    think_done = True
                    if buffer:
                        yield buffer
                        buffer = ""
                # Still inside <think> — don't yield anything
                continue

            # No thinking block started yet — yield when we have a safe chunk
            # (keep a small buffer to catch a late-starting <think>)
            if len(buffer) > 20:
                yield buffer
                buffer = ""

        # Flush remaining buffer
        if buffer and not in_think:
            cleaned = _strip_think(buffer)
            if cleaned:
                yield cleaned