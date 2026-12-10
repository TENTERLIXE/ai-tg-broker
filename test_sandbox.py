import os
import requests
import urllib3
from dotenv import load_dotenv

# Отключаем предупреждения о непроверенном SSL-сертификате
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

load_dotenv()
TOKEN = os.getenv("TINKOFF_SANDBOX_TOKEN")

BASE_URL = "https://invest-public-api.tinkoff.ru/rest"

def test_connection():
    if not TOKEN:
        print("[!] Ошибка: Токен не найден в файле .env")
        return

    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "Content-Type": "application/json"
    }

    # 1. Запрос на открытие тестового счета
    url_open = f"{BASE_URL}/tinkoff.public.invest.api.contract.v1.SandboxService/OpenSandboxAccount"
    resp = requests.post(url_open, headers=headers, json={}, verify=False)
    if resp.status_code != 200:
        print(f"[!] Ошибка создания счета ({resp.status_code}): {resp.text}")
        return
    
    account_id = resp.json().get("accountId")
    print(f"[1/3] Виртуальный субсчет успешно создан! ID: {account_id}")

    # 2. Пополнение счета на 100 000 рублей
    url_payin = f"{BASE_URL}/tinkoff.public.invest.api.contract.v1.SandboxService/SandboxPayIn"
    payload_payin = {
        "accountId": account_id,
        "amount": {
            "currency": "rub",
            "units": "100000",
            "nano": 0
        }
    }
    resp_payin = requests.post(url_payin, headers=headers, json=payload_payin, verify=False)
    if resp_payin.status_code == 200:
        print("[2/3] Баланс песочницы пополнен на 100 000 ₽")
    else:
        print(f"[!] Ошибка пополнения счета: {resp_payin.text}")

    # 3. Запрос реальной котировки акции Сбера (FIGI: BBG004730N88)
    url_price = f"{BASE_URL}/tinkoff.public.invest.api.contract.v1.MarketDataService/GetLastPrices"
    payload_price = {
        "figi": ["BBG004730N88"]
    }
    resp_price = requests.post(url_price, headers=headers, json=payload_price, verify=False)
    if resp_price.status_code == 200:
        data = resp_price.json()
        last_prices = data.get("lastPrices", [])
        if last_prices:
            p = last_prices[0].get("price", {})
            units = int(p.get("units", 0))
            nano = int(p.get("nano", 0))
            price = units + nano / 1e9
            print(f"[3/3] Связь с биржей работает! Текущая цена акции SBER: {price:.2f} ₽")
        else:
            print("[3/3] Запрос прошел, но стакан пуст или торги закрыты")
    else:
        print(f"[!] Ошибка получения котировки: {resp_price.text}")

if __name__ == "__main__":
    test_connection()
