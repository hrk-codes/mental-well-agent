import asyncio
import json
import struct
import math
import time
import sys

sys.path.insert(0, "C:\\mental-wellness-agent")
import websockets


async def test():
    results = []

    async def status_reader():
        try:
            async with websockets.connect("ws://127.0.0.1:8000/ws/status") as ws:
                results.append("status_connected")
                print("[STATUS] connected")
                for i in range(50):
                    try:
                        msg = await asyncio.wait_for(ws.recv(), timeout=6)
                        results.append(f"status_msg:{msg[:80]}")
                        print(f"[STATUS] {msg[:80]}")
                    except asyncio.TimeoutError:
                        results.append("status_timeout")
                        print("[STATUS] timeout (no msg)")
                        break
        except Exception as e:
            results.append(f"status_error:{e}")
            print(f"[STATUS] error: {e}")

    status_task = asyncio.create_task(status_reader())
    await asyncio.sleep(1)

    try:
        async with websockets.connect("ws://127.0.0.1:8000/ws") as ws:
            results.append("audio_connected")
            print("[AUDIO] connected")
            # Give plenty of time for pipeline init
            await asyncio.sleep(5)

            sample_rate = 16000
            duration = 3
            samples = []
            for i in range(sample_rate * duration):
                val = int(8000 * math.sin(2 * math.pi * 440 * i / sample_rate))
                samples.append(val)
            pcm_data = struct.pack("<" + "h" * len(samples), *samples)

            results.append(f"sent_{len(pcm_data)}_bytes")
            print(f"[AUDIO] sending {len(pcm_data)} bytes")
            await ws.send(pcm_data)
            results.append("data_sent")
            print("[AUDIO] sent, waiting 12s for status...")

            start = time.time()
            while time.time() - start < 12:
                try:
                    msg_text = await asyncio.wait_for(ws.recv(), timeout=12)
                    results.append(f"audio_rx:{len(msg_text) if isinstance(msg_text, bytes) else str(msg_text)[:60]}")
                    print(f"[AUDIO] received from server: {len(msg_text) if isinstance(msg_text, bytes) else str(msg_text)[:60]}")
                except asyncio.TimeoutError:
                    results.append("audio_rx_timeout")
                    break
                except Exception as e:
                    results.append(f"audio_rx_error:{e}")
                    break

            results.append("audio_test_done")
            print("[AUDIO] test done")
    except Exception as e:
        results.append(f"audio_error:{e}")
        print(f"[AUDIO] error: {e}")
        import traceback
        traceback.print_exc()

    status_task.cancel()
    try:
        await status_task
    except:
        pass

    print("\n=== RESULTS ===")
    for r in results:
        print(f"  {r}")


asyncio.run(test())
