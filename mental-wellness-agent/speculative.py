import asyncio
import os
import groq
from groq import AsyncGroq


PROMPT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts", "filler_prompt.txt")


class SpeculativeGenerator:
    def __init__(self):
        self.client = AsyncGroq(api_key=os.getenv("GROQ_API_KEY"))
        self.model = "llama-3.1-8b-instant"
        self.current_filler = None
        self.is_running = False
        with open(PROMPT_PATH) as f:
            self.filler_prompt = f.read()

    async def on_partial(self, partial_text: str):
        if not self.is_running:
            return
        if len(partial_text.split()) < 3:
            return

        asyncio.create_task(self._predict(partial_text))

    async def _predict(self, partial_text: str):
        try:
            response = await asyncio.wait_for(
                self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": self.filler_prompt},
                        {"role": "user", "content": partial_text}
                    ],
                    max_tokens=20,
                    temperature=0.4
                ),
                timeout=0.8
            )

            text = response.choices[0].message.content.strip()

            if not text:
                return
            if text.upper() == "SKIP":
                return
            word_count = len(text.split())
            if word_count < 3 or word_count > 10:
                return
            if text.endswith("?"):
                return
            if text.startswith("I "):
                return

            self.current_filler = text

        except asyncio.TimeoutError:
            pass
        except groq.RateLimitError:
            pass
        except Exception:
            pass

    def begin_session(self):
        self.is_running = True
        self.current_filler = None

    def end_session(self):
        self.is_running = False
        result = self.current_filler
        self.current_filler = None
        return result
