"""
OpenAI Realtime API Client Module

This module manages the WebSocket connection to OpenAI's Realtime API.
It handles bidirectional streaming of audio and text data, manages
conversation state, and processes events from the API.

Key responsibilities:
- Establish and maintain WebSocket connection
- Send audio chunks to OpenAI
- Receive and process API events (audio, text, errors)
- Manage session configuration and conversation state
- Provide callbacks for audio and text responses
"""

import asyncio
import json
import base64
from typing import Optional, Callable, Dict, Any
import websockets
from websockets.client import WebSocketClientProtocol
import config


class OpenAIRealtimeClient:
    """
    Client for OpenAI's Realtime API using WebSocket connection.
    
    This class handles all communication with the OpenAI Realtime API,
    including sending audio input and receiving audio/text responses.
    
    Attributes:
        api_key (str): OpenAI API key for authentication
        model (str): Model identifier to use
        websocket (WebSocketClientProtocol): Active WebSocket connection
        audio_callback (Callable): Function to call with audio responses
        text_callback (Callable): Function to call with text responses
    """
    
    def __init__(
        self,
        api_key: str = config.OPENAI_API_KEY,
        model: str = config.MODEL
    ):
        """
        Initialize the OpenAI Realtime API client.
        
        Args:
            api_key: OpenAI API key (default from config)
            model: Model to use for responses (default from config)
            
        Raises:
            ValueError: If API key is not provided
        """
        if not api_key:
            raise ValueError("OpenAI API key is required. Set OPENAI_API_KEY in .env file.")
        
        self.api_key = api_key
        self.model = model
        self.websocket: Optional[WebSocketClientProtocol] = None
        self.audio_callback: Optional[Callable[[bytes], None]] = None
        self.text_callback: Optional[Callable[[str], None]] = None
        self.response_started_callback: Optional[Callable[[], None]] = None
        self.response_ended_callback: Optional[Callable[[], None]] = None
        self.is_connected = False
        self._receive_task: Optional[asyncio.Task] = None
        
        print(f"[OpenAIClient] Initialized with model: {model}")
    
    def set_audio_callback(self, callback: Callable[[bytes], None]) -> None:
        """
        Set callback function for audio responses.
        
        Args:
            callback: Function that receives audio bytes from OpenAI
        """
        self.audio_callback = callback
        print("[OpenAIClient] Audio callback registered")
    
    def set_text_callback(self, callback: Callable[[str], None]) -> None:
        """
        Set callback function for text responses.
        
        Args:
            callback: Function that receives text transcriptions/responses
        """
        self.text_callback = callback
        print("[OpenAIClient] Text callback registered")
    
    def set_response_started_callback(self, callback: Callable[[], None]) -> None:
        """
        Set callback function for when AI response starts.
        
        Args:
            callback: Function to call when response begins
        """
        self.response_started_callback = callback
        print("[OpenAIClient] Response started callback registered")
    
    def set_response_ended_callback(self, callback: Callable[[], None]) -> None:
        """
        Set callback function for when AI response ends.
        
        Args:
            callback: Function to call when response completes
        """
        self.response_ended_callback = callback
        print("[OpenAIClient] Response ended callback registered")
    
    async def connect(self) -> None:
        """
        Establish WebSocket connection to OpenAI Realtime API.
        
        Creates the WebSocket connection with proper authentication
        and initializes the session with configuration parameters.
        
        Raises:
            ConnectionError: If connection cannot be established
        """
        if self.is_connected:
            print("[OpenAIClient] Already connected")
            return
        
        try:
            url = f"{config.REALTIME_API_URL}?model={self.model}"
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "OpenAI-Beta": "realtime=v1"
            }
            
            print(f"[OpenAIClient] Connecting to {config.REALTIME_API_URL}...")
            self.websocket = await websockets.connect(url, extra_headers=headers)
            self.is_connected = True
            print("[OpenAIClient] WebSocket connection established")
            
            await self._initialize_session()
            
            self._receive_task = asyncio.create_task(self._receive_messages())
            print("[OpenAIClient] Started receiving messages")
            
        except Exception as e:
            print(f"[OpenAIClient] Connection error: {e}")
            self.is_connected = False
            raise ConnectionError(f"Failed to connect to OpenAI Realtime API: {e}")
    
    async def _initialize_session(self) -> None:
        """
        Initialize the session with configuration parameters.
        
        Sends a session.update event to configure the conversation
        with voice, instructions, and other parameters.
        """
        session_config = {
            "type": "session.update",
            "session": {
                "modalities": ["text", "audio"],
                "instructions": config.INSTRUCTIONS,
                "voice": config.VOICE,
                "input_audio_format": "pcm16",
                "output_audio_format": "pcm16",
                "input_audio_transcription": {
                    "model": "whisper-1"
                },
                "turn_detection": {
                    "type": "server_vad",
                    "threshold": 0.5,
                    "prefix_padding_ms": 300,
                    "silence_duration_ms": 500
                },
                "temperature": config.TEMPERATURE,
                "max_response_output_tokens": config.MAX_RESPONSE_TOKENS
            }
        }
        
        await self._send_event(session_config)
        print("[OpenAIClient] Session initialized with configuration")
    
    async def send_audio(self, audio_bytes: bytes) -> None:
        """
        Send audio data to OpenAI for processing.
        
        Encodes audio as base64 and sends it in an input_audio_buffer.append event.
        
        Args:
            audio_bytes: Raw PCM audio data
            
        Raises:
            RuntimeError: If not connected to the API
        """
        if not self.is_connected or not self.websocket:
            raise RuntimeError("Not connected to OpenAI Realtime API")
        
        try:
            audio_base64 = base64.b64encode(audio_bytes).decode('utf-8')
            
            event = {
                "type": "input_audio_buffer.append",
                "audio": audio_base64
            }
            
            await self._send_event(event)
            
        except Exception as e:
            print(f"[OpenAIClient] Error sending audio: {e}")
    
    async def _send_event(self, event: Dict[str, Any]) -> None:
        """
        Send a JSON event to the WebSocket.
        
        Args:
            event: Dictionary containing event data
        """
        if self.websocket:
            await self.websocket.send(json.dumps(event))
    
    async def _receive_messages(self) -> None:
        """
        Continuously receive and process messages from the WebSocket.
        
        This method runs in a separate task and processes all incoming
        events from the OpenAI Realtime API.
        """
        try:
            async for message in self.websocket:
                await self._handle_message(message)
        except websockets.exceptions.ConnectionClosed:
            print("[OpenAIClient] WebSocket connection closed")
            self.is_connected = False
        except Exception as e:
            print(f"[OpenAIClient] Error receiving messages: {e}")
            self.is_connected = False
    
    async def _handle_message(self, message: str) -> None:
        """
        Process incoming messages from the API.
        
        Parses JSON events and routes them to appropriate handlers
        based on event type.
        
        Args:
            message: JSON string from WebSocket
        """
        try:
            event = json.loads(message)
            event_type = event.get("type", "")
            
            if event_type == "response.audio.delta":
                await self._handle_audio_delta(event)
            
            elif event_type == "response.audio_transcript.delta":
                await self._handle_text_delta(event)
            
            elif event_type == "response.text.delta":
                await self._handle_text_delta(event)
            
            elif event_type == "input_audio_buffer.speech_started":
                print("[OpenAIClient] Speech detected")
            
            elif event_type == "input_audio_buffer.speech_stopped":
                print("[OpenAIClient] Speech ended")
            
            elif event_type == "conversation.item.input_audio_transcription.completed":
                transcript = event.get("transcript", "")
                print(f"[OpenAIClient] User said: {transcript}")
                if self.text_callback:
                    self.text_callback(f"User: {transcript}")
            
            elif event_type == "response.created":
                print("[OpenAIClient] Response started")
                if self.response_started_callback:
                    self.response_started_callback()
            
            elif event_type == "response.done":
                print("[OpenAIClient] Response completed")
                if self.response_ended_callback:
                    self.response_ended_callback()
            
            elif event_type == "error":
                error_info = event.get("error", {})
                print(f"[OpenAIClient] Error from API: {error_info}")
            
            elif event_type == "session.created":
                print("[OpenAIClient] Session created successfully")
            
            elif event_type == "session.updated":
                print("[OpenAIClient] Session updated successfully")
            
        except json.JSONDecodeError as e:
            print(f"[OpenAIClient] Failed to parse message: {e}")
        except Exception as e:
            print(f"[OpenAIClient] Error handling message: {e}")
    
    async def _handle_audio_delta(self, event: Dict[str, Any]) -> None:
        """
        Handle incoming audio data from the API.
        
        Decodes base64 audio and passes it to the audio callback.
        
        Args:
            event: Event dictionary containing audio delta
        """
        try:
            audio_base64 = event.get("delta", "")
            if audio_base64 and self.audio_callback:
                audio_bytes = base64.b64decode(audio_base64)
                self.audio_callback(audio_bytes)
        except Exception as e:
            print(f"[OpenAIClient] Error handling audio delta: {e}")
    
    async def _handle_text_delta(self, event: Dict[str, Any]) -> None:
        """
        Handle incoming text data from the API.
        
        Extracts text content and passes it to the text callback.
        
        Args:
            event: Event dictionary containing text delta
        """
        try:
            text = event.get("delta", "") or event.get("transcript", "")
            if text and self.text_callback:
                self.text_callback(text)
        except Exception as e:
            print(f"[OpenAIClient] Error handling text delta: {e}")
    
    async def disconnect(self) -> None:
        """
        Close the WebSocket connection and cleanup resources.
        
        Gracefully shuts down the connection and cancels background tasks.
        """
        print("[OpenAIClient] Disconnecting...")
        self.is_connected = False
        
        if self._receive_task:
            self._receive_task.cancel()
            try:
                await self._receive_task
            except asyncio.CancelledError:
                pass
        
        if self.websocket:
            await self.websocket.close()
            self.websocket = None
        
        print("[OpenAIClient] Disconnected")
    
    def is_connection_active(self) -> bool:
        """
        Check if the WebSocket connection is active.
        
        Returns:
            bool: True if connected, False otherwise
        """
        return self.is_connected and self.websocket is not None
