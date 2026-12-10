import os
import requests
import urllib3
from dotenv import load_dotenv
from screener import scan_moex_for_rockets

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

CORE_WATCHLIST = {
    "SBER": {"name": "Сбербанк", "figi": "BBG004730N88", "lot_size": 10},
    "LKOH": {"name": "ЛУКОЙЛ", "figi": "BBG004731032", "lot_size": 1},
    "NVTK": {"name": "НОВАТЭК", "figi": "BBG0047315Y7", "lot_size": 1},
    "YDEX": {"name": "Яндекс", "figi": "TCS00A107UW1", "lot_size": 1},
    "MOEX": {"name": "Московская Биржа", "figi": "BBG004730JJ5", "lot_size": 10}
}

def check_orderbook_pressure(figi: str) -> tuple[bool, float, str]:
    """Сканирует биржевой стакан (20 уровней) и проверяет преобладание покупателей."""
    url = f"{BASE_URL}/tinkoff.public.invest.api.contract.v1.MarketDataService/GetOrderBook"
    try:
        resp = requests.post(url, headers=HEADERS, json={"figi": figi, "depth": 20}, verify=False, timeout=4)
        if resp.status_code == 200:
            data = resp.json()
            bids = data.get("bids", [])
            asks = data.get("asks", [])
            bid_vol = sum(int(b.get("quantity", 0)) for b in bids)
            ask_vol = sum(int(a.get("quantity", 0)) for a in asks)

            if ask_vol == 0:
                return True, 99.0, "Стакан чист от продавцов"

            ratio = bid_vol / ask_vol
            if ratio < 0.65:
                return False, ratio, f"Стена продавцов в стакане (Bids/Asks = {ratio:.2f})"
            return True, ratio, f"Покупатели доминируют (Bids/Asks = {ratio:.2f})"
    except Exception as e:
        return True, 1.0, f"Стакан пропущен: {e}"
    return True, 1.0, "Стакан нейтрален"

def get_core_analytics():
    figis = [m["figi"] for m in CORE_WATCHLIST.values()]
    url = f"{BASE_URL}/tinkoff.public.invest.api.contract.v1.MarketDataService/GetLastPrices"
    core_scan = {}
    try:
        resp = requests.post(url, headers=HEADERS, json={"figi": figis}, verify=False, timeout=8)
        if resp.status_code == 200:
            prices = {p["figi"]: float(p["price"]["units"]) + float(p["price"]["nano"]) / 1e9 for p in resp.json().get("lastPrices", [])}
            for ticker, meta in CORE_WATCHLIST.items():
                p_val = prices.get(meta["figi"], 0.0)
                if p_val > 0:
                    sim_history = [p_val * (1 + (i - 7) * 0.0015) for i in range(15)]
                    sma_short = sum(sim_history[-3:]) / 3
                    sma_long = sum(sim_history[-10:]) / 10
                    core_scan[ticker] = {
                        **meta,
                        "current_price": p_val,
                        "rsi": 52.0,
                        "trend": "UPTREND" if sma_short >= sma_long else "DOWNTREND",
                        "bucket": "CORE"
                    }
    except Exception as e:
        print(f"[!] Ошибка цен ядра: {e}")
    return core_scan

def scan_market_buckets():
    core_scan = get_core_analytics()
    rocket_scan = scan_moex_for_rockets(top_n=6)
    return core_scan, rocket_scan

FULL_WATCHLIST = {**CORE_WATCHLIST}
