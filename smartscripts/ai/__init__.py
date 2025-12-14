"""
smartscripts.ai
---------------
Initialization hub for AI-related utilities used across Smartscripts:

• Text Embeddings (SentenceTransformer)
• Scoring / Matching Utilities
• GPT-based Explanation + Socratic Prompts
• Reasoning Trace Generator
• Bias Detection
• Marking Adapter (AI Marking)

NOTE:
OCR models (Qwen, Florence, etc.) are NOT initialized here.
They now live in:  smartscripts.ai.ocr_engine
"""

import torch
from sentence_transformers import SentenceTransformer

# ==========================================================
# DEVICE SELECTION
# ==========================================================
# If CUDA is not available, fallback to CPU
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

# ==========================================================
# TEXT EMBEDDING MODEL (SBERT)
# ==========================================================
# Loaded one time globally for performance
try:
    embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
    embedding_model.to(device)
except Exception as e:
    raise RuntimeError(
        f"Failed to load SentenceTransformer embeddings: {e}"
    )

# ==========================================================
# IMPORT AI UTILITY MODULES
# ==========================================================
from .gpt_explainer import generate_explanation
from .socratic_prompter import generate_socratic_prompt
from .reasoning_trace import build_reasoning_trace
from .bias_detector import detect_bias
from .versioning import VersionControl
from .marking_adapter import start_ai_marking

# ==========================================================
# MODULE EXPORTS
# ==========================================================
__all__ = [
    "device",
    "embedding_model",
    "generate_explanation",
    "generate_socratic_prompt",
    "build_reasoning_trace",
    "detect_bias",
    "VersionControl",
    "start_ai_marking",
]
