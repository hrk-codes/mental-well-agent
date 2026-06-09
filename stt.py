import asyncio
import os
from deepgram import AsyncDeepgramClient


class DeepgramSTT:
    def __init__(self):
        self.api_key = os.getenv("DEEPGRAM_API_KEY")
        self.client = AsyncDeepgramClient(api_key=self.api_key)
        self.socket = None
        self.on_partial = None
        self.on_final = None
        self.on_speech_started = None
        self.on_utterance_end = None
        self.finals = []
        self.last_partial = ""
        self._running = False
        self._closed = asyncio.Event()
        self._buffer = []

    async def connect(self):
        async with self.client.listen.v1.connect(
            model="nova-3",
            encoding="linear16",
            sample_rate=16000,
            interim_results="true",
            punctuate="true",
            utterance_end_ms="1000",
            vad_events="true",
            language="en-US"
        ) as socket:
            self.socket = socket
            self._running = True

            for chunk in self._buffer:
                await socket.send_media(chunk)
            self._buffer.clear()
            print("[stt] Deepgram connected, entering recv loop")

            try:
                while self._running:
                    result = await socket.recv()
                    if isinstance(result, bytes):
                        continue
                    rtype = getattr(result, 'type', None)

                    if rtype == "Results":
                        text = result.channel.alternatives[0].transcript.strip()
                        if not text:
                            continue

                        is_final = result.is_final if result.is_final is not None else False

                        if is_final:
                            self.finals.append(text)
                            self.last_partial = ""  # clear partial once we have final
                            print(f"[stt] FINAL: '{text}'")
                            if self.on_final:
                                await self.on_final(text)
                        else:
                            self.last_partial = text
                            if self.on_partial:
                                await self.on_partial(text)

                    elif rtype == "SpeechStarted":
                        print("[stt] SpeechStarted event")
                        if self.on_speech_started:
                            await self.on_speech_started()

                    elif rtype == "UtteranceEnd":
                        print(f"[stt] UtteranceEnd event (finals={len(self.finals)}, last_partial='{self.last_partial}')")
                        if self.on_utterance_end:
                            await self.on_utterance_end()

            except Exception as e:
                print(f"[stt] Recv loop error: {e}")
                import traceback
                traceback.print_exc()
            finally:
                self._closed.set()
                self.socket = None

    async def send_audio(self, chunk: bytes):
        if self.socket:
            await self.socket.send_media(chunk)
        else:
            self._buffer.append(chunk)

    def get_full_transcript(self) -> str:
        transcript = " ".join(self.finals).strip()
        if not transcript and self.last_partial:
            print(f"[stt] No finals, using last partial as transcript: '{self.last_partial}'")
            transcript = self.last_partial
        return transcript

    def reset(self):
        self.finals = []
        self.last_partial = ""

    async def close(self):
        self._running = False
        if self.socket:
            await self.socket.send_close_stream()
            try:
                await asyncio.wait_for(self._closed.wait(), timeout=3.0)
            except asyncio.TimeoutError:
                pass
