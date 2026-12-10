from execution import get_portfolio
from screener import load_or_update_universe
from market_data import BASE_URL, HEADERS
import requests

def show_detailed_status():
    portfolio = get_portfolio()
    cash = portfolio.get("cash_rub", 0.0)
    positions = portfolio.get("positions", {})

    shares = load_or_update_universe()
    figi_map = {s["figi"]: (s["ticker"], s["name"]) for s in shares}

    # Запрашиваем свежие рыночные цены по открытым позициям
    active_figis = [f for f in positions.keys() if f != "RUB000UTSTOM" and positions[f]["quantity"] > 0]
    prices = {}
    if active_figis:
        try:
            url = f"{BASE_URL}/tinkoff.public.invest.api.contract.v1.MarketDataService/GetLastPrices"
            resp = requests.post(url, headers=HEADERS, json={"figi": active_figis}, verify=False, timeout=5)
            if resp.status_code == 200:
                for p in resp.json().get("lastPrices", []):
                    val = float(p["price"]["units"]) + float(p["price"]["nano"]) / 1e9
                    prices[p["figi"]] = val
        except Exception:
            pass

    assets_value = 0.0
    rows = []
    for figi in active_figis:
        pos = positions[figi]
        qty = pos["quantity"]
        avg_price = pos["average_price"]
        cur_price = prices.get(figi, avg_price)
        total_pos_val = qty * cur_price
        assets_value += total_pos_val

        pnl_pct = ((cur_price - avg_price) / avg_price) * 100 if avg_price > 0 else 0.0
        pnl_rub = (cur_price - avg_price) * qty

        ticker, name = figi_map.get(figi, (figi[:8], "Неизвестно"))
        rows.append({
            "ticker": ticker,
            "name": name,
            "qty": qty,
            "cur_price": cur_price,
            "total_val": total_pos_val,
            "pnl_pct": pnl_pct,
            "pnl_rub": pnl_rub
        })

    total_capital = cash + assets_value
    cash_pct = (cash / total_capital * 100) if total_capital > 0 else 0.0

    print("==================================================================")
    print("                    ФИНАНСОВЫЙ СРЕЗ ПОРТФЕЛЯ                      ")
    print("==================================================================")
    print(f" 💰 ОБЩАЯ СТОИМОСТЬ ПОРТФЕЛЯ:  {total_capital:>12,.2f} ₽".replace(",", " "))
    print(f" 💵 СВОБОДНЫЙ КЭШ:             {cash:>12,.2f} ₽ ({cash_pct:.1f}% от капитала)".replace(",", " "))
    print(f" 📦 АКТИВЫ В РЫНКЕ:            {assets_value:>12,.2f} ₽".replace(",", " "))
    print("------------------------------------------------------------------")
    print(f"{'ТИКЕР':<7} | {'КОЛ-ВО':<8} | {'ЦЕНА':<10} | {'СТОИМОСТЬ':<12} | {'P&L (%)':<9} | {'P&L (₽)'}")
    print("------------------------------------------------------------------")
    for r in rows:
        sign = "+" if r['pnl_pct'] >= 0 else ""
        print(f"{r['ticker']:<7} | {int(r['qty']):<8} | {r['cur_price']:>8.2f} ₽ | {r['total_val']:>10.2f} ₽ | {sign}{r['pnl_pct']:>6.2f}% | {sign}{r['pnl_rub']:>7.2f} ₽")
    print("==================================================================")

if __name__ == "__main__":
    show_detailed_status()
