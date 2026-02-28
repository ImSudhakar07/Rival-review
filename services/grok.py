# services/grok.py
# Client for calling the xAI Grok API
# All Grok API calls go through this file

import httpx
import json
import time
from config import GROK_API_KEY, GROK_MODEL

# xAI API endpoint
GROK_API_URL = "https://api.x.ai/v1/chat/completions"

# Pricing per million tokens (grok-3-mini)
PRICE_INPUT_PER_M  = 0.20
PRICE_OUTPUT_PER_M = 0.50


def get_api_key():
    from database import SessionLocal
    from models import Settings
    db = SessionLocal()
    try:
        setting = db.query(Settings).filter(Settings.key == "grok_api_key").first()
        if setting and setting.value:
            return setting.value
    finally:
        db.close()
    return GROK_API_KEY


def call_grok_sync(
    prompt:        str,
    system_prompt: str = None,
    max_tokens:    int = 4000,
    agent_name:    str = None,
    app_id:        str = None,
    project_id:    str = None,
) -> str:
    """
    Synchronous Grok API call.

    Captures token usage and latency and saves to agent_metrics table
    if agent_name is provided.

    Args:
        prompt:       User prompt
        system_prompt: Optional system prompt
        max_tokens:   Max tokens to generate
        agent_name:   Name of the calling agent e.g. "monthly_batch_agent"
        app_id:       App ID for per-app tracking (optional)
        project_id:   Project ID for per-project tracking (optional)

    Returns:
        Response text from Grok
    """
    api_key = get_api_key()

    if not api_key:
        raise ValueError("GROK_API_KEY is not set. Please add your API key in Settings.")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type":  "application/json"
    }

    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    payload = {
        "model":       GROK_MODEL,
        "messages":    messages,
        "max_tokens":  max_tokens,
        "temperature": 0.3,
    }

    start_time = time.time()

    with httpx.Client(timeout=180.0) as client:
        response = client.post(GROK_API_URL, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()

    end_time         = time.time()
    duration_seconds = round(end_time - start_time, 3)

    # Extract token usage
    usage            = data.get("usage", {})
    prompt_tokens    = usage.get("prompt_tokens", 0)
    completion_tokens = usage.get("completion_tokens", 0)
    total_tokens     = usage.get("total_tokens", 0)

    # Calculate cost
    input_cost  = (prompt_tokens / 1_000_000)  * PRICE_INPUT_PER_M
    output_cost = (completion_tokens / 1_000_000) * PRICE_OUTPUT_PER_M
    total_cost  = round(input_cost + output_cost, 6)

    # Save metrics if agent_name provided
    if agent_name:
        _save_metrics(
            agent_name        = agent_name,
            app_id            = app_id,
            project_id        = project_id,
            prompt_tokens     = prompt_tokens,
            completion_tokens = completion_tokens,
            total_tokens      = total_tokens,
            duration_seconds  = duration_seconds,
            cost_usd          = total_cost,
        )

    return data["choices"][0]["message"]["content"]


def _save_metrics(
    agent_name:        str,
    app_id:            str | None,
    project_id:        str | None,
    prompt_tokens:     int,
    completion_tokens: int,
    total_tokens:      int,
    duration_seconds:  float,
    cost_usd:          float,
):
    """Save agent call metrics to the database."""
    from database import SessionLocal
    from models import AgentMetrics
    from datetime import datetime

    db = SessionLocal()
    try:
        metric = AgentMetrics(
            agent_name        = agent_name,
            app_id            = app_id,
            project_id        = project_id,
            prompt_tokens     = prompt_tokens,
            completion_tokens = completion_tokens,
            total_tokens      = total_tokens,
            duration_seconds  = duration_seconds,
            cost_usd          = cost_usd,
            called_at         = datetime.utcnow(),
        )
        db.add(metric)
        db.commit()
    except Exception as e:
        print(f"⚠️ Could not save agent metrics: {e}")
        db.rollback()
    finally:
        db.close()


def parse_json_response(response_text: str) -> dict:
    text = response_text.strip()

    if text.startswith("```"):
        lines = text.split("\n")
        text  = "\n".join(lines[1:-1])

    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(
            f"Failed to parse Grok response as JSON: {e}\nResponse: {text[:500]}"
        )