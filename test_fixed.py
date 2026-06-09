import asyncio
import json
import struct
import math
import time
import sys

sys.path.insert(0, "C:\\mental-wellness-agent")
import websockets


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
                        p = msg[:120]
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
            # Give pipeline time to initialize (StartFrame, Deepgram connect)
            await asyncio.sleep(5)

            # Generate 3 seconds of 440Hz PCM16 audio
            sample_rate = 16000
            duration = 3
            samples = []
            for i in range(sample_rate * duration):
                val = int(8000 * math.sin(2 * math.pi * 440 * i / sample_rate))
                samples.append(val)
            pcm_data = struct.pack("<" + "h" * len(samples), *samples)

            print(f"[AUDIO] sending {len(pcm_data)} bytes")
            await ws.send(pcm_data)
            print(f"[AUDIO] sent at {time.time():.1f}, waiting...")

            # Wait up to 25 seconds for a partial or final transcription
            start = time.time()
            got_something = False
            while time.time() - start < 25:
                try:
                    msg = await asyncio.wait_for(status_queue.get(), timeout=25)
                    t = msg.get("type", "")
                    if t in ("partial", "final", "state", "transcript", "filler", "llm_token", "llm_complete"):
                        got_something = True
                        print(f"\n*** GOT {t}: {msg.get('value', '')[:100]} ***\n")
                        if t == "llm_complete":
                            break
                except asyncio.TimeoutError:
                    break

            if not got_something:
                print("\n*** NO STATUS MESSAGES RECEIVED ***")
                # Also check if we receive audio back
                try:
                    back = await asyncio.wait_for(ws.recv(), timeout=3)
                    print(f"[AUDIO] got {len(back)} bytes back from server")
                except asyncio.TimeoutError:
                    print("[AUDIO] no audio back either")
    except Exception as e:
        print(f"[AUDIO] error: {e}")
        import traceback
        traceback.print_exc()

    status_task.cancel()
    try:
        await status_task
    except:
        pass

    # Print all collected messages
    remaining = []
    while not status_queue.empty():
        try:
            remaining.append(status_queue.get_nowait())
        except:
            break
    if remaining:
        print(f"\n=== Remaining {len(remaining)} status messages ===")
        for m in remaining:
            print(f"  {m}")


asyncio.run(test())
