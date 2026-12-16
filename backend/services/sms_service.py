"""SMS via TurkeySMS, called directly as documented:

    POST https://api.turkeysms.com.tr/sms/send
    {"api_key": ..., "title": ..., "sentto": "905XXXXXXXXX", "text": ..., "sms_lang": 1}

The official `turkeysms` SDK is not used: it sends the number as "mobile" instead of
the documented "sentto", and it swallows every error (returns it instead of raising),
so failed messages would go unnoticed.
"""
import asyncio

import requests

from backend.settings import settings

API_URL = "https://api.turkeysms.com.tr/sms/send"
TIMEOUT_SECONDS = 10


class SmsError(Exception):
    pass


def to_international(phone_number: str) -> str:
    """Stored numbers are "5XXXXXXXXX" (see normalize_tr_mobile); TurkeySMS wants "905XXXXXXXXX"."""
    digits = "".join(c for c in phone_number if c.isdigit())
    if len(digits) == 11 and digits.startswith("05"):  # rows saved before validation existed
        digits = digits[1:]
    if len(digits) == 10 and digits.startswith("5"):
        return "90" + digits
    if len(digits) == 12 and digits.startswith("905"):
        return digits
    raise SmsError(f"Unexpected phone number format: {phone_number!r}")


def _send_sms_sync(phone_number: str, message: str) -> dict:
    response = requests.post(
        API_URL,
        json={
            "api_key": settings.turkeysms_api_key,
            "title": settings.turkeysms_sender,
            "sentto": to_international(phone_number),
            "text": message,
            "sms_lang": 1,
        },
        timeout=TIMEOUT_SECONDS,
    )
    try:
        data = response.json()
    except ValueError:
        data = None

    if not response.ok:
        raise SmsError(f"TurkeySMS HTTP {response.status_code}: {response.text[:300]}")
    # The API reports some failures with HTTP 200 and an error in the body.
    if isinstance(data, dict) and (data.get("result") is False or data.get("status") == "error"):
        raise SmsError(f"TurkeySMS rejected the message: {data}")
    return data or {}


async def send_sms_call(phone_number: str, message: str) -> dict:
    # requests is blocking; run it in a worker thread so the server keeps serving.
    return await asyncio.to_thread(_send_sms_sync, phone_number, message)
