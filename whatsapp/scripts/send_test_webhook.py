"""Send a correctly signed, Meta-shaped test webhook to a running server.

Useful for checking signature verification and duplicate protection on Render
without waiting for real WhatsApp traffic.

WARNING: the server will send a REAL WhatsApp reply to --to, so use your own
number (it must be on the test number's allowed-recipients list).

Usage (secrets are read from the environment, never from arguments):
    export WHATSAPP_APP_SECRET=...  WHATSAPP_PHONE_NUMBER_ID=...
    python scripts/send_test_webhook.py --url https://<service>.onrender.com --to 15551234567 --repeat 3
"""

import argparse
import hashlib
import hmac
import json
import os
import sys
import time
import uuid

import httpx


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", required=True, help="Base URL, e.g. https://xyz.onrender.com")
    parser.add_argument("--to", required=True, help="Your WhatsApp number in international format, digits only")
    parser.add_argument("--text", default="Hi")
    parser.add_argument("--name", default="Test Customer")
    parser.add_argument("--message-id", default=None, help="Reuse an id to test duplicates")
    parser.add_argument("--repeat", type=int, default=1, help="Send the same payload N times")
    parser.add_argument("--bad-signature", action="store_true", help="Expect a 403")
    args = parser.parse_args()

    secret = os.environ.get("WHATSAPP_APP_SECRET")
    phone_number_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID")
    if not secret or not phone_number_id:
        print("Set WHATSAPP_APP_SECRET and WHATSAPP_PHONE_NUMBER_ID in the environment.", file=sys.stderr)
        return 2

    message_id = args.message_id or f"wamid.TEST{uuid.uuid4().hex}"
    payload = {
        "object": "whatsapp_business_account",
        "entry": [{
            "id": os.environ.get("WHATSAPP_BUSINESS_ACCOUNT_ID", "0"),
            "changes": [{
                "field": "messages",
                "value": {
                    "messaging_product": "whatsapp",
                    "metadata": {"display_phone_number": "0", "phone_number_id": phone_number_id},
                    "contacts": [{"profile": {"name": args.name}, "wa_id": args.to}],
                    "messages": [{
                        "from": args.to,
                        "id": message_id,
                        "timestamp": str(int(time.time())),
                        "type": "text",
                        "text": {"body": args.text},
                    }],
                },
            }],
        }],
    }
    body = json.dumps(payload).encode()
    key = b"wrong-secret" if args.bad_signature else secret.encode()
    signature = "sha256=" + hmac.new(key, body, hashlib.sha256).hexdigest()

    url = args.url.rstrip("/") + "/webhook/whatsapp"
    print(f"message id: {message_id}")
    for attempt in range(1, args.repeat + 1):
        response = httpx.post(
            url,
            content=body,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": signature},
            timeout=60,
        )
        print(f"attempt {attempt}: HTTP {response.status_code} {response.text}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
