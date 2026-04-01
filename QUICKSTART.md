# Quick Start Guide

Get your voice agent running in 5 minutes!

## Prerequisites

- Python 3.9 or higher
- Microphone and speakers
- OpenAI API key with Realtime API access

## Installation Steps

### 1. Navigate to Project Directory
```bash
cd /Users/carloshurtado/Documents/projects/python-voice-agent
```

### 2. Create Virtual Environment
```bash
python -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

**Note for macOS users:** If PyAudio installation fails, install PortAudio first:
```bash
brew install portaudio
pip install pyaudio
```

### 4. Configure API Key
```bash
cp .env.example .env
```

Edit `.env` and add your OpenAI API key:
```
OPENAI_API_KEY=sk-your-actual-key-here
```

### 5. Run the Voice Agent
```bash
python main.py
```

## What to Expect

1. Application connects to OpenAI Realtime API
2. Microphone starts listening
3. Just start speaking - the AI will respond with voice
4. Press `Ctrl+C` to stop

## First Test

Try saying: *"Hello, how are you today?"*

The AI should respond naturally with voice!

## Troubleshooting

### "No API key found"
- Make sure `.env` file exists
- Check the API key is correct
- Verify no extra spaces or quotes

### "No default input device"
- Check microphone is connected
- Grant microphone permissions in System Settings
- Test microphone in other apps first

### Connection errors
- Verify internet connection
- Check OpenAI service status
- Confirm API key has Realtime API access

## Project Files

- **`main.py`**: Main application entry point
- **`config.py`**: Configuration settings
- **`audio_capture.py`**: Microphone input handling
- **`audio_playback.py`**: Speaker output handling
- **`openai_client.py`**: OpenAI API integration
- **`README.md`**: Full documentation
- **`DEVELOPMENT_GUIDE.md`**: Detailed development explanation

## Next Steps

- Read `README.md` for full documentation
- Review `DEVELOPMENT_GUIDE.md` to understand how it works
- Customize settings in `config.py`
- Extend with your own features!

---

**Need help?** Check the full README.md or DEVELOPMENT_GUIDE.md for detailed information.
