import os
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

_CACHED_ACCOUNT_ID = None

def get_sandbox_account_id():
    global _CACHED_ACCOUNT_ID
    if _CACHED_ACCOUNT_ID:
        return _CACHED_ACCOUNT_ID

    url = f"{BASE_URL}/tinkoff.public.invest.api.contract.v1.SandboxService/GetSandboxAccounts"
    try:
        resp = requests.post(url, headers=HEADERS, json={}, verify=False, timeout=8)
        if resp.status_code == 200:
            accounts = resp.json().get("accounts", [])
            if accounts:
                _CACHED_ACCOUNT_ID = accounts[0]["id"]
                return _CACHED_ACCOUNT_ID
    except Exception as e:
        print(f"[!] Ошибка аккаунта: {e}")
    return None

def cancel_all_pending_orders():
    acc_id = get_sandbox_account_id()
    if not acc_id:
        return
    url = f"{BASE_URL}/tinkoff.public.invest.api.contract.v1.SandboxService/GetSandboxOrders"
    try:
        resp = requests.post(url, headers=HEADERS, json={"accountId": acc_id}, verify=False, timeout=5)
        if resp.status_code == 200:
            for o in resp.json().get("orders", []):
                cancel_url = f"{BASE_URL}/tinkoff.public.invest.api.contract.v1.SandboxService/CancelSandboxOrder"
                requests.post(cancel_url, headers=HEADERS, json={"accountId": acc_id, "orderId": o["orderId"]}, verify=False, timeout=5)
    except Exception:
        pass

def get_portfolio():
    acc_id = get_sandbox_account_id()
    if not acc_id:
        return {"cash_rub": 0.0, "positions": {}}

    url = f"{BASE_URL}/tinkoff.public.invest.api.contract.v1.SandboxService/GetSandboxPortfolio"
    payload = {"accountId": acc_id}
    try:
        resp = requests.post(url, headers=HEADERS, json=payload, verify=False, timeout=8)
        if resp.status_code == 200:
            data = resp.json()
            cash = 0.0
            total_curr = data.get("totalAmountCurrencies", {})
            if total_curr:
                cash = float(total_curr.get("units", 0)) + float(total_curr.get("nano", 0)) / 1e9

            positions = {}
            for p in data.get("positions", []):
                figi = p.get("figi")
                qty = float(p.get("quantity", {}).get("units", 0)) + float(p.get("quantity", {}).get("nano", 0)) / 1e9
                avg_p = p.get("averagePositionPrice", {})
                avg_price = float(avg_p.get("units", 0)) + float(avg_p.get("nano", 0)) / 1e9
                if figi and qty > 0:
                    positions[figi] = {"quantity": qty, "average_price": avg_price}

            return {"cash_rub": cash, "positions": positions}
    except Exception as e:
        print(f"[!] Ошибка получения портфеля: {e}")
    return {"cash_rub": 0.0, "positions": {}}

def execute_order(figi: str, lots: int, direction: str):
    acc_id = get_sandbox_account_id()
    if not acc_id or lots <= 0:
        return None

    # Перед новой сделкой сбрасываем подвисшие заявки, освобождая кэш
    cancel_all_pending_orders()

    dir_code = 1 if direction.upper() == "BUY" else 2
    url = f"{BASE_URL}/tinkoff.public.invest.api.contract.v1.SandboxService/PostSandboxOrder"
    payload = {
        "figi": figi,
        "quantity": str(lots),
        "direction": dir_code,
        "accountId": acc_id,
        "orderType": 2
    }
    try:
        resp = requests.post(url, headers=HEADERS, json=payload, verify=False, timeout=8)
        if resp.status_code == 200:
            return resp.json()
        else:
            print(f"[!] Ошибка ордера ({resp.status_code}): {resp.text}")
    except Exception as e:
        print(f"[!] Ошибка запроса: {e}")
    return None
