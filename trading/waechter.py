#!/usr/bin/env python3
"""Kurs-Wächter: prüft alle 15 Minuten die Positionen und Ideen aus trading/watch.json
und meldet sofort per Telegram, wenn
  - ein KO gefährlich nah kommt (< 5 %, < 2 %) oder erreicht ist,
  - ein Stopp oder Ziel erreicht ist,
  - eine Idee ihren Einstiegs-Trigger erreicht oder ungültig wird.
Jede Meldung kommt nur einmal (Status in --state).

Test ohne Internet: python3 trading/waechter.py --test-kurs TTWO=225 MRVL=150
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from telegram_send import send  # noqa: E402

BERLIN = ZoneInfo("Europe/Berlin")
UA = {"User-Agent": "Mozilla/5.0"}


def kurs_yahoo(ticker):
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ticker)}"
           "?interval=5m&range=1d&includePrePost=true")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=15) as r:
        res = json.load(r)["chart"]["result"][0]
    closes = [c for c in res.get("indicators", {}).get("quote", [{}])[0].get("close", []) if c]
    return float(closes[-1]) if closes else float(res["meta"]["regularMarketPrice"])


def kurs_stooq(ticker):
    sym = ticker.lower() if "." in ticker else ticker.lower() + ".us"
    url = f"https://stooq.com/q/l/?s={sym}&f=sd2t2c&h&e=csv"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=15) as r:
        zeile = r.read().decode().strip().splitlines()[-1].split(",")
    return float(zeile[-1])


def kurs(ticker):
    for quelle in (kurs_yahoo, kurs_stooq):
        try:
            return quelle(ticker)
        except Exception as e:
            print(f"{quelle.__name__}({ticker}) fehlgeschlagen: {e}")
    return None


def fmt(x):
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pruefe_position(p, k, cfg):
    s = 1 if p.get("richtung", "long") == "long" else -1
    name = p["name"]
    abst = s * (k - p["ko"]) / k * 100
    out = []
    if abst <= 0:
        out.append(("ko", f"🚨 {name}: {p['ticker']} bei {fmt(k)} $ hat den KO {fmt(p['ko'])} erreicht – Schein vermutlich ausgeknockt. In der App prüfen."))
    elif abst < cfg.get("ko_kritisch_prozent", 2):
        out.append(("ko2", f"🚨 {name}: nur noch {str(round(abst,1)).replace('.', ',')} % bis KO ({p['ticker']} {fmt(k)} $, KO {fmt(p['ko'])}). Jetzt entscheiden: verkaufen oder Totalverlust riskieren."))
    elif abst < cfg.get("ko_warn_prozent", 5):
        out.append(("ko5", f"⚠️ {name}: nur noch {str(round(abst,1)).replace('.', ',')} % bis KO ({p['ticker']} {fmt(k)} $, KO {fmt(p['ko'])}). Verkauf prüfen."))
    if p.get("stopp") and s * (k - p["stopp"]) <= 0:
        out.append(("stopp", f"🔴 {name}: Stopp {fmt(p['stopp'])} erreicht ({p['ticker']} {fmt(k)} $). Laut Plan verkaufen."))
    if p.get("ziel") and s * (k - p["ziel"]) >= 0:
        out.append(("ziel", f"✅ {name}: Ziel {fmt(p['ziel'])} erreicht ({p['ticker']} {fmt(k)} $). Laut Plan Gewinn mitnehmen."))
    return out


def pruefe_idee(i, k, jetzt):
    s = 1 if i.get("richtung", "long") == "long" else -1
    trigger = i.get("einstieg_ueber") if s == 1 else i.get("einstieg_unter")
    name = f"{'LONG' if s == 1 else 'SHORT'} {i['ticker']}"
    out = []
    if i.get("stopp") and s * (k - i["stopp"]) <= 0:
        out.append(("ungueltig", f"❌ Idee {name} ungültig: Kurs {fmt(k)} $ hat den Stopp {fmt(i['stopp'])} vor dem Einstieg erreicht. Nicht kaufen."))
    elif trigger and s * (k - trigger) >= 0:
        zeit = jetzt.hour * 60 + jetzt.minute
        hinweis = "" if 15 * 60 + 45 <= zeit <= 21 * 60 + 30 else " Laut Playbook erst zwischen 15:45 und 21:30 kaufen."
        teile = [f"🟢 EINSTIEG {name}: Kurs {fmt(k)} $ {'über' if s == 1 else 'unter'} {fmt(trigger)}"]
        if i.get("stopp"):
            teile.append(f"Stopp {fmt(i['stopp'])}")
        if i.get("ziel"):
            teile.append(f"Ziel {fmt(i['ziel'])}")
        if i.get("ko_max"):
            teile.append(f"KO {'≤' if s == 1 else '≥'} {fmt(i['ko_max'])}")
        if i.get("einsatz_eur"):
            teile.append(f"max. {i['einsatz_eur']} €")
        text = " | ".join(teile) + "." + hinweis
        if i.get("notiz"):
            text += f"\n{i['notiz']}"
        text += "\nKurs und KO vor dem Kauf in der Trade-Republic-App prüfen."
        out.append(("einstieg", text))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--watch", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "watch.json"))
    ap.add_argument("--state", default=".waechter-state.json")
    ap.add_argument("--test-kurs", nargs="*", default=[], help="TICKER=KURS statt Live-Kurs")
    a = ap.parse_args()

    with open(a.watch, encoding="utf-8") as f:
        w = json.load(f)
    try:
        with open(a.state, encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, ValueError):
        state = {}

    jetzt = dt.datetime.now(BERLIN)
    heute = jetzt.date().isoformat()
    test = {t.split("=")[0].upper(): float(t.split("=")[1]) for t in a.test_kurs}
    cfg = w.get("einstellungen", {})

    ideen = [i for i in w.get("ideen", []) if i.get("gueltig_bis", "9999") >= heute]
    ticker = sorted({x["ticker"] for x in w.get("positionen", []) + ideen})
    kurse = {t: test.get(t.upper()) if t.upper() in test else kurs(t) for t in ticker}

    meldungen = []
    for p in w.get("positionen", []):
        k = kurse.get(p["ticker"])
        if k:
            for typ, text in pruefe_position(p, k, cfg):
                meldungen.append((f"pos|{p['name']}|{typ}|{heute}", text))
    for i in ideen:
        k = kurse.get(i["ticker"])
        if k:
            for typ, text in pruefe_idee(i, k, jetzt):
                meldungen.append((f"idee|{i['ticker']}|{i.get('erstellt', '')}|{typ}", text))

    neu = [(key, text) for key, text in meldungen if key not in state]
    print(f"{jetzt:%d.%m. %H:%M} Kurse: " + ", ".join(f"{t} {v}" for t, v in kurse.items()))
    if neu:
        send("\n\n".join(text for _, text in neu))
        for key, _ in neu:
            state[key] = jetzt.isoformat()
    else:
        print("Keine neuen Meldungen.")

    grenze = (jetzt - dt.timedelta(days=30)).isoformat()
    state = {k: v for k, v in state.items() if v >= grenze}
    with open(a.state, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1)


if __name__ == "__main__":
    main()
