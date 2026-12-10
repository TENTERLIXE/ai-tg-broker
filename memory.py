import json
import os
from datetime import datetime

MEMORY_FILE = "trade_memory.json"

def load_memory() -> dict:
    if os.path.exists(MEMORY_FILE):
        try:
            with open(MEMORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"trades": [], "lessons": []}
    return {"trades": [], "lessons": []}

def save_memory(data: dict):
    try:
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[!] Ошибка сохранения памяти: {e}")

def record_trade(action: str, price: float, tech_signal: dict, news_signal: dict):
    mem = load_memory()
    trade_id = len(mem.get("trades", [])) + 1
    trade_record = {
        "id": trade_id,
        "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "action": action,
        "price": price,
        "tech_signal": tech_signal,
        "news_signal": news_signal
    }
    mem["trades"].append(trade_record)
    save_memory(mem)

def get_lessons_for_prompt() -> str:
    mem = load_memory()
    lessons = mem.get("lessons", [])
    if not lessons:
        return "Опыт фонда: торгуй строго по тренду, не входи при RSI > 70, режь убытки при -1.5%."
    return "Опыт прошлых сделок:\n" + "\n".join([f"- {l}" for l in lessons[-3:]])
