"""Check Cartesia TTS frame handling."""
import inspect
from pipecat.services.cartesia.tts import CartesiaTTSService

src = inspect.getsource(CartesiaTTSService)
with open(r"C:\Users\hrkgh\AppData\Local\Temp\opencode\cartesia_full.txt", "w", encoding="utf-8") as f:
    f.write(src)

# Print lines containing relevant terms
lines = src.split("\n")
for i, line in enumerate(lines):
    lower = line.lower()
    if any(t in lower for t in ["textframe", "llmtextframe", "interruption", "startframe", "endframe", "def process", "class "]):
        print(f"{i}: {line}")
