"""
Audio Playback Module

This module handles audio output and playback through the system's speakers.
It manages a queue of audio chunks to ensure smooth, continuous playback
of responses from the OpenAI Realtime API.

Key responsibilities:
- Initialize audio output stream
- Queue audio chunks for playback
- Play audio through speakers
- Manage playback state and buffering
- Handle interruptions and cleanup
"""

import pyaudio
import queue
import threading
from typing import Optional
import config


class AudioPlayback:
    """
    Manages audio playback through the system speakers.
    
    This class handles the output audio stream and manages a queue
    of audio chunks to ensure smooth playback without gaps or stuttering.
    
    Attributes:
        sample_rate (int): Audio sample rate in Hz
        channels (int): Number of audio channels
        chunk_size (int): Size of audio chunks for playback
        audio_queue (queue.Queue): Queue of audio chunks to play
    """
    
    def __init__(
        self,
        sample_rate: int = config.SAMPLE_RATE,
        channels: int = config.CHANNELS,
        chunk_size: int = config.CHUNK_SIZE
    ):
        """
        Initialize the audio playback system.
        
        Args:
            sample_rate: Audio sampling rate (default from config)
            channels: Number of audio channels (default from config)
            chunk_size: Size of each audio chunk (default from config)
        """
        self.sample_rate = sample_rate
        self.channels = channels
        self.chunk_size = chunk_size
        
        self.pyaudio = pyaudio.PyAudio()
        self.stream: Optional[pyaudio.Stream] = None
        self.audio_queue: queue.Queue = queue.Queue()
        
        self.is_playing = False
        self.playback_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        
        print(f"[AudioPlayback] Initialized with sample_rate={sample_rate}, "
              f"channels={channels}, chunk_size={chunk_size}")
    
    def start(self) -> None:
        """
        Start the audio playback system.
        
        Opens the output audio stream and starts the playback thread.
        
        Raises:
            IOError: If audio device cannot be opened
        """
        if self.is_playing:
            print("[AudioPlayback] Already playing")
            return
        
        try:
            self.stream = self.pyaudio.open(
                format=pyaudio.paInt16,
                channels=self.channels,
                rate=self.sample_rate,
                output=True,
                frames_per_buffer=self.chunk_size
            )
            
            self.is_playing = True
            self._stop_event.clear()
            
            self.playback_thread = threading.Thread(target=self._playback_loop)
            self.playback_thread.daemon = True
            self.playback_thread.start()
            
            print("[AudioPlayback] Playback started successfully")
            
        except Exception as e:
            print(f"[AudioPlayback] Error starting playback: {e}")
            raise
    
    def play_audio(self, audio_bytes: bytes) -> None:
        """
        Queue audio data for playback.
        
        Adds audio chunks to the playback queue. The chunks will be
        played in the order they are received.
        
        Args:
            audio_bytes: Raw PCM audio data to play
        """
        if not self.is_playing:
            print("[AudioPlayback] Warning: Playback not started, starting now...")
            self.start()
        
        self.audio_queue.put(audio_bytes)
    
    def _playback_loop(self) -> None:
        """
        Main playback loop running in a separate thread.
        
        Continuously retrieves audio chunks from the queue and plays them
        through the output stream. Runs until stop() is called.
        """
        print("[AudioPlayback] Playback loop started")
        
        while not self._stop_event.is_set():
            try:
                audio_chunk = self.audio_queue.get(timeout=0.1)
                
                if self.stream and audio_chunk:
                    self.stream.write(audio_chunk)
                
                self.audio_queue.task_done()
                
            except queue.Empty:
                continue
            except Exception as e:
                print(f"[AudioPlayback] Error in playback loop: {e}")
        
        print("[AudioPlayback] Playback loop ended")
    
    def stop(self) -> None:
        """
        Stop audio playback and close the stream.
        
        Signals the playback thread to stop, waits for it to finish,
        and closes the audio stream. Clears any remaining audio in the queue.
        """
        if not self.is_playing:
            print("[AudioPlayback] Not currently playing")
            return
        
        print("[AudioPlayback] Stopping playback...")
        self.is_playing = False
        self._stop_event.set()
        
        if self.playback_thread:
            self.playback_thread.join(timeout=2.0)
            self.playback_thread = None
        
        while not self.audio_queue.empty():
            try:
                self.audio_queue.get_nowait()
                self.audio_queue.task_done()
            except queue.Empty:
                break
        
        if self.stream:
            try:
                self.stream.stop_stream()
                self.stream.close()
                print("[AudioPlayback] Stream stopped and closed")
            except Exception as e:
                print(f"[AudioPlayback] Error stopping stream: {e}")
            finally:
                self.stream = None
    
    def is_active(self) -> bool:
        """
        Check if playback is currently active.
        
        Returns:
            bool: True if playing audio, False otherwise
        """
        return self.is_playing and self.stream is not None
    
    def get_queue_size(self) -> int:
        """
        Get the number of audio chunks waiting in the queue.
        
        Returns:
            int: Number of queued audio chunks
        """
        return self.audio_queue.qsize()
    
    def clear_queue(self) -> None:
        """
        Clear all pending audio from the playback queue.
        
        Useful for interrupting the current response or handling
        new user input.
        """
        cleared = 0
        while not self.audio_queue.empty():
            try:
                self.audio_queue.get_nowait()
                self.audio_queue.task_done()
                cleared += 1
            except queue.Empty:
                break
        
        if cleared > 0:
            print(f"[AudioPlayback] Cleared {cleared} audio chunks from queue")
    
    def cleanup(self) -> None:
        """
        Clean up resources and terminate PyAudio.
        
        Should be called when audio playback is no longer needed.
        """
        self.stop()
        if self.pyaudio:
            self.pyaudio.terminate()
            print("[AudioPlayback] PyAudio terminated")
    
    def __del__(self):
        """Destructor to ensure cleanup on object deletion."""
        self.cleanup()
