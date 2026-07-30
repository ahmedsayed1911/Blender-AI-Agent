"""Run real local read-only vision inference on retained preview PNGs."""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path

from core.serialization import to_json_compatible
from core.config import RuntimeConfig
from vision_engine import VisionClient


async def run(image: str, subject: str) -> int:
    started = time.monotonic()
    config = RuntimeConfig.from_env()
    client = VisionClient(
        config.ollama_base_url, config.vision_model,
        config.vision_inference_timeout,
        connect_timeout=config.vision_connect_timeout,
        total_timeout=config.vision_total_timeout,
    )
    await client.verify()
    critique = await client.critique(image, subject)
    print(json.dumps(to_json_compatible(critique), indent=2))
    print(f"VISION_DURATION={time.monotonic()-started:.2f}")
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("image")
    parser.add_argument("subject")
    args = parser.parse_args()
    return asyncio.run(run(args.image, args.subject))


if __name__ == "__main__":
    raise SystemExit(main())
