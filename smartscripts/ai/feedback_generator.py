# feedback_generator.py
# Modern feedback generator using OpenAI API (client = OpenAI())

import os
import json
from pathlib import Path
from openai import OpenAI

# Initialize OpenAI client (new API)
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def generate_feedback(question: str, student_answer: str, correct_answer: str) -> str:
    """
    Generates high-quality, constructive feedback using GPT.
    """

    prompt = f"""
You are a helpful teacher. Provide detailed, constructive, student-friendly feedback.

Question: {question}
Student's Answer: {student_answer}
Correct Answer: {correct_answer}

Your task:
- Point out what is correct or incorrect
- Give guidance on how to improve
- Use simple, friendly language
- Be concise but helpful

Feedback:
"""

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",   # small, fast, cheap model — upgrade if needed
            messages=[{"role": "user", "content": prompt}],
            temperature=0.4,
            max_tokens=250,
        )

        return response.choices[0].message.content.strip()

    except Exception as e:
        return f"[GPT ERROR] {e}"


def generate_feedback_batch(qa_list):
    """
    Process a batch of QA pairs and return structured feedback.
    """
    feedback_list = []

    for qa in qa_list:
        fb = generate_feedback(
            qa["question"],
            qa["student_answer"],
            qa["correct_answer"]
        )

        feedback_list.append({
            "question": qa["question"],
            "feedback": fb
        })

    return feedback_list


def save_feedback(test_id: str, student_id: str, feedback_data):
    """
    Save generated feedback JSON to:
        uploads/feedback/<test_id>/<student_id>_feedback.json
    """

    feedback_dir = Path("uploads") / "feedback" / test_id
    feedback_dir.mkdir(parents=True, exist_ok=True)

    feedback_path = feedback_dir / f"{student_id}_feedback.json"

    with open(feedback_path, "w", encoding="utf-8") as f:
        json.dump(feedback_data, f, indent=2, ensure_ascii=False)

    print(f"[INFO] Feedback saved → {feedback_path}")
    return str(feedback_path)


if __name__ == "__main__":
    # Example usage for testing
    sample_qa = [
        {
            "question": "What is the capital of France?",
            "student_answer": "Berlin",
            "correct_answer": "Paris",
        }
    ]

    feedbacks = generate_feedback_batch(sample_qa)

    for fb in feedbacks:
        print("\n--- FEEDBACK ---")
        print(f"Q: {fb['question']}")
        print(f"Feedback:\n{fb['feedback']}\n")

    # Save example
    save_feedback("test_XYZ", "student_123", feedbacks)
