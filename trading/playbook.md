# Hebel-Playbook (Knock-outs, 1–7 Tage)

Stand 03.12.2026. Ziel: jeden Trade nach denselben Regeln planen, damit Glück und
Können auseinanderzuhalten sind.

## Was die Forschung sagt (kurz)

- BaFin-Studie Turbos 2019–2023: ~74 % der Privatkunden mit Verlust, Erfahrung half
  nicht. Seit 16.06.2026 Pflicht-Wissenstest vor dem Kauf. -> Der Vorteil kommt nur aus
  Disziplin (kleine Verluste, größere Gewinne), nicht aus "besseren Tipps".
- Day-Trader in Brasilien/Taiwan: über längere Zeit verdienen nur ~1–3 % dauerhaft Geld.
- Kursdrift nach Zahlen (PEAD) ist bei großen, liquiden Aktien klein geworden, aber
  starke Zahlen + erhöhte Prognose + Schlusskurs nahe Tageshoch ist weiter das beste
  kurzfristige Signal für ein paar Tage.
- Stocktwits/Reddit-Stimmung sagt den nächsten Tag im Schnitt **nicht** voraus. Plötzlich
  viel Aufmerksamkeit -> eher danach fallende Kurse. Stimmung also nur als Warnsignal nutzen.
- Optionsmarkt ("erwartete Bewegung") ist eine faire Schätzung, wie weit die Aktie nach
  Zahlen springt – genau das braucht man für den KO-Abstand.

## Marktampel (vor jedem Trade)

| Ampel | Bedingung | Folge |
|---|---|---|
| Grün | Nasdaq-100 über 50-Tage-Linie, VIX < 20 | Long-Setups normal |
| Gelb | Index an der 50-Tage-Linie oder VIX 20–25 | halber Einsatz, Hebel max. 3x |
| Rot | Index unter 50-Tage-Linie, VIX > 25 | nur Short-Setups oder Pause |

## Die 4 Setups

**A – Zahlen-Fortsetzung Long** (bestes Setup)
- Zahlen + Prognose besser als erwartet, Gap auf > 5 %, Umsatz am Tag > 2× normal
- Tag 1 schließt im oberen Drittel der Tagesspanne
- Einstieg: Tag 2 oder 3, wenn die Aktie über das Hoch von Tag 1 steigt
- Stopp: unter dem Tief von Tag 1 (Aktienkurs) · Ziel: 2× Stopp-Abstand · max. 5 Tage

**B – Zahlen-Fortsetzung Short** (Spiegelbild)
- Prognose gesenkt, Gap runter > 5 %, Schluss im unteren Drittel
- Einstieg unter dem Tief von Tag 1 · Stopp über dem Hoch von Tag 1
- Nicht bei Aktien, die vorher schon > 40 % gefallen sind (Erholungsgefahr)

**C – Rücksetzer im Aufwärtstrend Long**
- Aktie über 50- und 200-Tage-Linie, fällt 3–5 Tage zurück an die 20- oder 50-Tage-Linie
- Einstieg, wenn ein Tag über dem Hoch des Vortags schließt
- Stopp unter dem Tief des Rücksetzers · Ziel: letztes Hoch

**D – Gescheiterte Erholung Short**
- Aktie unter 50- und 200-Tage-Linie, erholt sich an die 20/50-Tage-Linie und dreht
- Einstieg unter dem Tief des Umkehrtags · Stopp über dem Erholungshoch
- Nie bei viel Leerverkauf (> 15 % Short Interest) oder Hype-Aktien (Squeeze)

Kein Setup = kein Trade. "Fällt schon so viel, muss ja steigen" ist kein Setup.

## KO-Wahl (das Wichtigste)

1. **Stopp zuerst** am Aktienkurs festlegen (aus dem Setup).
2. **KO deutlich hinter den Stopp**: KO-Abstand ≥ 2× Stopp-Abstand, mindestens aber
   ≥ erwartete Bewegung der Haltedauer. Faustformel erwartete Bewegung:
   Tagesschwankung (ATR % ) × √Haltetage. Tech-Aktie mit 4 % ATR, 5 Tage -> ~9 %.
3. Hebel ergibt sich dann von selbst: Hebel ≈ Kurs / (Kurs − KO). 20 % Abstand ≈ 5x.
4. Über Zahlen: KO-Abstand ≥ 2× erwartete Bewegung (bei ±22 % also ≥ 44 % -> ~2x),
   sonst Aktie direkt oder gar nicht.
5. Short-KOs brauchen mehr Abstand als Long-KOs (Squeezes, Übernahme-Gerüchte).

## Einsatz

- Verlust bis Stopp ≤ 5 € pro Trade (bei 100 € Trading-Topf). Einsatz = 5 € ÷ (Hebel ×
  Stopp-Abstand in %). Rechner macht das.
- Max. 3 offene Hebel-Trades gleichzeitig, max. 2 in derselben Branche (z. B. Chips).
- Nach 3 Verlusten in Folge: 1 Woche Pause und Trades durchgehen.

## Wann reingehen (Trade Republic, US-Aktien)

- **15:45–21:30 Uhr** (US-Börse offen) – davor/danach sind die Spannen bei US-Basiswerten
  breiter, und Kurssprünge vor US-Eröffnung lösen KOs aus.
- Nicht in den ersten 15 Minuten nach 15:30 kaufen (wilde Ausschläge).
- Limit-Order statt Market-Order.
- Keine neuen Trades vor: Arbeitsmarktbericht (1. Freitag, 14:30), Inflation (CPI),
  Fed-Zinsentscheid (20:00 Uhr) – frühestens 1 Stunde danach.

## Raus

- Stopp am Aktienkurs erreicht -> sofort verkaufen, nicht hoffen.
- Ziel erreicht -> komplett verkaufen (1 € Gebühr, kein Teilverkauf bei kleinen Beträgen).
- Haltedauer vorbei ohne Bewegung -> verkaufen. Totes Kapital.
- Am Freitag vor einem großen Termin offene Gewinne lieber mitnehmen.

## Tagebuch

Nach jedem Trade in `trading/journal.md`: Datum, Setup, Einstieg, Stopp, Ausstieg, € und
ob ich mich an die Regeln gehalten habe. Nach 20 Trades: welches Setup funktioniert für mich?
