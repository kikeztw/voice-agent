"""
Configuration file for the voice agent.

This module contains all the configuration parameters used throughout
the voice agent application. Modify these values to customize behavior.
"""

import os
from dotenv import load_dotenv

load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

SAMPLE_RATE = 24000

CHANNELS = 1

CHUNK_SIZE = 4096

FORMAT = 'int16'

MODEL = "gpt-4o-realtime-preview-2024-12-17"

REALTIME_API_URL = "wss://api.openai.com/v1/realtime"

VOICE = "alloy"

INSTRUCTIONS = """You are a helpful voice assistant. 
Respond naturally and conversationally. 
Keep your responses concise and clear."""

TEMPERATURE = 0.8

MAX_RESPONSE_TOKENS = 4096
