"""
Audio Capture Module

This module handles microphone input and audio streaming.
It uses PyAudio to capture audio from the default input device
and provides a callback mechanism for processing audio chunks.

Key responsibilities:
- Initialize audio input stream
- Capture audio in configurable chunks
- Convert raw audio to base64 for WebSocket transmission
- Provide start/stop controls for the audio stream
"""

import pyaudio
import base64
import threading
from typing import Callable, Optional
import config


class AudioCapture:
    """
    Captures audio from the microphone and streams it in chunks.
    
    This class manages the PyAudio stream and provides callbacks
    for handling captured audio data.
    
    Attributes:
        sample_rate (int): Audio sample rate in Hz
        channels (int): Number of audio channels (1 for mono)
        chunk_size (int): Size of audio chunks to capture
        audio_callback (Callable): Function to call with captured audio
    """
    
    def __init__(
        self,
        sample_rate: int = config.SAMPLE_RATE,
        channels: int = config.CHANNELS,
        chunk_size: int = config.CHUNK_SIZE
    ):
        """
        Initialize the audio capture system.
        
        Args:
            sample_rate: Audio sampling rate (default from config)
            channels: Number of audio channels (default from config)
            chunk_size: Size of each audio chunk (default from config)
        """
        self.sample_rate = sample_rate
        self.channels = channels
        self.chunk_size = chunk_size
        self.audio_callback: Optional[Callable[[bytes], None]] = None
        
        self.pyaudio = pyaudio.PyAudio()
        self.stream: Optional[pyaudio.Stream] = None
        self.is_running = False
        self.is_muted = False
        self._thread: Optional[threading.Thread] = None
        
        print(f"[AudioCapture] Initialized with sample_rate={sample_rate}, "
              f"channels={channels}, chunk_size={chunk_size}")
    
    def set_callback(self, callback: Callable[[bytes], None]) -> None:
        """
        Set the callback function to handle captured audio.
        
        Args:
            callback: Function that receives audio bytes
        """
        self.audio_callback = callback
        print("[AudioCapture] Callback function registered")
    
    def start_stream(self) -> None:
        """
        Start capturing audio from the microphone.
        
        Opens the audio stream and begins capturing audio in a separate thread.
        Audio data is passed to the registered callback function.
        
        Raises:
            RuntimeError: If no callback is registered
            IOError: If audio device cannot be opened
        """
        if self.audio_callback is None:
            raise RuntimeError("No audio callback registered. Call set_callback() first.")
        
        if self.is_running:
            print("[AudioCapture] Stream already running")
            return
        
        try:
            self.stream = self.pyaudio.open(
                format=pyaudio.paInt16,
                channels=self.channels,
                rate=self.sample_rate,
                input=True,
                frames_per_buffer=self.chunk_size,
                stream_callback=self._audio_callback_wrapper
            )
            
            self.is_running = True
            self.stream.start_stream()
            print("[AudioCapture] Audio stream started successfully")
            
        except Exception as e:
            print(f"[AudioCapture] Error starting stream: {e}")
            raise
    
    def _audio_callback_wrapper(self, in_data, frame_count, time_info, status):
        """
        Internal callback for PyAudio stream.
        
        This method is called by PyAudio when audio data is available.
        It forwards the data to the user-registered callback only if not muted.
        
        Args:
            in_data: Raw audio data from microphone
            frame_count: Number of frames
            time_info: Timing information
            status: Stream status flags
            
        Returns:
            Tuple of (None, pyaudio.paContinue) to continue streaming
        """
        if status:
            print(f"[AudioCapture] Stream status: {status}")
        
        if not self.is_muted and self.audio_callback and in_data:
            try:
                self.audio_callback(in_data)
            except Exception as e:
                print(f"[AudioCapture] Error in audio callback: {e}")
        
        return (None, pyaudio.paContinue)
    
    def stop_stream(self) -> None:
        """
        Stop capturing audio and close the stream.
        
        Gracefully shuts down the audio stream and releases resources.
        """
        if not self.is_running:
            print("[AudioCapture] Stream not running")
            return
        
        print("[AudioCapture] Stopping audio stream...")
        self.is_running = False
        
        if self.stream:
            try:
                self.stream.stop_stream()
                self.stream.close()
                print("[AudioCapture] Stream stopped and closed")
            except Exception as e:
                print(f"[AudioCapture] Error stopping stream: {e}")
            finally:
                self.stream = None
    
    def is_active(self) -> bool:
        """
        Check if the audio stream is currently active.
        
        Returns:
            bool: True if capturing audio, False otherwise
        """
        return self.is_running and self.stream is not None
    
    def pause(self) -> None:
        """
        Pause audio capture temporarily without closing the stream.
        
        This mutes the microphone input to prevent audio feedback
        during AI response playback. The stream continues running
        but audio data is not forwarded to the callback.
        """
        if not self.is_muted:
            self.is_muted = True
            print("[AudioCapture] 🔇 Microphone muted (preventing feedback)")
    
    def resume(self) -> None:
        """
        Resume audio capture after pause.
        
        Re-enables microphone input after AI response is complete.
        """
        if self.is_muted:
            self.is_muted = False
            print("[AudioCapture] 🎤 Microphone unmuted (listening)")
    
    def cleanup(self) -> None:
        """
        Clean up resources and terminate PyAudio.
        
        Should be called when the audio capture is no longer needed.
        """
        self.stop_stream()
        if self.pyaudio:
            self.pyaudio.terminate()
            print("[AudioCapture] PyAudio terminated")
    
    def __del__(self):
        """Destructor to ensure cleanup on object deletion."""
        self.cleanup()


def encode_audio_to_base64(audio_bytes: bytes) -> str:
    """
    Convert raw audio bytes to base64 string for WebSocket transmission.
    
    Args:
        audio_bytes: Raw PCM audio data
        
    Returns:
        str: Base64-encoded audio string
    """
    return base64.b64encode(audio_bytes).decode('utf-8')
