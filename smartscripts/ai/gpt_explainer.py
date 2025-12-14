# gpt_explainer.py
# LLM explanation generator using OpenAI's new 1.0+ API format

import os
from openai import OpenAI

# Initialize client (NO MORE openai.api_key = ...)
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def generate_explanation(answer_text: str, rubric_json: str) -> str:
    """
    Generate a detailed explanation of correctness/incorrectness
    using an LLM, based on the provided rubric.

    Works with OpenAI's newest API:
    client.chat.completions.create()
    """

    prompt = (
        "You are an expert examiner.\n"
        "Using the rubric below, evaluate the student's answer.\n\n"
        f"Rubric:\n{rubric_json}\n\n"
        f"Student Answer:\n{answer_text}\n\n"
        "Explain clearly why the answer is correct or incorrect.\n"
        "Give detailed reasoning, but keep it easy to understand.\n"
    )

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",   # modern, cheaper, fast
            messages=[
                {"role": "system", "content": "You are an exam grader."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
            max_tokens=500,
        )

        return response.choices[0].message.content.strip()

    except Exception as e:
        return f"[GPT ERROR] {e}"
