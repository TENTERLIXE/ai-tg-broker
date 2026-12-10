import json
import re
from openai import OpenAI

client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama", timeout=10.0)
LOCAL_MODEL = "qwen2.5:1.5b"

def parse_json_safely(raw_text: str) -> dict:
    try:
        match = re.search(r'\{.*\}', raw_text, re.DOTALL)
        if match:
            return json.loads(match.group(0))
        return json.loads(raw_text)
    except Exception:
        return {}

BATCH_TECH_PROMPT = """
Ты — квант-аналитик. Оцени активы Мосбиржи (RSI, SMA).
Формат СТРОГО валидный JSON:
{
  "<ТИКЕР>": {
    "decision": "BUY" | "SELL" | "HOLD",
    "confidence": <число 0.0 - 1.0>,
    "reasoning": "<краткий вывод 1 фразой>"
  }
}
"""

def analyze_assets_batch(assets_dict: dict) -> dict:
    if not assets_dict:
        return {}

    summary = ""
    for ticker, data in assets_dict.items():
        summary += f"- {ticker} ({data['name']}): Цена={data['current_price']:.2f} ₽, RSI={data['rsi']}, Тренд={data['trend']}\n"

    try:
        response = client.chat.completions.create(
            model=LOCAL_MODEL,
            messages=[
                {"role": "system", "content": BATCH_TECH_PROMPT},
                {"role": "user", "content": f"Активы:\n{summary}\nОцени в JSON."}
            ],
            response_format={"type": "json_object"},
            temperature=0.1
        )
        content = response.choices[0].message.content or ""
        parsed = parse_json_safely(content)
        if parsed:
            return parsed
    except Exception as e:
        print(f"  [!] Ошибка тех-анализа Qwen: {e}")
    return {}
