import asyncio
import httpx
import os


class CartesiaTTS:
    def __init__(self):
        self.api_key = os.getenv("CARTESIA_API_KEY")
        self.voice_id = os.getenv("CARTESIA_VOICE_ID")
        self.model = "sonic-3"
        self.base_url = "https://api.cartesia.ai/tts/bytes"

    async def synthesize(self, text: str, speed: str = "normal") -> bytes:
        headers = {
            "X-API-Key": self.api_key,
            "Cartesia-Version": "2024-06-10",
            "Content-Type": "application/json"
        }
        body = {
            "model_id": self.model,
            "transcript": text,
            "voice": {"mode": "id", "id": self.voice_id},
            "output_format": {
                "container": "raw",
                "encoding": "pcm_s16le",
                "sample_rate": 16000
            },
            "language": "en",
            "_experimental_voice_controls": {
                "speed": speed
            }
        }

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(self.base_url, headers=headers, json=body)
            response.raise_for_status()
            return response.content

    async def synthesize_filler(self, text: str) -> bytes:
        audio = await self.synthesize(text, speed="slow")
        silence = b'\x00\x00' * (16000 * 400 // 1000)
        return audio + silence

    async def synthesize_response(self, text: str) -> bytes:
        return await self.synthesize(text, speed="normal")
