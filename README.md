# 🧠 Mental Wellness Voice Agent

A real-time voice-powered mental wellness companion that listens to you, understands your emotions, and responds with empathy — using state-of-the-art AI speech and language models.

## ✨ Features

- 🎙️ **Real-time voice input** — Speaks to you naturally using your mic
- 🔊 **Audio output device selection** — Choose between Bluetooth earbuds or system speakers
- 💬 **Chat-style conversation view** — Full scrolling history of your conversation
- 🤖 **Empathetic AI responses** — Powered by Groq LLM, tuned for mental wellness
- ⚡ **Low-latency filler phrases** — Immediate audio feedback while the AI thinks
- 🎤 **Smart mic selector** — Auto-detects and selects best microphone

## 🛠️ Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python, FastAPI, WebSockets |
| Speech-to-Text | Deepgram |
| LLM | Groq (Llama 3) |
| Text-to-Speech | Cartesia |
| Frontend | Vanilla HTML/CSS/JS |

## 🚀 Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/YOUR_REPO_NAME.git
cd YOUR_REPO_NAME
```

### 2. Create a virtual environment

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Mac/Linux
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Set up environment variables

```bash
cp .env.example .env
```

Open `.env` and fill in your API keys:

| Key | Where to get it |
|-----|----------------|
| `DEEPGRAM_API_KEY` | [deepgram.com](https://deepgram.com) |
| `GROQ_API_KEY` | [console.groq.com](https://console.groq.com) |
| `CARTESIA_API_KEY` | [cartesia.ai](https://cartesia.ai) |
| `CARTESIA_VOICE_ID` | From your Cartesia dashboard |

### 5. Run the server

```bash
python main.py
```

Then open your browser at **http://localhost:8765**

## 📁 Project Structure

```
├── main.py              # App entry point
├── server.py            # WebSocket server & AI pipeline
├── static/
│   └── index.html       # Frontend (chat UI + mic/speaker controls)
├── prompts/
│   ├── response_prompt.txt   # System prompt for LLM responses
│   └── filler_prompt.txt     # Prompt for filler phrases
├── requirements.txt     # Python dependencies
├── .env.example         # Environment variable template
└── .gitignore
```

## 💡 How It Works

1. User speaks → captured by browser mic → streamed as PCM audio to backend
2. Backend sends audio to **Deepgram** for real-time transcription
3. On speech end, **Cartesia** speaks a quick filler phrase ("I hear you...")
4. **Groq LLM** generates an empathetic response using the conversation history
5. Response is spoken back via **Cartesia TTS** through the selected speaker

## 📄 License

MIT — feel free to use and build on this project.
