import asyncio
import json
import struct
import traceback
import numpy as np
from fastapi import WebSocket, WebSocketDisconnect
from stt import DeepgramSTT
from speculative import SpeculativeGenerator
from response import WellnessResponse
from tts import CartesiaTTS


SAMPLE_RATE = 16000


def fade_out(audio_bytes: bytes) -> bytes:
    samples = np.frombuffer(audio_bytes, dtype=np.int16).copy()
    FADE = 640
    if len(samples) >= FADE:
        samples[-FADE:] = (samples[-FADE:] * np.linspace(1.0, 0.0, FADE)).astype(np.int16)
    return samples.tobytes()


def fade_in(audio_bytes: bytes) -> bytes:
    samples = np.frombuffer(audio_bytes, dtype=np.int16).copy()
    FADE = 640
    if len(samples) >= FADE:
        samples[:FADE] = (samples[:FADE] * np.linspace(0.0, 1.0, FADE)).astype(np.int16)
    return samples.tobytes()


async def return_silence(ms: int) -> bytes:
    return b'\x00\x00' * (SAMPLE_RATE * ms // 1000)


async def send_json(websocket: WebSocket, data: dict):
    await websocket.send_text(json.dumps(data))


async def handle_session(websocket: WebSocket):
    stt = DeepgramSTT()
    generator = SpeculativeGenerator()
    llm = WellnessResponse()
    tts = CartesiaTTS()

    turn_active = False
    stt_task = None
    stt_connected = asyncio.Event()
    send_lock = asyncio.Lock()          # prevents interleaved audio sends
    turn_tasks = []                      # track background turn tasks

    async def on_partial_received(text: str):
        print(f"  [STT partial] {text}")
        await send_json(websocket, {"type": "partial", "text": text})
        await generator.on_partial(text)

    async def on_final_received(text: str):
        print(f"  [STT final] {text}")

    async def on_speech_started():
        nonlocal turn_active
        if not turn_active:
            turn_active = True
            generator.begin_session()
            llm.reset()
            print("\n=== USER STARTED SPEAKING ===")

    async def on_utterance_end():
        nonlocal turn_active
        if turn_active:
            turn_active = False
            print("\n=== USER STOPPED SPEAKING ===")

            # ── Snapshot state NOW, before recv loop continues ──
            transcript = stt.get_full_transcript()
            filler_text = generator.end_session()
            stt.reset()   # reset immediately so next turn accumulates fresh

            # ── Fire-and-forget: don't block the recv loop ──
            task = asyncio.create_task(
                _safe_process_turn(websocket, transcript, filler_text, llm, tts, send_lock)
            )
            turn_tasks.append(task)
            task.add_done_callback(lambda t: turn_tasks.remove(t) if t in turn_tasks else None)

    stt.on_partial = on_partial_received
    stt.on_final = on_final_received
    stt.on_speech_started = on_speech_started
    stt.on_utterance_end = on_utterance_end

    async def start_stt():
        nonlocal stt_task
        try:
            print("[server] Connecting to Deepgram...")
            await stt.connect()
        except Exception as e:
            print(f"[server] Deepgram error: {e}")
            traceback.print_exc()
        finally:
            stt_connected.set()

    byte_count = 0
    last_log = 0
    print("[server] Entering audio receive loop...")
    try:
        while True:
            try:
                msg = await asyncio.wait_for(websocket.receive(), timeout=0.5)
                if "bytes" in msg:
                    data = msg["bytes"]
                    byte_count += len(data)

                    if stt_task is None:
                        print(f"[server] First audio arrived ({len(data)} bytes) - starting Deepgram...")
                        stt_task = asyncio.create_task(start_stt())

                    await stt.send_audio(data)

                    if byte_count < 32000:
                        samples = len(data) // 2
                        if 1 <= samples <= 2048:
                            vals = struct.unpack(f'<{samples}h', data)
                            peak = max(abs(v) for v in vals)
                            avg = sum(abs(v) for v in vals) / samples
                            if peak > 0:
                                print(f"[server] PCM: {len(data)}B, peak={peak}, avg={avg:.1f}")

                    if byte_count - last_log > 320000:
                        print(f"[server] Received {byte_count // 32000}s of audio ({byte_count} bytes)")
                        last_log = byte_count
                elif "text" in msg:
                    text = msg["text"]
                    print(f"[server] Received text: {text}")
                    await websocket.send_text(f"pong: {text}")

            except asyncio.TimeoutError:
                if stt_task is not None and not stt._running and stt_connected.is_set():
                    print("[server] STT connection lost")
                    break
                continue
            except WebSocketDisconnect:
                print("[server] Client disconnected")
                break
            except RuntimeError as e:
                if "disconnect" in str(e):
                    print("[server] Client disconnected")
                    break
                raise

    except WebSocketDisconnect:
        print("[server] Client disconnected (outer)")
    except Exception as e:
        print(f"[server] Session error: {e}")
        traceback.print_exc()
    finally:
        # If user was mid-turn when mic stopped, process whatever we have
        if turn_active:
            turn_active = False
            transcript = stt.get_full_transcript()
            filler_text = generator.end_session()
            stt.reset()
            print("[server] Session ending with active turn - processing pending speech...")
            try:
                await handle_turn_end(websocket, transcript, filler_text, llm, tts, send_lock)
            except Exception as e:
                print(f"[server] Failed to process pending turn: {e}")

        # Wait for any in-flight turn processing to finish
        if turn_tasks:
            print(f"[server] Waiting for {len(turn_tasks)} in-flight turn(s) to finish...")
            await asyncio.gather(*turn_tasks, return_exceptions=True)

        print("[server] Cleaning up...")
        await stt.close()
        if stt_task:
            stt_task.cancel()
            try:
                await stt_task
            except (asyncio.CancelledError, Exception):
                pass
        print(f"[server] Session ended (received {byte_count} bytes total)")


async def _safe_process_turn(websocket, transcript, filler_text, llm, tts, send_lock):
    """Wrapper with error handling for background turn processing."""
    try:
        await handle_turn_end(websocket, transcript, filler_text, llm, tts, send_lock)
    except Exception as e:
        print(f"  [ERROR] handle_turn_end: {e}")
        traceback.print_exc()


async def handle_turn_end(websocket, transcript, filler_text, llm, tts, send_lock):
    words = transcript.split()
    if len(words) < 2:
        print(f"  [SKIP] transcript too short: '{transcript}'")
        return

    print(f"  TRANSCRIPT: {transcript}")
    print(f"  FILLER: {filler_text}")

    if filler_text:
        await send_json(websocket, {"type": "filler", "text": filler_text})

    filler_audio_task = asyncio.create_task(
        tts.synthesize_filler(filler_text) if filler_text else return_silence(400)
    )
    response_task = asyncio.create_task(
        llm.generate(transcript, filler_text)
    )

    filler_audio = await filler_audio_task
    filler_faded = fade_out(filler_audio)

    async with send_lock:
        await websocket.send_bytes(filler_faded)
    print("  FILLER PLAYED")

    response_text = await response_task
    if not response_text or response_text.strip() == "":
        response_text = "I am here with you."
    print(f"  RESPONSE: {response_text}")

    await send_json(websocket, {"type": "response", "text": response_text})

    response_audio = await tts.synthesize_response(response_text)
    response_faded = fade_in(response_audio)

    async with send_lock:
        await websocket.send_bytes(response_faded)
    print("  RESPONSE PLAYED")

