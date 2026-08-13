import openai
from app.core.config import settings
import os

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

try:
    openai_client = openai.OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None
except Exception as e:
    print(f"OpenAI client initialization failed: {e}")
    openai_client = None

def generate_ai_summary(title: str, author: str, description: str) -> str | None:
    if not openai_client:
        return None

    prompt = (
        f"Write a concise, engaging 3-4 sentence summary for a library catalog "
        f"of the book titled '{title}' by {author}. "
        f"Base it on this description: {description}"
    )

    try:
        response = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a helpful librarian who writes concise book summaries."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=200,
            temperature=0.7,
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        print(f"AI error: {e}")
        return None