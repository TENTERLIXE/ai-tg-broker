from market_data import CORE_WATCHLIST, scan_market_buckets, check_orderbook_pressure
from screener import load_or_update_universe, is_evening_session
from analyst_agent import analyze_assets_batch
from news_agent import fetch_all_market_news, analyze_news_batch
from chief_strategist import execute_portfolio_strategy
from memory import record_trade
from execution import get_portfolio, execute_order
from position_manager import check_open_positions

MIN_CONFIDENCE = 0.65
MAX_CORE_SLOTS = 2      # 50% КАПИТАЛА: 2 фундаментальные фишки на удержание
MAX_ROCKET_SLOTS = 2    # 50% КАПИТАЛА: 2 ракеты на импульсный разгон
CASH_BUFFER_PCT = 0.10  # 10% мобильный резерв в кэше (~10 000 ₽)

def get_figi_to_meta_map() -> dict:
    shares = load_or_update_universe()
    return {s["figi"]: (s["ticker"], s["lot_size"], s["name"]) for s in shares}

def calculate_portfolio_value(cash: float, positions: dict, all_assets: dict, meta_map: dict) -> float:
    total = cash
    for figi, pos in positions.items():
        if figi == "RUB000UTSTOM":
            continue
        qty = pos.get("quantity", 0)
        t = meta_map.get(figi, (figi,))[0]
        price = all_assets.get(t, {}).get("current_price", pos.get("average_price", 0.0))
        total += qty * price
    return total

def run_multi_agent_system():
    meta_map = get_figi_to_meta_map()
    portfolio = get_portfolio()
    cash = portfolio.get("cash_rub", 0.0)
    positions = portfolio.get("positions", {})

    core_assets, rocket_assets = scan_market_buckets()
    all_assets = {**core_assets, **rocket_assets}
    total_val = calculate_portfolio_value(cash, positions, all_assets, meta_map)

    is_evening = is_evening_session()
    session_title = "ВЕЧЕРНЯЯ СЕССИЯ" if is_evening else "ОСНОВНАЯ СЕССИЯ"

    cash_share = (cash / total_val * 100) if total_val > 0 else 0.0
    print("\n" + "=" * 68)
    print(f" 💰 КАПИТАЛ: {total_val:>12,.2f} ₽  [{session_title}]  |  💵 КЭШ: {cash:>10,.2f} ₽ ({cash_share:.1f}%)".replace(",", " "))
    print("=" * 68)

    # ЭТАП 0: Аудит и каскадный трейлинг
    closed_tickers = check_open_positions(all_assets)
    
    upd_portfolio = get_portfolio()
    positions = upd_portfolio.get("positions", {})
    cash = upd_portfolio.get("cash_rub", cash)

    held_core = []
    held_rockets = []
    core_val = 0.0
    rocket_val = 0.0

    for figi, pos in positions.items():
        if figi == "RUB000UTSTOM" or pos.get("quantity", 0) <= 0:
            continue
        ticker = meta_map.get(figi, (figi,))[0]
        cur_p = all_assets.get(ticker, {}).get("current_price", pos.get("average_price", 0.0))
        val = pos["quantity"] * cur_p

        if ticker in CORE_WATCHLIST:
            held_core.append(ticker)
            core_val += val
        else:
            held_rockets.append(ticker)
            rocket_val += val

    target_core_pool = total_val * 0.45
    target_rocket_pool = total_val * 0.45

    print(f"🛡️  ЯДРО   ({len(held_core)}/{MAX_CORE_SLOTS}): {held_core if held_core else 'пусто'} | Объем: {core_val:,.2f} ₽ (цель ~{target_core_pool:,.2f} ₽)".replace(",", " "))
    print(f"🚀 РАКЕТЫ ({len(held_rockets)}/{MAX_ROCKET_SLOTS}): {held_rockets if held_rockets else 'пусто'} | Объем: {rocket_val:,.2f} ₽ (цель ~{target_rocket_pool:,.2f} ₽)".replace(",", " "))

    # ОПРЕДЕЛЕНИЕ ЦЕЛЕВОЙ КОРЗИНЫ
    target_bucket = None
    if not is_evening and len(held_rockets) < MAX_ROCKET_SLOTS:
        target_bucket = "ROCKET"
    elif len(held_core) < MAX_CORE_SLOTS:
        target_bucket = "CORE"
    elif len(held_rockets) < MAX_ROCKET_SLOTS:
        target_bucket = "ROCKET"

    if target_bucket is None:
        print("\n🛡️ [ШТАНГА СБАЛАНСИРОВАНА] Все 4 слота укомплектованы. Позиции под защитой каскадного тейка.")
        return

    usable_cash = cash - (total_val * CASH_BUFFER_PCT)
    if usable_cash < 2500.0:
        print(f"\n⏸️ [ОЖИДАНИЕ ЛИКВИДНОСТИ] Свободно {cash:.2f} ₽ (с учетом буфера). Ждем закрытия позиций по прибыли.")
        return

    pool_to_scan = rocket_assets if target_bucket == "ROCKET" else core_assets
    held_all = held_core + held_rockets
    candidates = {t: d for t, d in pool_to_scan.items() if t not in held_all and d["trend"] == "UPTREND"}
    if not candidates:
        candidates = {t: d for t, d in pool_to_scan.items() if t not in held_all}

    if not candidates and target_bucket == "ROCKET":
        print("[ℹ️ СМЕНА РЕЖИМА] Ракеты спят на вечерней сессии -> Задействуем слот ЯДРА.")
        target_bucket = "CORE"
        pool_to_scan = core_assets
        candidates = {t: d for t, d in pool_to_scan.items() if t not in held_all}

    focus = dict(list(candidates.items())[:2])
    if not focus:
        print(f"[ИНФО] Все торгуемые активы корзины {target_bucket} уже в портфеле.")
        return

    # ЭТАП 1: ИИ-СКРИНИНГ + НОВОСТНОЙ АГЕНТ
    print(f"\n--- ЭТАП 1: АНАЛИЗАТОРЫ (ТЕХ-АНАЛИЗ + НОВОСТИ РЫНКА) [{target_bucket}] ---")
    market_news = fetch_all_market_news(limit=3)
    if market_news:
        print(f"📰 Свежая новость: «{market_news[0][:75]}...»")
    
    tech_signals = analyze_assets_batch(focus)
    news_signals = analyze_news_batch(list(focus.keys()), market_news)

    reports = []
    for t, d in focus.items():
        t_sig = tech_signals.get(t, {"decision": "BUY", "confidence": 0.7})
        n_sig = news_signals.get(t, {"sentiment": "NEUTRAL", "score": 0.0})
        reports.append({"ticker": t, "tech": t_sig, "news": n_sig, "rsi": d["rsi"], "trend": d["trend"]})
        print(f"[{t}] {d['name']} | RSI: {d['rsi']:.1f} | Новостной фон: {n_sig.get('sentiment')} ({n_sig.get('score'):+.2f}) | Тех-сигнал: {t_sig.get('decision')}")

    # ЭТАП 2: ГЛАВНЫЙ СТРАТЕГ (CIO)
    print("\n--- ЭТАП 2: СТРАТЕГ (CIO СИНТЕЗ) ---")
    plan = execute_portfolio_strategy(reports, held_all, cash)
    target = plan.get("selected_ticker")
    decision = plan.get("final_decision")
    conf = plan.get("confidence", 0.0)
    print(f"[*] Решение: {target} -> {decision} ({conf * 100:.1f}%) | {plan.get('synthesis_rationale')}")

    # ЭТАП 3: РИСК-ГЕЙТВЕЙ (САЙЗИНГ + СТАКАН)
    print("\n--- ЭТАП 3: РИСК-ГЕЙТВЕЙ (АУДИТ СТАКАНА И ЛОТОВ) ---")
    if decision != "BUY" or target not in all_assets or conf < MIN_CONFIDENCE:
        print(f"[РИСК-ОК] Вход отклонен сигналом стратега.")
        return

    asset_info = all_assets[target]
    figi = asset_info["figi"]
    lot_size = asset_info["lot_size"]
    price = asset_info["current_price"]
    lot_cost = price * lot_size

    # Аудит стакана L2
    ob_pass, ob_ratio, ob_reason = check_orderbook_pressure(figi)
    print(f"[*] Анализ биржевого стакана L2: {ob_reason}")
    if not ob_pass:
        print(f"[РИСК-БЛОК] В стакане крупное сопротивление продавцов. Сделка отменена.")
        return

    slot_budget = (total_val * 0.45) / 2
    trade_budget = min(slot_budget, usable_cash)
    lots = int(trade_budget // lot_cost)

    print(f"[*] Цель: {target} ({target_bucket}) | Лот: {lot_cost:.2f} ₽ ({lot_size} шт.)")
    print(f"[*] Слот: {slot_budget:.2f} ₽ | Выделено: {trade_budget:.2f} ₽ -> Объем: {lots} лот(ов)")

    if lots < 1:
        print(f"[РИСК-БЛОК] Недостаточно ликвидности для покупки 1 лота.")
        return

    # ЭТАП 4: ИСПОЛНЕНИЕ
    print(f"\n--- ЭТАП 4: ИСПОЛНЕНИЕ ОРДЕРА -> {target} ---")
    res = execute_order(figi, lots, "BUY")
    if res:
        record_trade("BUY", price, {"bucket": target_bucket}, {})
        print(f"[💥 УСПЕХ] Куплено {lots} лот(ов) {target} на сумму {lots * lot_cost:.2f} ₽ в корзину [{target_bucket}]!")
    else:
        print(f"[!] Ошибка отправки ордера по {target}.")

if __name__ == "__main__":
    run_multi_agent_system()
