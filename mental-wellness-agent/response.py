import asyncio
import os
from groq import AsyncGroq


PROMPT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts", "response_prompt.txt")


class WellnessResponse:
    def __init__(self):
        self.client = AsyncGroq(api_key=os.getenv("GROQ_API_KEY"))
        self.model = "llama-3.3-70b-versatile"
        with open(PROMPT_PATH) as f:
            self.system_prompt = f.read()
        self.first_token_event = asyncio.Event()

    def reset(self):
        self.first_token_event.clear()

    async def generate(self, transcript: str, filler_text: str = None) -> str:
        context_note = ""
        if filler_text:
            context_note = f'\nYou already said: "{filler_text}" — continue from this, never repeat it.'

        messages = [
            {"role": "system", "content": self.system_prompt + context_note},
            {"role": "user", "content": transcript}
        ]

        full_text = ""
        first_signaled = False

        stream = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            max_tokens=180,
            temperature=0.7,
            stream=True
        )

        async for chunk in stream:
            token = chunk.choices[0].delta.content or ""
            if token:
                if not first_signaled:
                    self.first_token_event.set()
                    first_signaled = True
                full_text += token

        return full_text
