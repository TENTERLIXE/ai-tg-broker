import json
import os
from execution import get_portfolio, execute_order
from screener import load_or_update_universe

PARTIAL_TAKE_PROFIT_PCT = 1.5   # Сброс 50% объема при +1.5%
TRAILING_GAP_PCT = 0.8          # Откат от пика для трейлинга
HARD_STOP_LOSS_PCT = 1.2        # Четкий математический стоп-лосс
PEAK_TRACKER_FILE = "position_peaks.json"

def get_dynamic_figi_map() -> dict:
    shares = load_or_update_universe()
    return {s["figi"]: (s["ticker"], s["lot_size"], s["name"]) for s in shares}

def load_peaks() -> dict:
    if os.path.exists(PEAK_TRACKER_FILE):
        try:
            with open(PEAK_TRACKER_FILE, "r") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_peaks(peaks: dict):
    try:
        with open(PEAK_TRACKER_FILE, "w") as f:
            json.dump(peaks, f, indent=2)
    except Exception:
        pass

def check_open_positions(current_assets_data: dict) -> list:
    portfolio = get_portfolio()
    positions = portfolio.get("positions", {})
    closed_tickers = []
    peaks = load_peaks()
    figi_map = get_dynamic_figi_map()

    print("\n--- ЭТАП 0: МАТЕМАТИЧЕСКИЙ КОНТРОЛЬ ПОЗИЦИЙ (SMART EXIT) ---")
    
    for figi, pos in list(positions.items()):
        if figi == "RUB000UTSTOM":
            continue

        quantity = pos.get("quantity", 0)
        avg_price = pos.get("average_price", 0.0)

        if quantity <= 0 or avg_price <= 0:
            continue

        meta = figi_map.get(figi, (figi, 1, "Акция"))
        ticker, lot_size, name = meta

        asset_info = current_assets_data.get(ticker, {})
        curr_price = asset_info.get("current_price", avg_price)
        trend = asset_info.get("trend", "UPTREND")
        pnl_pct = ((curr_price - avg_price) / avg_price) * 100

        if ticker not in peaks:
            peaks[ticker] = {
                "peak_price": curr_price,
                "trailing_active": False,
                "partial_taken": False,
                "breakeven_active": False
            }

        tracker = peaks[ticker]
        if curr_price > tracker.get("peak_price", curr_price):
            tracker["peak_price"] = curr_price

        peak_price = tracker["peak_price"]
        drop_from_peak_pct = ((peak_price - curr_price) / peak_price) * 100
        total_lots = max(1, int(quantity // lot_size))

        status_flag = " [БЕЗУБЫТОК]" if tracker.get("breakeven_active") else ""
        print(f"[{ticker}] {name} | Вход: {avg_price:.2f} ₽ | Рынок: {curr_price:.2f} ₽ | P&L: {pnl_pct:+.2f}% | Тренд: {trend}{status_flag}")

        # 1. МАТЕМАТИЧЕСКИЙ СБРОС СЛАБОСТИ (ТРЕНД СЛОМАН)
        # Если позиция в минусе или около нуля (P&L <= 0.0%) и тренд развернулся в DOWNTREND — мгновенный выход
        if trend == "DOWNTREND" and pnl_pct <= 0.05:
            print(f"[📉 МАТ-СБРОС] {ticker} сломал тренд (DOWNTREND) при P&L {pnl_pct:+.2f}%. Немедленная ликвидация...")
            if execute_order(figi, total_lots, "SELL"):
                closed_tickers.append(ticker)
                del peaks[ticker]
                continue

        # 2. КАСКАДНЫЙ ТЕЙК (СБРОС 50% ПРИ +1.5%)
        if pnl_pct >= PARTIAL_TAKE_PROFIT_PCT and not tracker.get("partial_taken") and total_lots >= 2:
            lots_half = total_lots // 2
            print(f"[💰 КАСКАДНЫЙ ТЕЙК] {ticker} дал {pnl_pct:+.2f}%! Сброс 50% ({lots_half} лот) в свободный кэш...")
            if execute_order(figi, lots_half, "SELL"):
                tracker["partial_taken"] = True
                tracker["breakeven_active"] = True
                tracker["trailing_active"] = True
                save_peaks(peaks)
                continue

        # 3. ЗАЩИТА В БЕЗУБЫТОК ПОСЛЕ ЧАСТИЧНОГО ТЕЙКА
        if tracker.get("breakeven_active") and curr_price <= avg_price * 1.001:
            print(f"[🛡️ БЕЗУБЫТОК] {ticker} откатил к цене входа. Закрытие остатка без убытка...")
            if execute_order(figi, total_lots, "SELL"):
                closed_tickers.append(ticker)
                del peaks[ticker]
                continue

        # 4. ТРЕЙЛИНГ-ТЕЙК ПО ОСТАТКУ
        if pnl_pct >= 2.0:
            tracker["trailing_active"] = True

        if tracker.get("trailing_active") and drop_from_peak_pct >= TRAILING_GAP_PCT:
            print(f"[💥 ТРЕЙЛИНГ-ТЕЙК] {ticker} откат {drop_from_peak_pct:.2f}% от пика! Фиксация ({pnl_pct:+.2f}%)...")
            if execute_order(figi, total_lots, "SELL"):
                closed_tickers.append(ticker)
                del peaks[ticker]
                continue

        # 5. СТОП-ЛОСС ПО РИСКУ
        if not tracker.get("breakeven_active") and pnl_pct <= -HARD_STOP_LOSS_PCT:
            print(f"[🛑 СТОП-ЛОСС] {ticker} пробил лимит потерь -{HARD_STOP_LOSS_PCT}%. Сброс...")
            if execute_order(figi, total_lots, "SELL"):
                closed_tickers.append(ticker)
                del peaks[ticker]
                continue

    save_peaks(peaks)
    return closed_tickers
