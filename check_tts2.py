"""Check TTS process_frame frame handling in detail."""
import inspect
from pipecat.services.tts_service import TTSService

src = inspect.getsource(TTSService.process_frame)
print(src[:3000])
