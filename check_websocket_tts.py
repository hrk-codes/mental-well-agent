"""Check WebsocketTTSService frame handling."""
import inspect
from pipecat.services.websocket_service import WebsocketTTSService

src = inspect.getsource(WebsocketTTSService)
with open(r"C:\Users\hrkgh\AppData\Local\Temp\opencode\websocket_tts.txt", "w", encoding="utf-8") as f:
    f.write(src)

lines = src.split("\n")
for i, line in enumerate(lines):
    lower = line.lower()
    if any(t in lower for t in ["def process", "def push", "class "]):
        print(f"{i}: {line}")
