#!/usr/bin/env python3
"""Schickt Text an Telegram. Token und Chat-ID kommen aus den Umgebungsvariablen
TELEGRAM_BOT_TOKEN und TELEGRAM_CHAT_ID (in GitHub als Secrets hinterlegt).

python3 trading/telegram_send.py datei1.txt datei2.txt   # Dateien senden
echo "Hallo" | python3 trading/telegram_send.py           # stdin senden
Ohne Token wird nur ausgegeben (Testmodus).
"""
import os
import sys
import urllib.parse
import urllib.request

LIMIT = 4000  # Telegram erlaubt 4096 Zeichen pro Nachricht


def teilen(text, limit=LIMIT):
    teile = []
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = limit
        teile.append(text[:cut])
        text = text[cut:].lstrip("\n")
    if text.strip():
        teile.append(text)
    return teile


def send(text):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        print("[Testmodus – kein Telegram konfiguriert]\n" + text)
        return False
    for teil in teilen(text):
        data = urllib.parse.urlencode(
            {"chat_id": chat, "text": teil, "disable_web_page_preview": "true"}
        ).encode()
        try:
            urllib.request.urlopen(
                f"https://api.telegram.org/bot{token}/sendMessage", data=data, timeout=20
            ).read()
        except Exception as e:  # Token nie ausgeben
            raise SystemExit(f"Telegram-Fehler: {type(e).__name__} {getattr(e, 'code', '')}")
    return True


if __name__ == "__main__":
    if len(sys.argv) > 1:
        for pfad in sys.argv[1:]:
            with open(pfad, encoding="utf-8") as f:
                send(f.read())
    else:
        send(sys.stdin.read())
