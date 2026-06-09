"""Direct Deepgram test - bypass pipeline to verify the API key and audio."""
import asyncio
import os
import struct
import wave
import math

from dotenv import load_dotenv

load_dotenv("C:\\mental-wellness-agent\\.env")

async def test():
    api_key = os.getenv("DEEPGRAM_API_KEY")
    if not api_key:
        print("No API key!")
        return
    print(f"API key: {api_key[:8]}...")

    # Create a proper speech WAV file (use a WAV file if available)
    # Generate audio that sounds more speech-like
    sample_rate = 16000
    duration = 4.0
    n_samples = int(sample_rate * duration)

    samples = []
    t = 0.0
    while t < duration:
        # Simulate speech by alternating between sound and silence
        # Syllable 1: "hel" (0-0.3s)
        # Syllable 2: "lo" (0.3-0.6s)  
        # Silence (0.6-1.0s)
        # Syllable 3: "I" (1.0-1.3s)
        # Syllable 4: "am" (1.3-1.6s)
        # Silence (1.6-2.0s)
        # Syllable 5: "here" (2.0-2.6s)
        # Silence (2.6-3.0s)
        # Fill
        
        # Simple formant synthesis for "hello I am here"
        envelope = 1.0
        f1, f2, f3 = 500, 1500, 2500  # formants
        
        if t < 0.3:
            # "h" sound
            env = 0.7
            f1, f2 = 300, 1200
        elif t < 0.5:
            # "e" sound
            env = 0.9
            f1, f2 = 400, 2000
        elif t < 0.8:
            # "l" sound
            env = 0.8
            f1, f2 = 300, 1400
        elif t < 1.0:
            # "o" sound
            env = 0.9
            f1, f2 = 500, 900
        elif t < 1.2:
            # pause
            env = 0.05
        elif t < 1.5:
            # "I" sound  
            env = 0.9
            f1, f2 = 300, 2300
        elif t < 1.7:
            # "am" sound
            env = 0.8
            f1, f2 = 700, 1200
        elif t < 2.0:
            # pause
            env = 0.05
        elif t < 2.3:
            # "h" sound
            env = 0.7
            f1, f2 = 300, 1200
        elif t < 2.8:
            # "ere" sound
            env = 0.8
            f1, f2 = 500, 1800
        else:
            # trailing
            env = 0.1 * (1 - (t - 2.8) / 1.2)
        
        # Generate with formants and harmonics
        val = 0
        for h in range(1, 5):
            amp = 1.0 / h
            freq = f1 * h
            val += amp * math.sin(2 * math.pi * freq * t)
            freq = f2 * h
            val += amp * 0.5 * math.sin(2 * math.pi * freq * t)
        
        # Add pitch
        pitch = 120  # Hz
        val += 2.0 * math.sin(2 * math.pi * pitch * t)
        
        val *= env * 0.3
        val = max(-1, min(1, val))
        samples.append(int(val * 0.7 * 32767))
        t += 1.0 / sample_rate

    # Write WAV
    wav_path = os.path.join(os.environ["TEMP"], "speech_test.wav")
    with wave.open(wav_path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack("<" + "h" * len(samples), *samples))
    print(f"WAV created: {len(samples)} samples, {len(samples)*2} bytes")

    # Now test with the Deepgram SDK directly
    from deepgram import DeepgramClient
    from deepgram import LiveOptions, LiveTranscriptionEvents
    
    client = DeepgramClient(api_key=api_key)
    
    options = LiveOptions(
        model="nova-3",
        encoding="linear16",
        sample_rate=sample_rate,
        channels=1,
        interim_results=True,
        punctuate=True,
    )
    
    results = []
    
    async def on_message(_, result, **kwargs):
        sentence = result.channel.alternatives[0].transcript
        if len(sentence) > 0:
            is_final = result.is_final
            tag = "FINAL" if is_final else "PARTIAL"
            print(f"[{tag}] {sentence}")
            results.append((tag, sentence))
    
    async def on_metadata(_, metadata, **kwargs):
        print(f"[META] {metadata}")
        
    async def on_error(_, error, **kwargs):
        print(f"[ERROR] {error}")
    
    dg_conn = client.listen.asyncwebsocket.v("1")
    
    dg_conn.on(LiveTranscriptionEvents.Transcript, on_message)
    dg_conn.on(LiveTranscriptionEvents.Metadata, on_metadata)
    dg_conn.on(LiveTranscriptionEvents.Error, on_error)
    
    print("Connecting to Deepgram...")
    if await dg_conn.start(options):
        print("Connected!")
        
        # Send audio in chunks
        chunk_size = 3200  # 100ms
        for i in range(0, len(samples) * 2, chunk_size):
            chunk = struct.pack("<" + "h" * min(chunk_size // 2, len(samples) - i // 2), *samples[i // 2:i // 2 + chunk_size // 2])
            dg_conn.send(chunk)
            await asyncio.sleep(0.05)
        
        print("Audio sent, waiting for results...")
        await asyncio.sleep(5)
        
        # Send finalize
        dg_conn.finalize()
        await asyncio.sleep(3)
        
        print(f"\nResults: {len(results)}")
        for tag, sentence in results:
            print(f"  {tag}: {sentence}")
        
        dg_conn.finish()
    else:
        print("Failed to connect!")

asyncio.run(test())
