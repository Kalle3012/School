---
name: hebel-scout
description: Sucht Hebel-Trade-Ideen (Knock-outs long und short) für die kommende Woche nach festen Regeln und gibt für jede Idee Einstieg, Stopp, Ziel, KO-Abstand und Einsatz an. Nutzen, wenn der Nutzer nach Hebel-Trades, Knock-outs, Turbos, Long/Short-Ideen, "was soll ich traden" oder einem Wochen-Scan fragt. Auch bei "/hebel-scout".
---

# Hebel-Scout

Ziel: wenige, regelkonforme Ideen mit klaren Zahlen, keine Wetten auf Gefühl.
Grundlage ist `trading/playbook.md` (Setups, KO-Regeln, Zeiten) und der Rechner
`trading/ko_rechner.py`. Lies das Playbook zuerst, jedes Mal.

## Ablauf

1. **Stand holen.** Letzte Datei in `trading/` lesen (Positionen, Regeln, Termine).
   Offene Positionen zuerst prüfen: Ziel erreicht? Stopp gerissen? Termin vor der Tür?
2. **Marktampel.** Nasdaq-100 und S&P 500: über/unter 50-Tage-Linie? VIX über 25?
   Wichtige Termine der Woche (Arbeitsmarkt, Inflation, Fed). Ampel rot -> nur Shorts
   oder gar nichts; gelb -> halber Einsatz; grün -> normal.
3. **Kandidaten suchen** (WebSearch, mehrere Suchen in einem Zug): Zahlen der letzten
   5 Handelstage mit großem Gap, Zahlen der kommenden Woche, Aktien an der 20-/50-Tage-Linie
   im intakten Trend, Abwärtstrends mit gescheiterter Erholung. Nur liquide US-/DE-Aktien
   mit Knock-outs bei Trade Republic.
4. **Filtern** mit den Setups A–D aus dem Playbook. Was in kein Setup passt, fliegt raus.
   Lieber 0 Ideen als eine schlechte.
5. **Rechnen** für jede Idee: `python3 trading/ko_rechner.py --kurs .. --ko .. --stopp .. --ziel .. --bewegung ..`
   KO muss außerhalb der erwarteten Bewegung liegen (Playbook, Abschnitt KO-Wahl).
6. **Ausgabe** als Tabelle, max. 3 Ideen, je: Richtung, Setup, Einstieg (Kurs-Trigger
   + Uhrzeit), Stopp (Aktienkurs), Ziel, KO-Schwelle, Hebel, Einsatz in €, Gültig bis,
   was die Idee ungültig macht. Dazu ehrlich: Trefferquote solcher Setups liegt grob bei
   40–55 %, der Gewinn kommt aus Ziel > Stopp, nicht aus Treffsicherheit.
7. **Speichern** als `trading/JJJJ-MM-TT-scan.md` und committen.

## Harte Regeln (nie brechen, auch wenn der Nutzer drängt – dann Risiko klar benennen)

- Kursdaten aus Suchen können veraltet sein: jede Zahl mit Datum/Quelle versehen und
  den Nutzer bitten, Kurs und KO in der TR-App vor dem Kauf gegenzuprüfen.
- Keine Penny-Stocks, keine Aktien < 2 Mrd. $ Börsenwert, keine Meme-/Squeeze-Kandidaten
  als Short.
- Kein Hebel-Trade über Zahlen hinweg, außer KO-Abstand ≥ 2× erwartete Bewegung.
- Keine Gewinn-Garantie und kein "sicher" – es sind Wahrscheinlichkeiten.
