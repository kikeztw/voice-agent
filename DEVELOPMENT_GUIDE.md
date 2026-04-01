# Development Guide: Building a Voice Agent with OpenAI Realtime API

This document provides a detailed, step-by-step guide on how the voice agent was built, explaining each component, design decision, and implementation detail.

## Table of Contents

1. [Overview](#overview)
2. [Initial Setup](#initial-setup)
3. [Step 1: Audio Capture Implementation](#step-1-audio-capture-implementation)
4. [Step 2: OpenAI Realtime API Integration](#step-2-openai-realtime-api-integration)
5. [Step 3: Audio Playback Implementation](#step-3-audio-playback-implementation)
6. [Step 4: Main Orchestrator](#step-4-main-orchestrator)
7. [Testing and Debugging](#testing-and-debugging)
8. [Common Issues and Solutions](#common-issues-and-solutions)

---

## Overview

### What We're Building

A real-time voice agent that:
- Captures audio from your microphone
- Streams it to OpenAI's Realtime API
- Receives voice responses
- Plays them back through your speakers
- All with minimal latency for natural conversation

### Architecture Design

```
┌─────────────┐         ┌──────────────┐         ┌─────────────┐
│ Microphone  │────────▶│ AudioCapture │────────▶│   OpenAI    │
│             │         │   (PyAudio)  │         │ Realtime API│
└─────────────┘         └──────────────┘         └─────────────┘
                                                          │
                                                          ▼
┌─────────────┐         ┌──────────────┐         ┌─────────────┐
│  Speakers   │◀────────│AudioPlayback │◀────────│  Response   │
│             │         │   (PyAudio)  │         │   (Audio)   │
└─────────────┘         └──────────────┘         └─────────────┘
```

### Technology Stack

- **Python 3.9+**: Core language
- **PyAudio**: Audio I/O handling
- **Websockets**: Real-time bidirectional communication
- **OpenAI Python SDK**: API integration helpers
- **python-dotenv**: Environment variable management

---

## Initial Setup

### Step 1: Create Project Structure

First, we set up the project directory and essential configuration files.

**Files Created:**
- `README.md`: User-facing documentation
- `requirements.txt`: Python dependencies
- `.env.example`: Template for environment variables
- `.gitignore`: Version control ignore rules
- `config.py`: Centralized configuration

**Why This Structure?**
- **Separation of concerns**: Each file has a specific purpose
- **Easy configuration**: All settings in one place
- **Security**: API keys kept in `.env` (gitignored)
- **Maintainability**: Clear project organization

### Step 2: Configuration Module (`config.py`)

The configuration module centralizes all settings:

```python
SAMPLE_RATE = 24000  # Required by OpenAI Realtime API
CHANNELS = 1         # Mono audio
CHUNK_SIZE = 4096    # Balance between latency and performance
MODEL = "gpt-4o-realtime-preview-2024-12-17"
```

**Key Design Decisions:**

1. **Sample Rate (24000 Hz)**: 
   - Required by OpenAI Realtime API
   - Good balance between quality and bandwidth

2. **Mono Audio (1 channel)**:
   - Sufficient for voice
   - Reduces bandwidth by 50% vs stereo

3. **Chunk Size (4096)**:
   - Larger = more efficient, but higher latency
   - Smaller = lower latency, but more overhead
   - 4096 is a sweet spot for real-time conversation

---

## Step 1: Audio Capture Implementation

### Component: `audio_capture.py`

This module captures audio from your microphone using PyAudio.

### Key Classes and Methods

#### `AudioCapture` Class

**Purpose**: Manage microphone input and stream audio chunks

**Core Methods:**

1. **`__init__()`**: Initialize PyAudio and configure audio parameters
2. **`set_callback()`**: Register callback for captured audio
3. **`start_stream()`**: Begin capturing audio
4. **`stop_stream()`**: Stop capturing and cleanup
5. **`_audio_callback_wrapper()`**: Internal PyAudio callback

### Implementation Details

#### Audio Format
```python
format=pyaudio.paInt16  # 16-bit PCM
```
- **PCM16**: Standard for voice applications
- **16-bit**: Good quality/size ratio
- **Uncompressed**: Real-time processing without decode delay

#### Callback Pattern
```python
def set_callback(self, callback: Callable[[bytes], None]) -> None:
    self.audio_callback = callback
```

**Why callbacks?**
- **Non-blocking**: Doesn't pause the main thread
- **Real-time**: Audio processed as it arrives
- **Decoupled**: AudioCapture doesn't need to know what happens with the audio

#### Threading Model

PyAudio uses its own internal thread for audio capture:
```python
stream_callback=self._audio_callback_wrapper
```

This is called automatically by PyAudio's audio thread, ensuring:
- Low latency
- Consistent timing
- No blocking of main application

### Error Handling

```python
try:
    self.stream = self.pyaudio.open(...)
except Exception as e:
    print(f"[AudioCapture] Error starting stream: {e}")
    raise
```

**Why raise after logging?**
- User sees friendly error message
- Calling code can handle error appropriately
- Application doesn't continue in broken state

---

## Step 2: OpenAI Realtime API Integration

### Component: `openai_client.py`

This module manages the WebSocket connection to OpenAI's Realtime API.

### OpenAI Realtime API Overview

**What is it?**
- WebSocket-based API for low-latency voice conversations
- Supports bidirectional streaming
- Handles both audio and text
- Includes automatic speech detection

**Key Features:**
- **Server VAD**: Voice Activity Detection on server side
- **Streaming responses**: Audio arrives as it's generated
- **Transcriptions**: Get text of what was said
- **Function calling**: Can call functions during conversation (advanced)

### WebSocket Communication

#### Connection Flow

```
1. Client opens WebSocket to wss://api.openai.com/v1/realtime
2. Client sends session.update with configuration
3. Client streams audio with input_audio_buffer.append
4. Server detects speech and processes
5. Server streams back response with response.audio.delta
6. Repeat steps 3-5 for continuous conversation
```

#### Event Types

**Client → Server:**
- `session.update`: Configure the session
- `input_audio_buffer.append`: Send audio chunk
- `input_audio_buffer.commit`: Force processing
- `response.create`: Request a response

**Server → Client:**
- `session.created`: Confirmation of session
- `input_audio_buffer.speech_started`: Speech detected
- `input_audio_buffer.speech_stopped`: Silence detected
- `response.audio.delta`: Audio response chunk
- `response.audio_transcript.delta`: Text of AI response
- `conversation.item.input_audio_transcription.completed`: User's speech transcribed
- `response.done`: Response complete
- `error`: Error occurred

### Implementation Details

#### Session Configuration

```python
session_config = {
    "type": "session.update",
    "session": {
        "modalities": ["text", "audio"],
        "voice": "alloy",
        "input_audio_format": "pcm16",
        "output_audio_format": "pcm16",
        "turn_detection": {
            "type": "server_vad",
            "threshold": 0.5,
            "silence_duration_ms": 500
        }
    }
}
```

**Key Parameters Explained:**

1. **`modalities`**: What types of I/O to use
   - `["text", "audio"]`: Both voice and text
   - Could be just `["text"]` for text-only

2. **`voice`**: AI voice character
   - Options: `alloy`, `echo`, `fable`, `onyx`, `nova`, `shimmer`
   - Each has different tone/style

3. **`turn_detection`**: When to process speech
   - `server_vad`: Server detects when you stop talking
   - `threshold`: How sensitive (0.0-1.0)
   - `silence_duration_ms`: How long to wait after speech

#### Audio Streaming

```python
async def send_audio(self, audio_bytes: bytes) -> None:
    audio_base64 = base64.b64encode(audio_bytes).decode('utf-8')
    event = {
        "type": "input_audio_buffer.append",
        "audio": audio_base64
    }
    await self._send_event(event)
```

**Why base64 encoding?**
- WebSocket sends text/JSON
- Binary audio needs encoding for JSON
- Base64 is standard for binary-in-JSON
- ~33% overhead, but necessary

#### Async Message Handling

```python
async def _receive_messages(self) -> None:
    async for message in self.websocket:
        await self._handle_message(message)
```

**Why async/await?**
- Non-blocking I/O
- Can send and receive simultaneously
- Efficient for network operations
- Natural for WebSocket streaming

#### Callback Architecture

```python
def set_audio_callback(self, callback: Callable[[bytes], None]) -> None:
    self.audio_callback = callback

def set_text_callback(self, callback: Callable[[str], None]) -> None:
    self.text_callback = callback
```

**Benefits:**
- Loose coupling between components
- Easy to swap implementations
- Testable in isolation

---

## Step 3: Audio Playback Implementation

### Component: `audio_playback.py`

This module plays audio responses through your speakers.

### Design Challenges

**Challenge 1: Streaming Playback**
- Audio arrives in small chunks over time
- Can't wait for complete response before playing
- Need to start playing while still receiving

**Solution: Queue-Based Playback**
```python
self.audio_queue: queue.Queue = queue.Queue()
```

**Challenge 2: Thread Safety**
- PyAudio runs in its own thread
- Main thread adds to queue
- Playback thread reads from queue

**Solution: Thread-Safe Queue**
- Python's `queue.Queue` is thread-safe
- No need for manual locking

### Implementation Details

#### Playback Loop

```python
def _playback_loop(self) -> None:
    while not self._stop_event.is_set():
        try:
            audio_chunk = self.audio_queue.get(timeout=0.1)
            if self.stream and audio_chunk:
                self.stream.write(audio_chunk)
            self.audio_queue.task_done()
        except queue.Empty:
            continue
```

**How it works:**
1. Continuously checks queue for audio
2. Timeout (0.1s) allows checking stop event
3. Writes audio directly to PyAudio stream
4. `task_done()` marks chunk as processed

#### Queue Management

```python
def clear_queue(self) -> None:
    while not self.audio_queue.empty():
        self.audio_queue.get_nowait()
        self.audio_queue.task_done()
```

**Use cases:**
- User interrupts with new speech
- Want to stop current response
- Clear backlog before shutdown

---

## Step 4: Main Orchestrator

### Component: `main.py`

This is the heart of the application, coordinating all components.

### VoiceAgent Class

#### Initialization

```python
def __init__(self):
    self.audio_capture = AudioCapture()
    self.audio_playback = AudioPlayback()
    self.openai_client = OpenAIRealtimeClient()
    self._setup_callbacks()
```

**Dependency injection pattern:**
- Components created in `__init__`
- Configured with callbacks
- Loosely coupled but coordinated

#### Callback Setup

```python
def _setup_callbacks(self) -> None:
    self.audio_capture.set_callback(self._on_audio_captured)
    self.openai_client.set_audio_callback(self._on_audio_response)
    self.openai_client.set_text_callback(self._on_text_response)
```

**Data flow:**
```
Microphone → _on_audio_captured → OpenAI
OpenAI → _on_audio_response → Speakers
OpenAI → _on_text_response → Console
```

#### Async Coordination

```python
def _on_audio_captured(self, audio_bytes: bytes) -> None:
    if self.is_running:
        asyncio.create_task(self.openai_client.send_audio(audio_bytes))
```

**Why `create_task()`?**
- Called from sync context (PyAudio callback)
- Need to execute async function
- `create_task()` schedules async work
- Doesn't block the audio thread

### Startup Sequence

```python
async def start(self) -> None:
    await self.openai_client.connect()      # 1. Connect to API
    self.audio_playback.start()              # 2. Start playback
    self.audio_capture.start_stream()        # 3. Start capture
    await self._keep_alive()                 # 4. Keep running
```

**Order matters:**
1. **OpenAI first**: Need connection before sending audio
2. **Playback second**: Ready to play before responses arrive
3. **Capture last**: Start listening after everything ready

### Graceful Shutdown

```python
async def stop(self) -> None:
    self.is_running = False
    self.audio_capture.stop_stream()    # 1. Stop capturing
    await self.openai_client.disconnect() # 2. Disconnect
    self.audio_playback.stop()          # 3. Stop playback
    # 4. Cleanup resources
```

**Reverse order:**
- Stop new input first
- Close network connection
- Stop output last
- Clean up resources

---

## Testing and Debugging

### Manual Testing Checklist

1. **Environment Setup**
   ```bash
   ✓ Virtual environment activated
   ✓ Dependencies installed
   ✓ .env file with valid API key
   ```

2. **Audio Devices**
   ```bash
   ✓ Microphone connected and working
   ✓ Speakers/headphones connected
   ✓ OS permissions granted
   ```

3. **Basic Functionality**
   ```bash
   ✓ Application starts without errors
   ✓ Connects to OpenAI API
   ✓ Microphone captures audio
   ✓ AI responds with voice
   ```

4. **Conversation Quality**
   ```bash
   ✓ Low latency (< 2 seconds)
   ✓ Clear audio quality
   ✓ Natural conversation flow
   ✓ Proper turn-taking
   ```

### Debugging Tips

#### Problem: "No API key found"
```bash
# Check .env file exists
ls -la .env

# Check contents (safely)
cat .env | grep OPENAI_API_KEY
```

#### Problem: "No default input device"
```python
# List available audio devices
import pyaudio
p = pyaudio.PyAudio()
for i in range(p.get_device_count()):
    print(p.get_device_info_by_index(i))
```

#### Problem: High latency
- Check internet speed
- Reduce `CHUNK_SIZE` in config.py
- Check CPU usage
- Try different OpenAI voice

#### Problem: Poor audio quality
- Increase `SAMPLE_RATE` (if supported)
- Check microphone settings
- Reduce background noise
- Use headphones to prevent echo

---

## Common Issues and Solutions

### 1. WebSocket Connection Errors

**Symptom:** "Connection failed" or "WebSocket closed"

**Possible causes:**
- Invalid API key
- No Realtime API access
- Network issues
- Firewall blocking WebSocket

**Solutions:**
```bash
# Verify API key
echo $OPENAI_API_KEY

# Test network connectivity
ping api.openai.com

# Check firewall settings
```

### 2. Audio Device Errors

**Symptom:** "IOError: No default input device"

**Solutions:**
- Check microphone is plugged in
- Grant microphone permissions (System Settings → Privacy)
- Try specifying device explicitly in PyAudio
- Restart audio service

### 3. Import Errors

**Symptom:** "ModuleNotFoundError: No module named 'pyaudio'"

**Solutions:**
```bash
# Ensure virtual environment is activated
source venv/bin/activate

# Reinstall dependencies
pip install -r requirements.txt

# For PyAudio on Mac:
brew install portaudio
pip install pyaudio
```

### 4. Async/Await Issues

**Symptom:** "RuntimeError: Event loop is closed"

**Cause:** Mixing sync and async code incorrectly

**Solution:** Always use `asyncio.run()` or `create_task()` properly

### 5. Base64 Encoding Errors

**Symptom:** Audio sounds distorted or doesn't play

**Cause:** Incorrect encoding/decoding

**Check:**
```python
# Verify audio format
print(f"Audio bytes: {len(audio_bytes)}")
print(f"Base64 length: {len(base64_string)}")
# Base64 should be ~1.33x larger
```

---

## Performance Optimization

### Current Performance

- **Latency**: ~1-2 seconds end-to-end
- **Memory**: ~50-100 MB
- **CPU**: ~10-20% on modern hardware
- **Bandwidth**: ~50-100 KB/s

### Optimization Opportunities

1. **Reduce Chunk Size**
   - Lower latency but more overhead
   - Experiment with values

2. **Adjust VAD Settings**
   - Lower `silence_duration_ms` for faster responses
   - Higher `threshold` to reduce false triggers

3. **Connection Pooling**
   - Keep WebSocket alive between conversations
   - Avoid reconnection overhead

4. **Buffer Management**
   - Optimize queue sizes
   - Implement jitter buffer for smoother playback

---

## Next Steps and Extensions

### Possible Enhancements

1. **Voice Activity Detection (VAD) on Client**
   - Only send audio when speaking
   - Reduce bandwidth and costs

2. **Conversation History**
   - Store conversation context
   - Allow reviewing past exchanges

3. **Function Calling**
   - Enable AI to call functions
   - Integrate with external APIs

4. **Multi-language Support**
   - Detect and respond in user's language
   - Configure in session settings

5. **GUI Interface**
   - Visual feedback for audio levels
   - Button controls for start/stop
   - Transcript display

6. **Cloud Deployment**
   - Deploy as web service
   - Multiple concurrent users
   - WebRTC for browser audio

---

## Conclusion

This voice agent demonstrates the power of OpenAI's Realtime API for building natural voice interfaces. The modular architecture makes it easy to understand, test, and extend.

### Key Takeaways

1. **Modular Design**: Each component has a single responsibility
2. **Async I/O**: Essential for real-time streaming
3. **Callback Pattern**: Enables loose coupling
4. **Error Handling**: Robust error handling throughout
5. **Documentation**: Comprehensive docs for maintainability

### Learning Resources

- [OpenAI Realtime API Docs](https://platform.openai.com/docs/guides/realtime)
- [PyAudio Documentation](https://people.csail.mit.edu/hubert/pyaudio/docs/)
- [Python Asyncio Tutorial](https://docs.python.org/3/library/asyncio.html)
- [WebSocket Protocol](https://websockets.readthedocs.io/)

---

**Happy coding! 🎉**
