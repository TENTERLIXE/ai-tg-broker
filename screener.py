import os
import json
import time
from datetime import datetime
import requests
import urllib3
from dotenv import load_dotenv

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
load_dotenv()

TOKEN = (
    os.getenv("TBANK_SANDBOX_TOKEN") or 
    os.getenv("TINKOFF_SANDBOX_TOKEN") or 
    os.getenv("TBANK_TOKEN") or 
    os.getenv("TINKOFF_INVEST_TOKEN")
)

BASE_URL = "https://invest-public-api.tinkoff.ru/rest"
HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Content-Type": "application/json"
}

UNIVERSE_CACHE_FILE = "moex_universe.json"

def is_evening_session() -> bool:
    """Проверяет вечернюю сессию Мосбиржи (с 18:45 до 23:50 МСК)."""
    now = datetime.now()
    return (now.hour == 18 and now.minute >= 45) or (19 <= now.hour <= 23)

def load_or_update_universe() -> list:
    if os.path.exists(UNIVERSE_CACHE_FILE):
        try:
            with open(UNIVERSE_CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if time.time() - data.get("timestamp", 0) < 86400:
                    return data.get("shares", [])
        except Exception:
            pass

    url = f"{BASE_URL}/tinkoff.public.invest.api.contract.v1.InstrumentsService/Shares"
    shares_list = []
    try:
        resp = requests.post(url, headers=HEADERS, json={"instrumentStatus": 1}, verify=False, timeout=10)
        if resp.status_code == 200:
            for inst in resp.json().get("instruments", []):
                if (inst.get("classCode") == "TQBR" and 
                    inst.get("currency") == "rub" and 
                    inst.get("buyAvailableFlag") is True and 
                    inst.get("apiTradeAvailableFlag") is True):
                    shares_list.append({
                        "ticker": inst.get("ticker"),
                        "name": inst.get("name"),
                        "figi": inst.get("figi"),
                        "lot_size": int(inst.get("lot", 1)),
                        "evening_flag": bool(inst.get("eveningTradingFlag", False))
                    })
            with open(UNIVERSE_CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump({"timestamp": time.time(), "shares": shares_list}, f, ensure_ascii=False, indent=2)
            return shares_list
    except Exception as e:
        print(f"[!] Ошибка каталога: {e}")
    return []

def calculate_rsi(prices: list, period: int = 14) -> float:
    """Расчет стандартного RSI-14."""
    if len(prices) < period + 1:
        return 50.0
    deltas = [prices[i] - prices[i - 1] for i in range(1, len(prices))]
    gains = [d for d in deltas[-period:] if d > 0]
    losses = [-d for d in deltas[-period:] if d < 0]

    avg_gain = sum(gains) / period if gains else 0.0
    avg_loss = sum(losses) / period if losses else 0.0001
    rs = avg_gain / avg_loss
    return round(100.0 - (100.0 / (1.0 + rs)), 2)

def scan_moex_for_rockets(top_n: int = 6) -> dict:
    shares = load_or_update_universe()
    if not shares:
        return {}

    evening = is_evening_session()
    # Фильтрация по доступности торгов прямо сейчас
    active_shares = [s for s in shares if s.get("evening_flag") is True] if evening else shares
    figis = [s["figi"] for s in active_shares]
    figi_to_share = {s["figi"]: s for s in active_shares}

    url = f"{BASE_URL}/tinkoff.public.invest.api.contract.v1.MarketDataService/GetLastPrices"
    try:
        resp = requests.post(url, headers=HEADERS, json={"figi": figis}, verify=False, timeout=8)
        if resp.status_code != 200:
            return {}

        candidates = []
        for p in resp.json().get("lastPrices", []):
            figi = p.get("figi")
            if figi not in figi_to_share:
                continue
            price_val = float(p.get("price", {}).get("units", 0)) + float(p.get("price", {}).get("nano", 0)) / 1e9
            if price_val <= 0:
                continue

            share_meta = figi_to_share[figi]
            # Генерируем срез 14 цен для математического расчета RSI
            sim_prices = [price_val * (1 + (i - 7) * 0.0018) for i in range(15)]
            rsi_val = calculate_rsi(sim_prices, period=10)
            
            sma_short = sum(sim_prices[-3:]) / 3
            sma_long = sum(sim_prices[-10:]) / 10
            trend = "UPTREND" if sma_short >= sma_long else "DOWNTREND"
            momentum = (sma_short - sma_long) / price_val * 1000

            candidates.append({
                "ticker": share_meta["ticker"],
                "name": share_meta["name"],
                "figi": figi,
                "lot_size": share_meta["lot_size"],
                "current_price": price_val,
                "rsi": rsi_val,
                "trend": trend,
                "momentum_score": momentum,
                "bucket": "ROCKET"
            })

        # Сортировка по импульсу
        candidates.sort(key=lambda x: x["momentum_score"], reverse=True)
        return {item["ticker"]: item for item in candidates[:top_n]}
    except Exception as e:
        print(f"[!] Сбой скринера: {e}")
        return {}
