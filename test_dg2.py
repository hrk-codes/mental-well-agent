import asyncio
import os
from dotenv import load_dotenv
load_dotenv(r"C:\mental-wellness-agent\.env")

from deepgram import AsyncDeepgramClient
from deepgram.core.events import EventType
from deepgram.listen.v1.types import ListenV1Results

api_key = os.getenv("DEEPGRAM_API_KEY")
print(f"Key: {api_key[:15]}..." if api_key else "NO KEY")

async def test():
    client = AsyncDeepgramClient(api_key=api_key)
    dg = client.listen

    kwargs = {
        "model": "nova-3",
        "encoding": "linear16",
        "sample_rate": 16000,
        "channels": 1,
        "interim_results": "true",
        "punctuate": "true",
    }

    results = []

    async def on_msg(_, result, **kwargs):
        if isinstance(result, ListenV1Results):
            t = result.channel.alternatives[0].transcript if result.channel and result.channel.alternatives else ""
            is_final = result.is_final
            tag = "FINAL" if is_final else "interim"
            if t.strip():
                print(f"  [{tag}] {t}")
                results.append(t)
            else:
                print(f"  [{tag}] (empty)")

    async def on_err(_, error, **kwargs):
        print(f"  [ERROR] {error}")

    print("Connecting...")
    async with dg.v1.connect(**kwargs) as connection:
        connection.on(EventType.MESSAGE, on_msg)
        connection.on(EventType.ERROR, on_err)
        print("Connected!")
        print("Connection methods:", [m for m in dir(connection) if not m.startswith("_")])

asyncio.run(test())
