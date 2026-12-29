import hashlib
import hmac
import time
from typing import Dict, Any
from urllib.parse import urlencode
import aiohttp

BINANCE_BASE_URL = "https://api.binance.com"


def _sign_params(params: Dict[str, Any], api_secret: str) -> str:
    query_string = urlencode(params)
    signature = hmac.new(
        api_secret.encode("utf-8"),
        query_string.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{query_string}&signature={signature}"


async def verify_binance_payment(
    api_key: str, api_secret: str, trx_id: str
) -> Dict[str, Any]:
    """
    Verifies a Binance Pay Order ID / Transaction ID or Spot Deposit TxID
    using the user's Binance API Key & Secret.
    """
    if not api_key or not api_secret:
        return {
            "found": False,
            "error": "Binance API Key/Secret is not configured. Contact Admin.",
        }

    trx_clean = trx_id.strip()
    headers = {"X-MBX-APIKEY": api_key}
    timestamp = int(time.time() * 1000)

    async with aiohttp.ClientSession() as session:
        # 1. Check Binance Pay Transactions (/sapi/v1/pay/transactions)
        pay_params = {
            "timestamp": timestamp,
            "limit": 100,
        }
        pay_url = f"{BINANCE_BASE_URL}/sapi/v1/pay/transactions?{_sign_params(pay_params, api_secret)}"
        try:
            async with session.get(pay_url, headers=headers, timeout=15) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    for tx in data.get("data", []):
                        order_id = str(tx.get("orderId", "")).strip()
                        tx_id_field = str(tx.get("transactionId", "")).strip()
                        # Check incoming positive payment
                        amount = float(tx.get("amount", 0) or 0)
                        if amount > 0 and (
                            order_id.lower() == trx_clean.lower()
                            or tx_id_field.lower() == trx_clean.lower()
                        ):
                            return {
                                "found": True,
                                "source": "Binance Pay",
                                "amount": amount,
                                "currency": tx.get("currency", "USDT"),
                                "trx_id": order_id or tx_id_field,
                            }
        except Exception:
            pass

        # 2. Check Spot Deposit History (/sapi/v1/capital/deposit/hisrec)
        dep_params = {
            "timestamp": int(time.time() * 1000),
            "status": 1,  # 1 = success
        }
        dep_url = f"{BINANCE_BASE_URL}/sapi/v1/capital/deposit/hisrec?{_sign_params(dep_params, api_secret)}"
        try:
            async with session.get(dep_url, headers=headers, timeout=15) as resp:
                if resp.status == 200:
                    deposits = await resp.json()
                    if isinstance(deposits, list):
                        for dep in deposits:
                            dep_txid = str(dep.get("txId", "")).strip()
                            if dep_txid.lower() == trx_clean.lower():
                                return {
                                    "found": True,
                                    "source": "Binance Deposit",
                                    "amount": float(dep.get("amount", 0) or 0),
                                    "currency": dep.get("coin", "USDT"),
                                    "trx_id": dep_txid,
                                }
                elif resp.status in (401, 403):
                    err_text = await resp.text()
                    return {
                        "found": False,
                        "error": f"Binance API auth error ({resp.status}). Check API Key/Secret permissions.",
                    }
        except Exception as e:
            return {"found": False, "error": f"Binance API request failed: {e}"}

    return {
        "found": False,
        "error": "Transaction ID / Order ID not found in recent Binance Pay or Deposit history.",
    }
