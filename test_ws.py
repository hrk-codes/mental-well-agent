import asyncio
import json
import struct
import sys
import time
import math

sys.path.insert(0, "C:\\mental-wellness-agent")

import websockets


async def test():
    status_queue = asyncio.Queue()

    async def status_reader():
        try:
            async with websockets.connect("ws://127.0.0.1:8000/ws/status") as ws:
                print("[STATUS] connected")
                for _ in range(100):
                    try:
                        msg = await asyncio.wait_for(ws.recv(), timeout=8)
                        await status_queue.put(json.loads(msg))
                        preview = msg[:100]
                        print(f"[STATUS] {preview}")
                    except asyncio.TimeoutError:
                        await status_queue.put({"type": "__timeout__"})
                        break
        except Exception as e:
            print(f"[STATUS] error: {e}")

    status_task = asyncio.create_task(status_reader())
    await asyncio.sleep(1)

    try:
        async with websockets.connect("ws://127.0.0.1:8000/ws") as ws:
            print("[AUDIO] connected")
            await asyncio.sleep(2)

            sample_rate = 16000
            duration = 3
            samples = []
            for i in range(sample_rate * duration):
                val = int(8000 * math.sin(2 * math.pi * 440 * i / sample_rate))
                samples.append(val)
            pcm_data = struct.pack("<" + "h" * len(samples), *samples)

            print(f"[AUDIO] sending {len(pcm_data)} bytes (3 sec 440Hz)")
            await ws.send(pcm_data)
            print("[AUDIO] sent, waiting for status...")

            start = time.time()
            while time.time() - start < 12:
                try:
                    msg = await asyncio.wait_for(status_queue.get(), timeout=12)
                    if msg.get("type") == "__timeout__":
                        break
                    if msg.get("type") == "partial":
                        print(f"[SUCCESS] Got partial: {msg['value']}")
                    if msg.get("type") == "final":
                        print(f"[SUCCESS] Got final: {msg['value']}")
                        break
                except asyncio.TimeoutError:
                    break
    except Exception as e:
        print(f"[AUDIO] error: {e}")
        import traceback

        traceback.print_exc()

    status_task.cancel()
    try:
        await status_task
    except Exception:
        pass

    msgs = []
    while not status_queue.empty():
        try:
            msgs.append(status_queue.get_nowait())
        except Exception:
            break
    print(f"\n=== Summary: {len(msgs)} messages ===")
    for m in msgs:
        print(f"  {m}")


asyncio.run(test())
