"""Ollama multimodal client; this module has no mutation capability."""

from __future__ import annotations

import base64
import asyncio
import json
from pathlib import Path
import time
from contextlib import asynccontextmanager

import httpx

from .models import VisualCritique
from .prompts import SYSTEM_PROMPT, critique_prompt
from .schema import (
    VISION_COMPARISON_SCHEMA, VISUAL_CRITIQUE_SCHEMA,
    decode_visual_comparison, decode_visual_critique,
)


class VisionClient:
    _lock = asyncio.Lock()
    def __init__(
        self, base_url="http://127.0.0.1:11434",
        model="qwen3-vl:32b", timeout=900.0, http=None,
        connect_timeout=30.0, total_timeout=1200.0,
        max_queue_wait=120.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.connect_timeout = connect_timeout
        self.total_timeout = total_timeout
        self.max_queue_wait = max_queue_wait
        self.http = http
        self._owned_http = None
        self.last_queue_wait = 0.0
        self.last_inference_duration = 0.0
        self.last_server_timings = {}

    async def verify(self) -> None:
        async with self._client() as client:
            version = await client.get("/api/version")
            version.raise_for_status()
            tags = await client.get("/api/tags")
            tags.raise_for_status()
            names = {item["name"] for item in tags.json()["models"]}
            if self.model not in names:
                raise RuntimeError(f"Vision model missing: {self.model}")

    async def __aenter__(self):
        if self.http is None:
            self._owned_http = self._new_client()
            self.http = self._owned_http
        return self

    async def __aexit__(self, *_):
        if self._owned_http is not None:
            await self._owned_http.aclose()
            self.http = self._owned_http = None

    async def critique(
        self, image_path: str | Path, subject: str, context: dict | None = None,
    ) -> VisualCritique:
        path = Path(image_path).resolve()
        if path.suffix.lower() != ".png" or not path.is_file():
            raise ValueError("Vision input must be an existing PNG")
        image = base64.b64encode(path.read_bytes()).decode("ascii")
        payload = {
            "model": self.model, "stream": False,
            "format": VISUAL_CRITIQUE_SCHEMA,
            "messages": [{
                "role": "user",
                "content": SYSTEM_PROMPT + "\n" + critique_prompt(subject, context),
                "images": [image],
            }],
        }
        queued = time.monotonic()
        async with self._serialized(queued):
            started = time.monotonic()
            try:
                async with asyncio.timeout(self.total_timeout):
                    async with self._client() as client:
                        response = await client.post("/api/chat", json=payload)
                        response.raise_for_status()
                        body = response.json()
                        content = body["message"]["content"]
                        self._capture_timings(body)
            except TimeoutError as exc:
                raise TimeoutError("VISION_TOTAL_TIMEOUT") from exc
            except httpx.ConnectTimeout as exc:
                raise TimeoutError("VISION_CONNECT_TIMEOUT") from exc
            except httpx.WriteTimeout as exc:
                raise TimeoutError("VISION_WRITE_TIMEOUT") from exc
            except httpx.ReadTimeout as exc:
                raise TimeoutError("VISION_INFERENCE_TIMEOUT") from exc
            finally:
                self.last_inference_duration = time.monotonic() - started
        try:
            return decode_visual_critique(json.loads(content))
        except (KeyError, json.JSONDecodeError) as exc:
            raise ValueError(f"Malformed vision response: {exc}") from exc

    def _client(self):
        if self.http is not None:
            return _Borrowed(self.http)
        return self._new_client()

    def _new_client(self):
        return httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(
                connect=self.connect_timeout, write=60,
                read=self.timeout, pool=None,
            ),
            headers={"Connection": "keep-alive"},
        )

    async def warm_up(self) -> float:
        started = time.monotonic()
        payload = {
            "model": self.model, "stream": False, "keep_alive": "30m",
            "messages": [{"role": "user", "content":
                "Reply with exactly {\"ready\":true} as JSON."}],
            "format": {
                "type": "object", "additionalProperties": False,
                "required": ["ready"],
                "properties": {"ready": {"type": "boolean"}},
            },
        }
        async with self._serialized(time.monotonic()):
            async with self._client() as client:
                response = await client.post("/api/chat", json=payload)
                response.raise_for_status()
        return time.monotonic() - started

    async def compare(
        self, before_path: str | Path, after_path: str | Path, context: dict,
    ):
        paths = [Path(before_path).resolve(), Path(after_path).resolve()]
        if any(path.suffix.lower() != ".png" or not path.is_file()
               for path in paths):
            raise ValueError("Comparison inputs must be existing PNG files")
        images = [
            base64.b64encode(path.read_bytes()).decode("ascii") for path in paths
        ]
        payload = {
            "model": self.model, "stream": False, "keep_alive": "30m",
            "format": VISION_COMPARISON_SCHEMA,
            "messages": [{"role": "user", "images": images, "content":
                SYSTEM_PROMPT + "\nImage 1 is before and image 2 is after. "
                "Compare only visible evidence. Return the strict comparison "
                "JSON including whether repairs visibly helped. Context: "
                + json.dumps(context, ensure_ascii=False)}],
        }
        queued = time.monotonic()
        async with self._serialized(queued):
            started = time.monotonic()
            try:
                async with asyncio.timeout(self.total_timeout):
                    async with self._client() as client:
                        response = await client.post("/api/chat", json=payload)
                        response.raise_for_status()
                        body = response.json()
                        content = body["message"]["content"]
                        self._capture_timings(body)
            except TimeoutError as exc:
                raise TimeoutError("VISION_COMPARISON_TOTAL_TIMEOUT") from exc
            except httpx.ConnectTimeout as exc:
                raise TimeoutError("VISION_COMPARISON_CONNECT_TIMEOUT") from exc
            except httpx.WriteTimeout as exc:
                raise TimeoutError("VISION_COMPARISON_WRITE_TIMEOUT") from exc
            except httpx.ReadTimeout as exc:
                raise TimeoutError("VISION_COMPARISON_INFERENCE_TIMEOUT") from exc
            finally:
                self.last_inference_duration = time.monotonic() - started
        return decode_visual_comparison(json.loads(content))

    @asynccontextmanager
    async def _serialized(self, queued: float):
        try:
            async with asyncio.timeout(self.max_queue_wait):
                await self._lock.acquire()
        except TimeoutError as exc:
            raise TimeoutError("VISION_QUEUE_WAIT_TIMEOUT") from exc
        self.last_queue_wait = time.monotonic() - queued
        try:
            yield
        finally:
            self._lock.release()

    def _capture_timings(self, body: dict) -> None:
        self.last_server_timings = {
            "model_load_duration": float(body.get("load_duration", 0))/1e9,
            "prompt_eval_duration": float(body.get("prompt_eval_duration", 0))/1e9,
            "generation_duration": float(body.get("eval_duration", 0))/1e9,
        }


class _Borrowed:
    def __init__(self, client): self.client = client
    async def __aenter__(self): return self.client
    async def __aexit__(self, *_): return None
