import os
import uuid
import requests
import urllib3
from dotenv import load_dotenv

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

load_dotenv()
TOKEN = os.getenv("TINKOFF_SANDBOX_TOKEN")
ACCOUNT_ID = os.getenv("TINKOFF_ACCOUNT_ID")

BASE_URL = "https://invest-public-api.tinkoff.ru/rest"

headers = {
    "Authorization": f"Bearer {TOKEN}",
    "Content-Type": "application/json"
}

def buy_sber():
    if not TOKEN or not ACCOUNT_ID:
        print("[!] Ошибка: проверь наличие TOKEN и ACCOUNT_ID в файле .env")
        return

    print(f"[*] Работаем со счетом: {ACCOUNT_ID}")

    # 1. Отправляем поручение на покупку (Market Order)
    # FIGI BBG004730N88 = Сбербанк
    order_id = str(uuid.uuid4()) # Уникальный ID транзакции для защиты от двойных списаний
    url_order = f"{BASE_URL}/tinkoff.public.invest.api.contract.v1.SandboxService/PostSandboxOrder"
    
    payload_order = {
        "figi": "BBG004730N88",
        "quantity": "1",             # 1 лот (10 акций)
        "direction": "ORDER_DIRECTION_BUY",
        "accountId": ACCOUNT_ID,
        "orderType": "ORDER_TYPE_MARKET",
        "orderId": order_id
    }

    print("[*] Отправляем ордер на покупку 1 лота SBER...")
    resp_order = requests.post(url_order, headers=headers, json=payload_order, verify=False)
    
    if resp_order.status_code != 200:
        print(f"[!] Ошибка заявки ({resp_order.status_code}): {resp_order.text}")
        return

    order_data = resp_order.json()
    exec_price = order_data.get("executedOrderPrice", {})
    total_rub = int(exec_price.get("units", 0)) + int(exec_price.get("nano", 0)) / 1e9
    print(f"[OK] Ордер исполнен! Потрачено: {total_rub:.2f} ₽")

    # 2. Запрашиваем состояние портфеля
    url_portfolio = f"{BASE_URL}/tinkoff.public.invest.api.contract.v1.SandboxService/GetSandboxPortfolio"
    resp_port = requests.post(url_portfolio, headers=headers, json={"accountId": ACCOUNT_ID}, verify=False)
    
    if resp_port.status_code == 200:
        portfolio = resp_port.json()
        print("\n--- ТЕКУЩИЙ ПОРТФЕЛЬ ---")
        positions = portfolio.get("positions", [])
        for pos in positions:
            figi = pos.get("figi")
            qty = pos.get("quantity", {}).get("units", "0")
            print(f"Бумага (FIGI: {figi}): {qty} шт.")
        
        total_balance = portfolio.get("totalAmountPortfolio", {})
        total = int(total_balance.get("units", 0)) + int(total_balance.get("nano", 0)) / 1e9
        print(f"Общая стоимость активов: {total:.2f} ₽")
    else:
        print(f"[!] Не удалось получить портфель: {resp_port.text}")

if __name__ == "__main__":
    buy_sber()
