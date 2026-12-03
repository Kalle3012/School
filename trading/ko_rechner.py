#!/usr/bin/env python3
"""Knock-out-Rechner: Hebel, Puffer, Einsatz und Szenarien für einen Trade.

Beispiel Long:  python3 trading/ko_rechner.py --kurs 296 --ko 240 --stopp 275 --ziel 340 --bewegung 9
Beispiel Short: python3 trading/ko_rechner.py --short --kurs 100 --ko 120 --stopp 108 --ziel 85
"""
import argparse


def main():
    p = argparse.ArgumentParser(description="Knock-out-Rechner")
    p.add_argument("--kurs", type=float, required=True, help="aktueller Aktienkurs")
    p.add_argument("--ko", type=float, required=True, help="KO-Schwelle")
    p.add_argument("--stopp", type=float, help="Stopp am Aktienkurs")
    p.add_argument("--ziel", type=float, help="Kursziel")
    p.add_argument("--bewegung", type=float, help="erwartete Bewegung in %% (z. B. 9 oder 22)")
    p.add_argument("--risiko", type=float, default=5.0, help="max. Verlust bis Stopp in € (Standard 5)")
    p.add_argument("--short", action="store_true", help="Short-Knock-out")
    a = p.parse_args()

    s = -1 if a.short else 1
    abstand = s * (a.kurs - a.ko) / a.kurs * 100
    if abstand <= 0:
        raise SystemExit("KO liegt auf der falschen Seite des Kurses.")
    hebel = 100 / abstand
    richtung = "Short" if a.short else "Long"
    print(f"{richtung} | Kurs {a.kurs:g} | KO {a.ko:g}")
    print(f"KO-Abstand: {abstand:.1f} %   Hebel: ~{hebel:.1f}x")

    warn = []
    if hebel > 5:
        warn.append("Hebel über 5x – gegen Regel 1")

    if a.bewegung:
        if abstand < a.bewegung:
            warn.append(f"KO liegt INNERHALB der erwarteten Bewegung ({a.bewegung:g} %) – hohe KO-Gefahr")
        elif abstand < 2 * a.bewegung:
            warn.append(f"KO-Abstand < 2× erwartete Bewegung ({2*a.bewegung:g} %) – über Zahlen zu knapp")

    def wert(kurs):  # Wert des Scheins relativ zum Einsatz (ohne Aufgeld/Spread)
        innen = s * (kurs - a.ko)
        return max(innen, 0) / (s * (a.kurs - a.ko))

    if a.stopp:
        st = s * (a.kurs - a.stopp) / a.kurs * 100
        if st <= 0:
            raise SystemExit("Stopp liegt auf der falschen Seite des Kurses.")
        verlust_pct = (1 - wert(a.stopp)) * 100
        einsatz = a.risiko / (verlust_pct / 100)
        print(f"Stopp: {a.stopp:g} ({st:.1f} % weg) -> Schein −{verlust_pct:.0f} %")
        print(f"Einsatz für max. {a.risiko:g} € Verlust: {einsatz:.0f} € (+1 € Gebühr je Order)")
        if s * (a.stopp - a.ko) / a.kurs * 100 < st:
            warn.append("KO liegt näher am Stopp als der Stopp am Kurs – KO weiter weg wählen")
        if a.ziel:
            zt = s * (a.ziel - a.kurs) / a.kurs * 100
            gewinn_pct = (wert(a.ziel) - 1) * 100
            print(f"Ziel: {a.ziel:g} ({zt:+.1f} %) -> Schein {gewinn_pct:+.0f} % = ~{einsatz*gewinn_pct/100:.0f} €")
            crv = zt / st
            print(f"Chance/Risiko: {crv:.1f} : 1")
            if crv < 2:
                warn.append("Chance/Risiko unter 2 : 1 – Trade lohnt sich auf Dauer kaum")

    print("\nSzenarien Aktie -> Schein:")
    for m in (-20, -10, -5, 5, 10, 20):
        k = a.kurs * (1 + m / 100)
        w = wert(k)
        txt = "KO! wertlos" if w == 0 else f"{(w-1)*100:+.0f} %"
        print(f"  Aktie {m:+d} % ({k:.2f}): {txt}")

    if warn:
        print("\nWARNUNG:")
        for w in warn:
            print("  - " + w)
    else:
        print("\nPasst zu den Regeln.")


if __name__ == "__main__":
    main()
