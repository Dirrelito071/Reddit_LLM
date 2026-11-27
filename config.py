"""Configuration for the Bluesky digest and its local LLM."""

import os

# Kept in the existing persistent database setting; now these are topic labels.
TOPICS = ["Digital Audio Players", "Longboarding"]
TOPIC_LABELS = {
    "DigitalAudioPlayer": "Digital Audio Players",
    "Digital Audio Player": "Digital Audio Players",
    "longboarding": "Longboarding",
    "surfskate": "Surfskate",
    "cruiserboarding": "Cruiserboarding",
}

# Each topic searches all authors. Use product/community language as well as
# broad topic phrases so results are not tied to a single custom feed or user.
TOPIC_SEARCH_TERMS = {
    "Digital Audio Players": [
        '"digital audio player"',
        '"digital audio players"',
        '"portable music player"',
        '"portable music players"',
        '"FiiO Snowsky"',
        "Snowsky",
        '"HiBy player"',
        '"Astell Kern"',
        '"Shanling player"',
        '"Sony Walkman"',
        "DAP",
    ],
    "Longboarding": ["longboarding", "longboard", "#longboard"],
    "Surfskate": ["surfskate", '"surf skate"'],
    "Cruiserboarding": ["cruiserboarding", '"cruiser board"', "cruiserboard"],
    "Sweden": ["Sweden", "Swedish", "Sverige", "svensk"],
}

# Legacy alias retained because deployment compose files mount this exact DB path.
DB_PATH = "reddit_posts.db"
POSTS_PER_TOPIC = 5
# Compatibility for old scripts that still use the legacy constant name.
POSTS_PER_SUBREDDIT = POSTS_PER_TOPIC
DELAY_SECONDS = 0.5

# Local OpenAI-compatible Ollama endpoint.
OLLAMA_URL = os.getenv(
    "OLLAMA_URL", "http://host.docker.internal:11434/v1/chat/completions"
)
MODEL = os.getenv("MODEL", "qwen3-8b")
LLM_TIMEOUT = 600
LLM_TEMPERATURE = 0.2
