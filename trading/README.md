# Trading – Hebel-Scout mit Telegram

| Datei | Zweck |
|---|---|
| `playbook.md` | Regeln: Setups, KO-Wahl, Einsatz, Uhrzeiten |
| `ko_rechner.py` | Hebel, Einsatz, Chance/Risiko für einen Knock-out |
| `watch.json` | offene Positionen + aktive Ideen (liest der Kurs-Wächter) |
| `waechter.py` | prüft alle 15 Min Kurse, meldet KO-Gefahr, Stopp, Ziel, Einstieg |
| `telegram_send.py` | schickt Text an Telegram |
| `nachrichten/` | jede neue Datei hier geht sofort per Telegram raus |
| `journal.md` | Trade-Tagebuch |

## Ablauf
1. Claude-Scan (Mo–Fr 07:40, 13:40, 22:40 Uhr): sucht Ideen, schreibt den vollen Bericht
   nach `nachrichten/JJJJ-MM-TT-HHMM.txt` und Trigger nach `watch.json`, pusht.
2. GitHub Action „Telegram-Nachrichten“ schickt den Bericht sofort an Telegram.
3. GitHub Action „Kurs-Waechter“ prüft Mo–Fr alle 15 Min (ca. 7–23 Uhr) die Kurse und
   meldet, sobald ein Einstieg ausgelöst wird oder eine Position Gefahr läuft.

## Einrichtung (einmalig)
1. Telegram: @BotFather -> `/newbot` -> Namen wählen -> Token kopieren.
2. Dem neuen Bot eine Nachricht schicken (z. B. „hallo“).
3. Chat-ID holen: @userinfobot anschreiben, er antwortet mit deiner ID.
4. GitHub: Repo -> Settings -> Secrets and variables -> Actions -> New repository secret:
   `TELEGRAM_BOT_TOKEN` = Token, `TELEGRAM_CHAT_ID` = ID. Token nie in Chat oder Code!

## watch.json
```json
{
  "einstellungen": { "ko_warn_prozent": 5, "ko_kritisch_prozent": 2 },
  "positionen": [
    { "name": "Take-Two KO 199,91", "ticker": "TTWO", "richtung": "long",
      "ko": 199.91, "stopp": 229.5, "ziel": 260, "einstand_eur": 24.70 }
  ],
  "ideen": [
    { "ticker": "CIEN", "richtung": "long", "einstieg_ueber": 305, "stopp": 288,
      "ziel": 340, "ko_max": 250, "einsatz_eur": 20, "gueltig_bis": "2026-12-10",
      "erstellt": "2026-12-04-0740", "notiz": "Setup A, Glaubwürdigkeit 4/5" }
  ]
}
```
Short-Ideen: `"richtung": "short"` und `"einstieg_unter"` statt `"einstieg_ueber"`.
Ticker im Yahoo-Format (US: `TTWO`, Deutschland: `SAP.DE`). Alle Kurse in Basiswert-Währung.
