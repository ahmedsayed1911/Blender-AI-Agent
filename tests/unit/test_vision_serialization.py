import asyncio
import json
from pathlib import Path

import httpx
import pytest

from vision_engine import VisionClient
from tests.unit.test_vision_engine import payload


def test_serial_lock_releases_and_records_queue_wait():
    image = Path("artifacts/mock-vision-serial.png")
    image.write_bytes(b"\x89PNG\r\n\x1a\nmock")
    active = 0
    peak = 0

    async def handler(_request):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(.03)
        active -= 1
        return httpx.Response(
            200, json={"message": {"content": json.dumps(payload())}}
        )

    async def exercise():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as http:
            client = VisionClient(base_url="http://test", http=http)
            await asyncio.gather(
                client.critique(image, "one"),
                client.critique(image, "two"),
            )
            assert client.last_queue_wait >= .02
            assert peak == 1
    try:
        asyncio.run(exercise())
    finally:
        image.unlink(missing_ok=True)


def test_lock_releases_after_exception():
    image = Path("artifacts/mock-vision-release.png")
    image.write_bytes(b"\x89PNG\r\n\x1a\nmock")
    calls = 0

    def handler(_request):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise httpx.ReadTimeout("slow")
        return httpx.Response(
            200, json={"message": {"content": json.dumps(payload())}}
        )

    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler), base_url="http://test"
        ) as http:
            client = VisionClient(base_url="http://test", http=http)
            with pytest.raises(TimeoutError, match="INFERENCE"):
                await client.critique(image, "one")
            assert (await client.critique(image, "two")).overall_score == 75
    try:
        asyncio.run(exercise())
    finally:
        image.unlink(missing_ok=True)
