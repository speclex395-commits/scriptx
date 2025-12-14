# ------------------------------------------------------
# File: smartscripts/services/gpt_utils.py
# Purpose:
#   Unified GPT wrapper for ALL GPT calls (OpenAI v1.x)
#   Provides: call_gpt, generate_feedback, summarize_text, explain_answer
# ------------------------------------------------------

import os
import logging
from typing import Optional
from openai import OpenAI

logger = logging.getLogger(__name__)

# ------------------------------------------------------
# OpenAI Client (v1.x)
# ------------------------------------------------------
API_KEY = os.getenv("OPENAI_API_KEY")

if not API_KEY:
    logger.warning("OPENAI_API_KEY not set in environment!")

client = OpenAI(api_key=API_KEY)

# Default model selection
DEFAULT_MODEL = "gpt-4o-mini"   # Fast, accurate, affordable
MAX_TOKENS = 300


# ------------------------------------------------------
# Core GPT call
# ------------------------------------------------------
def call_gpt(
    prompt: str,
    model: str = DEFAULT_MODEL,
    temperature: float = 0.7,
    max_tokens: int = MAX_TOKENS,
) -> str:
    """
    Unified GPT generator.
    Handles all GPT messages with modern OpenAI API.
    Returns clean text or fallback error message.
    """
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=temperature,
            max_tokens=max_tokens,
        )

        return response.choices[0].message.content.strip()

    except Exception as e:
        logger.error(f"[GPT ERROR] {e}")
        return "Sorry, I couldn't generate a response."


# ------------------------------------------------------
# Feedback Generator
# ------------------------------------------------------
def generate_feedback(
    question: str,
    student_answer: str,
    correct_answer: str,
    model: str = DEFAULT_MODEL,
) -> str:
    """
    Generate constructive, specific feedback for a student's answer.
    """

    prompt = f"""
You are a helpful teacher. Provide detailed, constructive feedback.

Question: {question}
Student's Answer: {student_answer}
Correct Answer: {correct_answer}

Your task:
- Identify errors clearly but kindly
- Explain why the correct answer is correct
- Give guidance on how to improve
- Use simple, friendly language

Feedback:
"""

    return call_gpt(prompt, model=model, temperature=0.4)


# ------------------------------------------------------
# Summarization
# ------------------------------------------------------
def summarize_text(text: str, model: str = DEFAULT_MODEL) -> str:
    """
    Summarize any text in a short, clear form.
    """

    prompt = f"""
Please summarize the following text in 3–5 sentences,
keeping the important meaning but reducing length:

{text}

Summary:
"""

    return call_gpt(prompt, model=model, temperature=0.3)


# ------------------------------------------------------
# Answer Explanation
# ------------------------------------------------------
def explain_answer(
    question: str,
    correct_answer: str,
    model: str = DEFAULT_MODEL,
) -> str:
    """
    Clear explanation of why the correct answer is correct.
    Suitable for students.
    """

    prompt = f"""
Explain the correct answer in a simple, student-friendly way.

Question: {question}
Correct Answer: {correct_answer}

Explanation:
"""

    return call_gpt(prompt, model=model, temperature=0.3)


# ------------------------------------------------------
# Public Exports
# ------------------------------------------------------
__all__ = [
    "call_gpt",
    "generate_feedback",
    "summarize_text",
    "explain_answer",
]
