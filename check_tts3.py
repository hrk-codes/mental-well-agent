import inspect, sys
from pipecat.services.tts_service import TTSService
src = inspect.getsource(TTSService.process_frame)
with open(r"C:\Users\hrkgh\AppData\Local\Temp\opencode\tts_process.txt", "w", encoding="utf-8") as f:
    f.write(src)
print("Saved OK")
