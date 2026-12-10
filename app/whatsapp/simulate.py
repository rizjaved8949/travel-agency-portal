"""
Chat with the bot from the Command Prompt - no Meta, no ngrok.
Uses your REAL Google Sheet and Drive (from .env). WhatsApp sending is replaced by on-screen text.

Run from the repository root:   python -m app.whatsapp.simulate
Commands:   /file CV.pdf     pretend you sent a document
            /quit            finish (waits for ZIP + sheet update)
Delete the test row and test folder afterwards (it uses a fake phone number).
"""
import asyncio
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["TEST_MODE"] = "true"
os.environ["FINALIZE_DELAY_SECONDS"] = "3"

from . import db, flow, sheets  # noqa: E402


async def main():
    db.init()
    sheets.ensure_tabs()
    phone = "92300" + str(random.randint(1000000, 9999999))
    print(f"Simulating customer +{phone}")
    print("Type like a customer. Example answers: CNIC 35202-1234567-1, DOB 25-03-1995, passport AB1234567")
    print("Send files with:  /file CV.pdf     Finish with: /quit\n")
    n = 0
    while True:
        line = (await asyncio.to_thread(input, "YOU> ")).strip()
        if line == "/quit":
            break
        n += 1
        mid = f"sim{int(time.time())}{n}"
        if line.startswith("/file"):
            parts = line.split(maxsplit=1)
            name = parts[1] if len(parts) > 1 else f"doc{n}.pdf"
            mime = "image/jpeg" if name.lower().endswith((".jpg", ".jpeg")) else (
                "image/png" if name.lower().endswith(".png") else "application/pdf")
            msg = {"from": phone, "id": mid, "type": "document",
                   "document": {"id": "test_" + name, "mime_type": mime, "filename": name}}
        else:
            msg = {"from": phone, "id": mid, "type": "text", "text": {"body": line}}
        await flow.handle_message(msg, "Test User")
    print("Waiting a few seconds for ZIP and sheet update...")
    await asyncio.sleep(8)
    print("Finished. Check your Google Sheet (Candidates tab) and Drive folder.")


asyncio.run(main())
