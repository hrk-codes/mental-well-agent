import numpy as np


SAMPLE_RATE = 16000
FRAME_MS = 20
FRAME_SIZE = SAMPLE_RATE * FRAME_MS // 1000


class SimpleVAD:
    ENERGY_THRESHOLD = 800
    SPEECH_CONFIRM_FRAMES = 5
    SILENCE_CONFIRM_FRAMES = 25

    def __init__(self):
        self.consecutive_loud = 0
        self.consecutive_silent = 0
        self.currently_speaking = False
        self._event = None
        self._buffer = b''

    def process(self, audio_chunk: bytes):
        self._buffer += audio_chunk
        self._event = None

        while len(self._buffer) >= FRAME_SIZE * 2:
            frame = self._buffer[:FRAME_SIZE * 2]
            self._buffer = self._buffer[FRAME_SIZE * 2:]

            samples = np.frombuffer(frame, dtype=np.int16)
            rms = float(np.sqrt(np.mean(samples.astype(float) ** 2)))

            if rms > self.ENERGY_THRESHOLD:
                self.consecutive_loud += 1
                self.consecutive_silent = 0
                if not self.currently_speaking and self.consecutive_loud >= self.SPEECH_CONFIRM_FRAMES:
                    self.currently_speaking = True
                    self._event = "started"
                    print(f"  [VAD] STARTED (rms={rms:.1f})")
            else:
                self.consecutive_silent += 1
                self.consecutive_loud = 0
                if self.currently_speaking and self.consecutive_silent >= self.SILENCE_CONFIRM_FRAMES:
                    self.currently_speaking = False
                    self._event = "ended"
                    print(f"  [VAD] ENDED")

        return self._event
