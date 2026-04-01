"""
Main Voice Agent Orchestrator

This is the main entry point for the voice agent application.
It coordinates all components (audio capture, OpenAI client, and audio playback)
to create a seamless real-time voice conversation experience.

The orchestrator:
1. Initializes all system components
2. Establishes connection to OpenAI Realtime API
3. Starts audio capture from microphone
4. Routes audio to OpenAI and responses to speakers
5. Handles graceful shutdown on user interrupt

Usage:
    python main.py

Requirements:
    - Valid OPENAI_API_KEY in .env file
    - Microphone and speakers connected
    - Internet connection
"""

import asyncio
import signal
import sys
from audio_capture import AudioCapture
from audio_playback import AudioPlayback
from openai_client import OpenAIRealtimeClient
import config


class VoiceAgent:
    """
    Main voice agent orchestrator that coordinates all components.
    
    This class manages the lifecycle of the voice agent application,
    coordinating audio capture, OpenAI communication, and audio playback.
    
    Attributes:
        audio_capture (AudioCapture): Microphone input handler
        audio_playback (AudioPlayback): Speaker output handler
        openai_client (OpenAIRealtimeClient): OpenAI API client
    """
    
    def __init__(self):
        """Initialize all voice agent components."""
        print("\n" + "="*60)
        print("🎙️  Voice Agent with OpenAI Realtime API")
        print("="*60 + "\n")
        
        print("[VoiceAgent] Initializing components...")
        
        self.audio_capture = AudioCapture(
            sample_rate=config.SAMPLE_RATE,
            channels=config.CHANNELS,
            chunk_size=config.CHUNK_SIZE
        )
        
        self.audio_playback = AudioPlayback(
            sample_rate=config.SAMPLE_RATE,
            channels=config.CHANNELS,
            chunk_size=config.CHUNK_SIZE
        )
        
        self.openai_client = OpenAIRealtimeClient(
            api_key=config.OPENAI_API_KEY,
            model=config.MODEL
        )
        
        self.is_running = False
        self.loop = None
        self._setup_callbacks()
        
        print("[VoiceAgent] All components initialized\n")
    
    def _setup_callbacks(self) -> None:
        """
        Set up callback functions between components.
        
        Establishes the data flow:
        - Audio capture sends to OpenAI client
        - OpenAI client sends audio responses to playback
        - OpenAI client sends text to console
        - Response lifecycle controls microphone muting
        """
        self.audio_capture.set_callback(self._on_audio_captured)
        
        self.openai_client.set_audio_callback(self._on_audio_response)
        
        self.openai_client.set_text_callback(self._on_text_response)
        
        self.openai_client.set_response_started_callback(self._on_response_started)
        
        self.openai_client.set_response_ended_callback(self._on_response_ended)
        
        print("[VoiceAgent] Callbacks configured")
    
    def _on_audio_captured(self, audio_bytes: bytes) -> None:
        """
        Handle audio captured from microphone.
        
        This callback is invoked by AudioCapture when new audio is available.
        It forwards the audio to the OpenAI client for processing.
        
        Args:
            audio_bytes: Raw PCM audio from microphone
        """
        if self.is_running and self.loop:
            asyncio.run_coroutine_threadsafe(
                self.openai_client.send_audio(audio_bytes),
                self.loop
            )
    
    def _on_audio_response(self, audio_bytes: bytes) -> None:
        """
        Handle audio response from OpenAI.
        
        This callback is invoked when OpenAI sends audio data.
        It forwards the audio to the playback system.
        
        Args:
            audio_bytes: Raw PCM audio from OpenAI
        """
        if self.is_running:
            self.audio_playback.play_audio(audio_bytes)
    
    def _on_text_response(self, text: str) -> None:
        """
        Handle text response from OpenAI.
        
        This callback is invoked when OpenAI sends text (transcriptions
        or text responses). It displays the text in the console.
        
        Args:
            text: Text content from OpenAI
        """
        if text.strip():
            print(f"💬 {text}")
    
    def _on_response_started(self) -> None:
        """
        Handle AI response start event.
        
        Pauses microphone capture to prevent audio feedback loop
        while the AI is generating and playing its response.
        """
        self.audio_capture.pause()
    
    def _on_response_ended(self) -> None:
        """
        Handle AI response end event.
        
        Resumes microphone capture after a 1-second delay to ensure
        all audio playback is complete before listening again.
        """
        if self.loop:
            asyncio.run_coroutine_threadsafe(
                self._delayed_resume(),
                self.loop
            )
    
    async def _delayed_resume(self) -> None:
        """
        Resume microphone after ensuring audio playback is complete.
        
        Waits for the audio playback queue to be empty, then adds
        an additional 2-second delay before unmuting the microphone
        to prevent capturing any residual audio from speakers.
        """
        max_wait_time = 30
        elapsed_time = 0
        check_interval = 0.5
        
        while elapsed_time < max_wait_time:
            queue_size = self.audio_playback.get_queue_size()
            
            if queue_size == 0:
                await asyncio.sleep(2.0)
                self.audio_capture.resume()
                return
            
            await asyncio.sleep(check_interval)
            elapsed_time += check_interval
        
        print("[VoiceAgent] Warning: Audio queue timeout, resuming microphone anyway")
        self.audio_capture.resume()
    
    async def start(self) -> None:
        """
        Start the voice agent and begin conversation.
        
        This method:
        1. Connects to OpenAI Realtime API
        2. Starts audio playback system
        3. Starts audio capture from microphone
        4. Keeps the agent running until interrupted
        
        Raises:
            ConnectionError: If cannot connect to OpenAI
            RuntimeError: If components fail to start
        """
        try:
            self.loop = asyncio.get_running_loop()
            print("[VoiceAgent] Starting voice agent...\n")
            
            print("📡 Connecting to OpenAI Realtime API...")
            await self.openai_client.connect()
            print("✓ Connected to OpenAI\n")
            
            print("🔊 Starting audio playback...")
            self.audio_playback.start()
            print("✓ Audio playback ready\n")
            
            print("🎤 Starting microphone capture...")
            self.audio_capture.start_stream()
            print("✓ Microphone active\n")
            
            self.is_running = True
            
            print("="*60)
            print("🟢 Voice Agent is now active!")
            print("="*60)
            print("\n💡 Tips:")
            print("   - Just start speaking naturally")
            print("   - The AI will respond with voice")
            print("   - Press Ctrl+C to stop\n")
            print("="*60 + "\n")
            
            await self._keep_alive()
            
        except KeyboardInterrupt:
            print("\n\n[VoiceAgent] Shutting down...")
            await self.stop()
        except Exception as e:
            print(f"\n❌ Error starting voice agent: {e}")
            await self.stop()
            raise
    
    async def _keep_alive(self) -> None:
        """
        Keep the agent running until interrupted.
        
        This method keeps the async event loop running and monitors
        the connection status.
        """
        try:
            while self.is_running:
                await asyncio.sleep(0.1)
                
                if not self.openai_client.is_connection_active():
                    print("\n⚠️  Connection to OpenAI lost. Reconnecting...")
                    await self.openai_client.connect()
                    
        except KeyboardInterrupt:
            pass
    
    async def stop(self) -> None:
        """
        Stop the voice agent and clean up resources.
        
        Gracefully shuts down all components in the correct order:
        1. Stop capturing audio
        2. Disconnect from OpenAI
        3. Stop audio playback
        4. Clean up resources
        """
        print("\n[VoiceAgent] Stopping voice agent...")
        self.is_running = False
        
        try:
            print("[VoiceAgent] Stopping audio capture...")
            self.audio_capture.stop_stream()
            
            print("[VoiceAgent] Disconnecting from OpenAI...")
            await self.openai_client.disconnect()
            
            print("[VoiceAgent] Stopping audio playback...")
            self.audio_playback.stop()
            
            print("[VoiceAgent] Cleaning up resources...")
            self.audio_capture.cleanup()
            self.audio_playback.cleanup()
            
            print("\n" + "="*60)
            print("✓ Voice Agent stopped successfully")
            print("="*60 + "\n")
            
        except Exception as e:
            print(f"[VoiceAgent] Error during shutdown: {e}")


async def main():
    """
    Main entry point for the voice agent application.
    
    Creates and starts the voice agent, handling any initialization
    errors and ensuring proper cleanup.
    """
    try:
        if not config.OPENAI_API_KEY:
            print("\n❌ Error: OPENAI_API_KEY not found!")
            print("\n📝 Please follow these steps:")
            print("   1. Copy .env.example to .env")
            print("   2. Add your OpenAI API key to the .env file")
            print("   3. Make sure you have access to the Realtime API\n")
            sys.exit(1)
        
        agent = VoiceAgent()
        
        def signal_handler(sig, frame):
            print("\n\n🛑 Interrupt received, shutting down...")
            asyncio.create_task(agent.stop())
        
        signal.signal(signal.SIGINT, signal_handler)
        
        await agent.start()
        
    except ValueError as e:
        print(f"\n❌ Configuration error: {e}")
        print("Please check your .env file and configuration.\n")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Fatal error: {e}")
        print("Please check the error message above and try again.\n")
        sys.exit(1)


if __name__ == "__main__":
    print("\n🚀 Launching Voice Agent...\n")
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n👋 Goodbye!")
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}\n")
        sys.exit(1)
