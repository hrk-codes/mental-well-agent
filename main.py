import os
import sys
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

load_dotenv()

from server import handle_session

app = FastAPI()

app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
@app.get("/index.html")
async def index():
    return FileResponse("static/index.html")


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    print("\n=== NEW WEBSOCKET CONNECTION ===", flush=True)
    try:
        await handle_session(websocket)
    except WebSocketDisconnect:
        print("[main] Client disconnected")
    except Exception as e:
        print(f"[main] Unhandled session error: {e}")
        import traceback
        traceback.print_exc()
    print("[main] WebSocket session ended\n")


@app.websocket("/echo")
async def echo_endpoint(websocket: WebSocket):
    await websocket.accept()
    print("\n=== ECHO CONNECTION ===")
    try:
        while True:
            msg = await websocket.receive_text()
            print(f"[echo] received: {msg}")
            await websocket.send_text(f"echo: {msg}")
    except WebSocketDisconnect:
        print("[echo] Client disconnected")
    except Exception as e:
        print(f"[echo] Error: {e}")
    print("[echo] session ended\n")


@app.get("/health")
async def health():
    return {"status": "ok"}


if __name__ == "__main__":
    port = int(os.getenv("PORT", 8765))
    print(f"Starting on port {port}")
    print(f"DEEPGRAM_API_KEY set: {bool(os.getenv('DEEPGRAM_API_KEY'))}")
    print(f"GROQ_API_KEY set: {bool(os.getenv('GROQ_API_KEY'))}")
    print(f"CARTESIA_API_KEY set: {bool(os.getenv('CARTESIA_API_KEY'))}")
    uvicorn.run(app, host="0.0.0.0", port=port)
