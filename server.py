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
# How long after last speech activity to force-trigger turn end
# if Deepgram's UtteranceEnd hasn't fired (seconds)
SILENCE_TIMEOUT = 2.2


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
    try:
        await websocket.send_text(json.dumps(data))
    except Exception:
        pass  # client may have disconnected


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
    conversation_history = []            # track full conversation for multi-turn

    # ── Barge-in / interruption state ──
    interrupt_event = asyncio.Event()    # set when user barges in during playback
    client_barge_in_enabled = True       # toggleable by client
    session_state = {
        "is_agent_speaking": False,
        "last_agent_response": ""
    }
    current_turn_task = None             # reference to the active turn task

    # ── Silence watchdog: force turn end if Deepgram UtteranceEnd doesn't fire ──
    last_speech_time = 0.0
    silence_watchdog_task = None

    async def _silence_watchdog():
        """Polls for silence. If turn_active and no speech for SILENCE_TIMEOUT,
           force-trigger turn end."""
        nonlocal turn_active
        while True:
            await asyncio.sleep(0.5)
            if not turn_active:
                continue
            if last_speech_time == 0.0:
                continue
            elapsed = asyncio.get_event_loop().time() - last_speech_time
            if elapsed >= SILENCE_TIMEOUT:
                print(f"\n=== SILENCE WATCHDOG: {elapsed:.1f}s since last speech, forcing turn end ===")
                await _do_turn_end()

    def _trigger_barge_in():
        """Called when user starts speaking while agent is playing TTS."""
        if not session_state["is_agent_speaking"]:
            return False
        print("\n=== BARGE-IN: User interrupted agent ===")
        interrupt_event.set()
        session_state["is_agent_speaking"] = False
        # Cancel the current turn task if it's still running
        if current_turn_task and not current_turn_task.done():
            current_turn_task.cancel()
            print("  [barge-in] Cancelled in-flight turn task")
        # Notify client to stop playback
        asyncio.create_task(send_json(websocket, {"type": "barge_in"}))
        return True

    async def _do_turn_end():
        """Shared logic for ending a turn — called by UtteranceEnd OR silence watchdog."""
        nonlocal turn_active, last_speech_time, current_turn_task
        if not turn_active:
            return
        turn_active = False
        last_speech_time = 0.0
        print("\n=== USER STOPPED SPEAKING ===")

        # ── Snapshot state NOW, before recv loop continues ──
        transcript = stt.get_full_transcript()
        filler_text = generator.end_session()
        stt.reset()

        # ── Build interrupted context if this was a barge-in ──
        interrupted_context = ""
        if interrupt_event.is_set() and session_state["last_agent_response"]:
            interrupted_context = session_state["last_agent_response"]
            interrupt_event.clear()
            print(f"  [barge-in context] Agent was saying: '{interrupted_context[:60]}...'")

        # ── Fire-and-forget: don't block the recv loop ──
        task = asyncio.create_task(
            _safe_process_turn(websocket, transcript, filler_text, llm, tts,
                               send_lock, conversation_history, interrupted_context, session_state)
        )
        current_turn_task = task
        turn_tasks.append(task)
        task.add_done_callback(lambda t: turn_tasks.remove(t) if t in turn_tasks else None)

    async def on_partial_received(text: str):
        nonlocal last_speech_time
        last_speech_time = asyncio.get_event_loop().time()
        print(f"  [STT partial] {text}")
        await send_json(websocket, {"type": "partial", "text": text})
        
        # Trigger barge-in if agent is speaking, we have actual text, and client has enabled it
        if session_state["is_agent_speaking"] and text.strip() and client_barge_in_enabled:
            _trigger_barge_in()
            
        if turn_active:
            await generator.on_partial(text)

    async def on_final_received(text: str):
        nonlocal last_speech_time
        last_speech_time = asyncio.get_event_loop().time()
        print(f"  [STT final] {text}")

    async def on_speech_started():
        nonlocal turn_active, last_speech_time
        last_speech_time = asyncio.get_event_loop().time()
        # Do NOT trigger barge-in on raw SpeechStarted event anymore to avoid echo false-triggers.
        # Barge-in will be triggered by client volume detection or server-side partial text transcription.
        if not turn_active:
            turn_active = True
            generator.begin_session()
            print("\n=== USER STARTED SPEAKING ===")

    async def on_utterance_end():
        print("[stt] UtteranceEnd => triggering turn end")
        await _do_turn_end()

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

    # Start the silence watchdog
    silence_watchdog_task = asyncio.create_task(_silence_watchdog())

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
                    try:
                        parsed = json.loads(text)
                        if parsed.get("type") == "barge_in":
                            print("[server] Client barge-in signal received")
                            _trigger_barge_in()
                            continue
                        elif parsed.get("type") == "toggle_barge_in":
                            enabled = parsed.get("enabled", True)
                            client_barge_in_enabled = enabled
                            print(f"[server] Client barge-in toggle: {enabled}")
                            continue
                    except (json.JSONDecodeError, AttributeError):
                        pass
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
        if silence_watchdog_task:
            silence_watchdog_task.cancel()
            try:
                await silence_watchdog_task
            except asyncio.CancelledError:
                pass

        if turn_active:
            turn_active = False
            transcript = stt.get_full_transcript()
            filler_text = generator.end_session()
            stt.reset()
            print("[server] Session ending with active turn - processing pending speech...")
            try:
                await handle_turn_end(websocket, transcript, filler_text, llm, tts,
                                      send_lock, conversation_history, "", session_state)
            except Exception as e:
                print(f"[server] Failed to process pending turn: {e}")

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


async def _safe_process_turn(websocket, transcript, filler_text, llm, tts,
                              send_lock, conversation_history,
                              interrupted_context="", session_state=None):
    """Wrapper with error handling for background turn processing."""
    try:
        await handle_turn_end(websocket, transcript, filler_text, llm, tts,
                              send_lock, conversation_history,
                              interrupted_context=interrupted_context, session_state=session_state)
    except asyncio.CancelledError:
        print("  [CANCELLED] Turn processing cancelled (barge-in)")
        if session_state:
            session_state["is_agent_speaking"] = False
    except Exception as e:
        print(f"  [ERROR] handle_turn_end: {e}")
        traceback.print_exc()
        if session_state:
            session_state["is_agent_speaking"] = False


async def handle_turn_end(websocket, transcript, filler_text, llm, tts,
                           send_lock, conversation_history,
                           interrupted_context="", session_state=None):
    words = transcript.split()
    if len(words) < 2:
        print(f"  [SKIP] transcript too short: '{transcript}'")
        return

    # Immediately notify client of the finalized user transcript
    await send_json(websocket, {"type": "user_final", "text": transcript})

    print(f"  TRANSCRIPT: {transcript}")
    print(f"  FILLER: {filler_text}")
    if interrupted_context:
        print(f"  INTERRUPTED CONTEXT: {interrupted_context[:80]}...")

    if filler_text:
        await send_json(websocket, {"type": "filler", "text": filler_text})

    # Build user message with barge-in context
    user_message = transcript
    if interrupted_context:
        conversation_history.append({"role": "assistant", "content": interrupted_context + "..."})
        print(f"  [context] Added interrupted response to history")

    filler_audio_task = asyncio.create_task(
        tts.synthesize_filler(filler_text) if filler_text else return_silence(400)
    )

    filler_audio = await filler_audio_task
    filler_faded = fade_out(filler_audio)

    async with send_lock:
        if session_state:
            session_state["is_agent_speaking"] = True
        await websocket.send_bytes(filler_faded)
    print("  FILLER PLAYED")

    # ── Stream response sentence-by-sentence ──
    # Text and voice arrive at the client together for each sentence
    full_response = ""
    first_sentence = True

    async for sentence in llm.generate_sentences(user_message, filler_text, conversation_history):
        print(f"  SENTENCE: {sentence}")

        # Synthesize TTS for this sentence
        audio = await tts.synthesize_response(sentence)
        if first_sentence:
            audio = fade_in(audio)
            first_sentence = False

        # Send text right before audio — they arrive at the client together
        await send_json(websocket, {"type": "response_chunk", "text": sentence})
        if session_state:
            session_state["last_agent_response"] = (full_response + " " + sentence).strip()
            session_state["is_agent_speaking"] = True
        async with send_lock:
            await websocket.send_bytes(audio)

        full_response += sentence + " "

    # Fallback if no sentences were generated
    if not full_response.strip():
        fallback = "I am here with you."
        audio = await tts.synthesize_response(fallback)
        audio = fade_in(audio)
        await send_json(websocket, {"type": "response_chunk", "text": fallback})
        if session_state:
            session_state["last_agent_response"] = fallback
            session_state["is_agent_speaking"] = True
        async with send_lock:
            await websocket.send_bytes(audio)
        full_response = fallback

    response_text = full_response.strip()

    # Signal response streaming is complete
    await send_json(websocket, {"type": "response_done"})
    if session_state:
        session_state["is_agent_speaking"] = False

    # Track conversation history for multi-turn context
    conversation_history.append({"role": "user", "content": transcript})
    conversation_history.append({"role": "assistant", "content": response_text})
    if len(conversation_history) > 20:
        conversation_history[:] = conversation_history[-20:]

    print(f"  FULL RESPONSE: {response_text}")
    print("  RESPONSE PLAYED")
