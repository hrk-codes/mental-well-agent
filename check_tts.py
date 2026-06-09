"""Check TTS service frame handling."""
import inspect
from pipecat.services.tts_service import WebsocketTTSService, TTSService

src = inspect.getsource(TTSService)
with open(r"C:\Users\hrkgh\AppData\Local\Temp\opencode\tts.txt", "w", encoding="utf-8") as f:
    f.write(src)

src2 = inspect.getsource(WebsocketTTSService)
with open(r"C:\Users\hrkgh\AppData\Local\Temp\opencode\websocket_tts.txt", "w", encoding="utf-8") as f:
    f.write(src2)

# Check TTSService.process_frame
print("=== TTSService.process_frame ===")
lines = src.split("\n")
for i, line in enumerate(lines):
    lower = line.lower()
    if "def process" in lower or "textframe" in lower or "llmtextframe" in lower or "interruption" in lower:
        print(f"{i}: {line}")

# Check WebsocketTTSService 
print("\n=== WebsocketTTSService ===")
lines = src2.split("\n")
for i, line in enumerate(lines):
    lower = line.lower()
    if "def process" in lower or "textframe" in lower or "llmtextframe" in lower or "interruption" in lower:
        print(f"{i}: {line}")
