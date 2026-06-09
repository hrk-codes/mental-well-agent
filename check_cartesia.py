"""Check Cartesia TTS frame handling."""
import inspect
from pipecat.services.cartesia.tts import CartesiaTTSService

src = inspect.getsource(CartesiaTTSService)
lines = src.split("\n")
for i, line in enumerate(lines):
    if "TextFrame" in line or "LLMTextFrame" in line or "InterruptionFrame" in line or "def process" in line:
        print(f"{i}: {line}")
