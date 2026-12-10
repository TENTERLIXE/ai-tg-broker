import time
import requests
from datetime import datetime
from execution import get_portfolio
from screener import load_or_update_universe
from market_data import BASE_URL, HEADERS, scan_market_buckets
from position_manager import check_open_positions
from main import run_multi_agent_system

FAST_CHECK_INTERVAL_SEC = 20   # Проверка цен, капитала и трейлинга каждые 20 сек
AI_CYCLE_INTERVAL_SEC = 60     # Запуск ИИ-скринера и стратега раз в 60 сек

def get_live_portfolio_finances():
    """Быстрый расчет капитала и кэша за 1 пакетный запрос."""
    portfolio = get_portfolio()
    cash = portfolio.get("cash_rub", 0.0)
    positions = portfolio.get("positions", {})

    active_figis = [f for f in positions.keys() if f != "RUB000UTSTOM" and positions[f]["quantity"] > 0]
    assets_value = 0.0

    if active_figis:
        try:
            url = f"{BASE_URL}/tinkoff.public.invest.api.contract.v1.MarketDataService/GetLastPrices"
            resp = requests.post(url, headers=HEADERS, json={"figi": active_figis}, verify=False, timeout=4)
            if resp.status_code == 200:
                price_map = {
                    p["figi"]: float(p["price"]["units"]) + float(p["price"]["nano"]) / 1e9
                    for p in resp.json().get("lastPrices", [])
                }
                for f in active_figis:
                    qty = positions[f]["quantity"]
                    cur_p = price_map.get(f, positions[f].get("average_price", 0.0))
                    assets_value += qty * cur_p
        except Exception:
            # Если сеть моргнула — берем по цене входа
            assets_value = sum(positions[f]["quantity"] * positions[f].get("average_price", 0.0) for f in active_figis)

    total_capital = cash + assets_value
    cash_pct = (cash / total_capital * 100) if total_capital > 0 else 0.0
    return total_capital, cash, cash_pct, len(active_figis)

def start_autopilot():
    print("==================================================================")
    print("      АВТОПИЛОТ МОСБИРЖИ 50/50 С ЖИВЫМ ФИНАНСОВЫМ МОНИТОРОМ       ")
    print("  Мониторинг капитала и трейлинг: каждые 20 сек                  ")
    print("  ИИ-консилиум (Qwen 1.5B):        каждые 60 сек                  ")
    print("==================================================================")

    last_ai_time = 0

    while True:
        try:
            now_ts = time.time()
            now_str = datetime.now().strftime("%H:%M:%S")

            # 1. СРЕЗ КАПИТАЛА НА КАЖДОЙ ИТЕРАЦИИ
            total_cap, cash_rub, cash_pct, pos_count = get_live_portfolio_finances()
            
            cap_formatted = f"{total_cap:,.2f} ₽".replace(",", " ")
            cash_formatted = f"{cash_rub:,.2f} ₽".replace(",", " ")

            print("\n" + "=" * 68)
            print(f" ⏱ [{now_str}]  💰 КАПИТАЛ: {cap_formatted:>13}  |  💵 КЭШ: {cash_formatted:>12} ({cash_pct:4.1f}%)")
            print("=" * 68)

            # 2. ПРОВЕРКА ВРЕМЕНИ ДЛЯ ИИ-АНАЛИЗА
            if now_ts - last_ai_time >= AI_CYCLE_INTERVAL_SEC:
                print(f">>> [{now_str}] ПОЛНЫЙ ЦИКЛ: СКРИНЕР + ИИ-СТРАТЕГИЯ 50/50 <<<")
                run_multi_agent_system()
                last_ai_time = time.time()
            else:
                # 3. БЫСТРЫЙ ТРЕЙЛИНГ-КОНТРОЛЬ ПОЗИЦИЙ
                core_assets, rocket_assets = scan_market_buckets()
                all_assets = {**core_assets, **rocket_assets}
                check_open_positions(all_assets)
                
                next_ai_in = int(AI_CYCLE_INTERVAL_SEC - (now_ts - last_ai_time))
                print(f"[{now_str}] Позиций под защитой: {pos_count} | Следующий поиск входов через {next_ai_in} сек...")

            time.sleep(FAST_CHECK_INTERVAL_SEC)

        except KeyboardInterrupt:
            print("\n[СТОП] Автопилот аккуратно остановлен пользователем.")
            break
        except Exception as e:
            print(f"[!] Сбой цикла автопилота: {e}")
            time.sleep(10)

if __name__ == "__main__":
    start_autopilot()
