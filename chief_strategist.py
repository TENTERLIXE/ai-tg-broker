import json
import re
from openai import OpenAI
from memory import get_lessons_for_prompt

client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama", timeout=12.0)
LOCAL_MODEL = "qwen2.5:1.5b"

def parse_json_safely(raw_text: str) -> dict:
    try:
        match = re.search(r'\{.*\}', raw_text, re.DOTALL)
        if match:
            return json.loads(match.group(0))
        return json.loads(raw_text)
    except Exception:
        return {}

STRATEGIST_PROMPT = """
Ты — Главный инвестиционный директор (CIO) квант-фонда.
Твоя цель: приумножение капитала через импульсные сделки и дисциплину.
Правила:
- SELL (если актив сломал тренд в DOWNTREND или нужно освободить кэш)
- BUY (если есть свободный кэш > 5000 ₽ и бумага в сильном UPTREND)
- HOLD (если позиции стабильны и нет явного повода для сделки)

Формат ответа СТРОГО JSON:
{
  "selected_ticker": "<ТИКЕР>",
  "final_decision": "BUY" | "SELL" | "HOLD",
  "confidence": <число 0.6 - 1.0>,
  "synthesis_rationale": "<обоснование 1 фразой на русском>"
}
"""

def execute_portfolio_strategy(reports: list, held_tickers: list, free_cash: float = 10000.0) -> dict:
    memory_context = get_lessons_for_prompt()
    summary = ""
    for r in reports:
        t = r["ticker"]
        in_p = "В ПОРТФЕЛЕ" if t in held_tickers else "СВОБОДЕН"
        summary += f"[{t} - {in_p}] RSI: {r['rsi']}, Тренд: {r['trend']}, Техника: {r['tech'].get('decision')}\n"

    try:
        response = client.chat.completions.create(
            model=LOCAL_MODEL,
            messages=[
                {"role": "system", "content": STRATEGIST_PROMPT},
                {"role": "user", "content": f"Свободный кэш: {free_cash:.2f} ₽.\nСрез рынка:\n{summary}\n\n{memory_context}\nРешение в JSON:"}
            ],
            response_format={"type": "json_object"},
            temperature=0.1
        )
        content = response.choices[0].message.content or ""
        data = parse_json_safely(content)
        if "final_decision" in data and data.get("selected_ticker"):
            return data
    except Exception as e:
        print(f"  [!] CIO сбой/таймаут: {e}")

    return {
        "selected_ticker": "NONE",
        "final_decision": "HOLD",
        "confidence": 0.5,
        "synthesis_rationale": "Удержание текущих позиций под защитой трейлинг-стопа."
    }
