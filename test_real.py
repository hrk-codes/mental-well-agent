"""Test with actual speech audio - a WAV file."""
import asyncio
import json
import struct
import wave
import math
import time
import sys
import os

sys.path.insert(0, "C:\\mental-wellness-agent")
import websockets


def create_test_wav(path, text="hello I am feeling very anxious today"):
    """Create a WAV file simulating speech-like audio (modulated noise)."""
    sample_rate = 16000
    duration = 3.0
    n_samples = int(sample_rate * duration)

    samples = []
    # Simulate speech by modulating noise with envelope
    for i in range(n_samples):
        t = i / sample_rate
        # Formant-like frequencies with amplitude modulation
        envelope = 0.5 * (1 + math.sin(2 * math.pi * 2 * t))  # 2Hz modulation
        envelope = max(0.1, envelope)
        signal = 0
        # Mix several frequencies to sound more speech-like
        signal += 3000 * math.sin(2 * math.pi * 200 * t)  # low freq
        signal += 2000 * math.sin(2 * math.pi * 400 * t)  # mid freq
        signal += 1000 * math.sin(2 * math.pi * 800 * t)  # high freq
        signal *= envelope
        signal += 500 * math.sin(2 * math.pi * 120 * t)  # pitch
        samples.append(int(signal * 0.5))

    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack("<" + "h" * len(samples), *samples))
    return path


async def test():
    status_queue = asyncio.Queue()

    async def status_reader():
        try:
            async with websockets.connect("ws://127.0.0.1:8000/ws/status") as ws:
                print("[STATUS] connected")
                while True:
                    try:
                        msg = await asyncio.wait_for(ws.recv(), timeout=30)
                        await status_queue.put(json.loads(msg))
                        p = msg[:150]
                        print(f"[STATUS] {p}")
                    except asyncio.TimeoutError:
                        print("[STATUS] unexpected timeout")
                        break
        except Exception as e:
            print(f"[STATUS] error: {e}")

    status_task = asyncio.create_task(status_reader())
    await asyncio.sleep(1)

    try:
        async with websockets.connect("ws://127.0.0.1:8000/ws") as ws:
            print("[AUDIO] connected")
            await asyncio.sleep(5)  # let pipeline init

            # Read WAV file
            wav_path = os.path.join(os.environ["TEMP"], "test_speech.wav")
            create_test_wav(wav_path)
            with wave.open(wav_path, "rb") as wf:
                frames = wf.readframes(wf.getnframes())
            print(f"[AUDIO] WAV loaded: {len(frames)} bytes, sending...")

            # Send in chunks like a browser would
            chunk_size = 3200  # 100ms at 16kHz 16-bit mono
            for i in range(0, len(frames), chunk_size):
                chunk = frames[i:i + chunk_size]
                await ws.send(chunk)
                await asyncio.sleep(0.05)  # small gap between chunks
            print(f"[AUDIO] sent {len(frames)} bytes total")

            # Wait for results
            start = time.time()
            got_something = False
            while time.time() - start < 20:
                try:
                    msg = await asyncio.wait_for(status_queue.get(), timeout=20)
                    t = msg.get("type", "")
                    if t in ("partial", "final", "transcript"):
                        got_something = True
                        print(f"\n*** {t}: {msg.get('value', '')[:100]} ***\n")
                    elif t in ("state", "filler", "llm_token", "llm_complete"):
                        got_something = True
                        print(f"\n*** {t}: {msg} ***\n")
                except asyncio.TimeoutError:
                    break

            if not got_something:
                print("\n*** NO TRANSCRIPTION RECEIVED ***")
                # Check for any audio back
                try:
                    back = await asyncio.wait_for(ws.recv(), timeout=3)
                    print(f"[AUDIO] got {len(back)} bytes back")
                except asyncio.TimeoutError:
                    print("[AUDIO] no audio back")

    except Exception as e:
        print(f"[AUDIO] error: {e}")
        import traceback
        traceback.print_exc()

    status_task.cancel()
    try:
        await status_task
    except:
        pass

    remaining = []
    while not status_queue.empty():
        try:
            remaining.append(status_queue.get_nowait())
        except:
            break
    if remaining:
        print(f"\n=== Remaining {len(remaining)} messages ===")
        for m in remaining[:10]:
            print(f"  {m}")


asyncio.run(test())
