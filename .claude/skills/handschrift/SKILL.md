---
name: handschrift
description: Löst Schulaufgaben (Mathe, Deutsch, Englisch, Bio, Physik, Geschichte …) fehlerfrei und schreibt die Lösung in der echten Handschrift des Nutzers als PDF/PNG – auf kariertem, liniertem oder leerem Papier oder direkt in ein Arbeitsblatt. Nutzen, wenn der Nutzer Aufgaben/Hausaufgaben "in meiner Handschrift" gelöst haben will, ein Arbeitsblatt ausfüllen lassen will, oder irgendeinen Text handschriftlich (Brief, Karte, Notizen, Spickzettel-Layout) braucht. Auch bei "/handschrift".
---

# Handschrift – Aufgaben lösen und in deiner Schrift schreiben

Dieser Skill hat zwei Teile:
1. **Lösen** – die Aufgabe so sorgfältig lösen, dass sie stimmt (Schritte unten sind Pflicht).
2. **Schreiben** – die Lösung mit `scripts/schreiben.py` in der Handschrift des Nutzers ausgeben.
   Die Zeichen stammen aus seinen 4 Calligraphr-Vorlagen (`glyphen/`: 3 Varianten pro Buchstabe,
   2 pro Ziffer, dazu fast alle Satz- und Sonderzeichen in seiner Schrift).

`SKILL_DIR` = der Ordner, in dem diese SKILL.md liegt (im Repo: `.claude/skills/handschrift`).
Benötigt nur `python3`, `numpy`, `Pillow` (für `--hintergrund *.pdf` zusätzlich `pdftoppm`).

---

## Teil 1: Lösen – ohne Fehler

1. **Aufgabe vollständig erfassen.** Foto/PDF/Text genau lesen, jede Teilaufgabe (a, b, c …) auflisten.
   Ist etwas unleserlich oder mehrdeutig: kurz nachfragen statt raten.
2. **Klassenstufe & Erwartung ableiten** (Wortwahl, Rechenweg, Länge). Löse so, wie es in einer
   deutschen Schule erwartet wird:
   - Rechenweg zeigen, nicht nur das Ergebnis. Einheiten mitführen.
   - Dezimal**komma** (3,5), Malpunkt `\cdot`, Geteilt als `:` – Brüche als `\frac{}{}`.
   - Endergebnis **doppelt unterstreichen** (`==…==`), bei Textaufgaben zusätzlich **Antwortsatz**.
   - Deutsch/Englisch: vollständige Sätze, passende Textsorte (Erörterung, Inhaltsangabe, Brief …),
     Rechtschreibung nach aktueller Regel (ß/ss!), keine Gedankenstriche-Spielereien.
3. **Jedes Rechenergebnis maschinell nachprüfen**, bevor es geschrieben wird, z. B.:
   `python3 -c "from fractions import Fraction as F; print(F(2,3)*F(9,4))"`
   Gleichungen durch Einsetzen prüfen, Einheiten umrechnen und zurückrechnen, Prozentrechnung gegenrechnen.
   Fakten (Geschichte, Bio …) nur schreiben, wenn sie sicher sind.
4. **Natürlich klingen.** Formuliere wie ein guter Schüler der Klassenstufe, nicht wie ein Lehrbuch.
   Keine Wörter, die ein Schüler nie benutzen würde. Länge angemessen (eine Heftseite ist viel).

---

## Teil 2: Schreiben

### Ablauf
1. Lösung als Textdatei schreiben (Auszeichnung siehe unten), z. B. `loesungen/mathe-brueche.txt`.
2. Rendern:
   ```bash
   python3 SKILL_DIR/scripts/schreiben.py loesungen/mathe-brueche.txt -o loesungen/mathe-brueche.pdf
   ```
3. **Ergebnis selbst ansehen**: zusätzlich als PNG rendern (`-o …png`) und das Bild öffnen/ansehen.
   Prüfen: alles lesbar, nichts über den Rand, keine fehlenden Zeichen, Brüche/Hochzahlen richtig,
   Seitenumbrüche sinnvoll. **Alle `Hinweis:`-Zeilen auf stderr ernst nehmen** – sie nennen Zeichen,
   die es in der Handschrift nicht gibt; dann umformulieren (z. B. `∑` ausschreiben).
4. PDF an den Nutzer geben (in Claude Code: Datei mit SendUserFile schicken) und im Chat kurz
   erklären, wie man auf die Lösung kommt – damit er sie auch versteht.

### Auszeichnung im Text

| Schreibweise | Ergebnis |
|---|---|
| `# Aufgabe 1` / `## a)` | Überschrift, unterstrichen (`#` etwas größer) |
| `__wichtig__` | einfach unterstrichen |
| `==x = 5==` | doppelt unterstrichen (Endergebnis) |
| Leerzeile | Absatz (eine Zeile frei) |
| Einrückung mit Leerzeichen | rückt die Zeile ein |
| 3+ Leerzeichen mitten in der Zeile | Tabulator – in aufeinanderfolgenden Zeilen bündig (z. B. `2x + 3 = 11   \| -3`) |
| `\frac{3}{4}`, `1\frac{1}{2}` | Bruch mit Bruchstrich (verschachtelbar) |
| `x^2`, `x^{10}`, `a_1`, `a_{n+1}`, `²` `³` | Hoch-/Tiefstellung |
| `\sqrt{144}`, `\sqrt[3]{8}` | Wurzel |
| `\cdot \times \div \pm \approx \neq \le \ge` | · × ÷ ± ≈ ≠ ≤ ≥ |
| `\Rightarrow \Leftrightarrow \to` | ⇒ ⇔ → |
| `\pi \alpha \Delta \infty \angle \perp \in` `°` `€` | π α Δ ∞ ∠ ⊥ ∈ ° € |
| `$x^2$` | Formel-Klammern werden entfernt (LaTeX-Gewohnheit ist okay); `15 $`, `$ 20` oder `\$` bleiben Dollarzeichen |
| `*` | wird zum Malpunkt · (echtes Sternchen: `\ast`) |
| `{ }` | sind Gruppen-Klammern wie in LaTeX – geschweifte Klammer schreiben: `\{` `\}` |
| Sonderzeichen | `< > [ ] \| ~ ^ # $ £ % & @ „ “ ‘ ’` kommen direkt aus der Handschrift, `\backslash` für \ |
| `\|  457` (Zeile beginnt mit `\|`) | **Kästchenzeile**: jedes Zeichen in ein eigenes Kästchen (schriftliches Rechnen); Leerzeichen = leeres Kästchen |
| `\|-----` / `\|=====` | Strich / Doppelstrich unter der vorigen Kästchenzeile (Länge = Anzahl Zeichen) |
| `::seite` | neue Seite |
| `::abstand 2` | 2 Zeilen frei |
| `::rand 10` | ab jetzt 10 mm eingerückt (`::rand 0` zurück) |
| `::pos X Y [B]` | Grundlinie an Position X/Y in mm (von **oben links**), optional Breite B mm – zum Ausfüllen von Arbeitsblättern |

Zeilen werden automatisch umgebrochen, nie direkt vor oder nach `=`, `+`, `<` … .

**Schriftliches Rechnen** (stellengerecht, ein Zeichen pro Kästchen):
```
|  457
| +128
| ----
|  585
| ====
```
```
| 23·14
| -----
|   23
|    92
| -----
|   322
| =====
```
Ziffern spaltengenau untereinander setzen, Leerzeichen = leeres Kästchen. `|----` zieht den Strich
unter die Zeile davor, `|====` den Doppelstrich unter das Ergebnis.

**Äquivalenzumformungen** – Umformung mit 3+ Leerzeichen abtrennen, die Striche stehen dann bündig:
```
2x + 3 = 11   | -3
    2x = 8    | :2
    ==x = 4==
```

### Optionen (`schreiben.py --help`)

| Option | Standard | Bedeutung |
|---|---|---|
| `--papier` | `kariert` | `kariert`, `liniert`, `blanko`, `transparent` (PNG ohne Hintergrund zum Drüberlegen) |
| `--farbe` | `blau` | `blau`, `koenigsblau`, `schwarz`, `rot`, `gruen` oder `#RRGGBB` |
| `--stift` | `original` | `original` (Strichstärke wie Vorlage), `fein`, `kuli` (dünn, leicht körnig) |
| `--groesse` | 2.9 / 2.7 | x-Höhe in mm (Kleinbuchstaben) |
| `--zeilenabstand` | 8.5 | mm bei liniert/blanko/Arbeitsblatt |
| `--zeilen-kaestchen` | 2 | kariert: jede wievielte Kästchenlinie eine Zeile ist |
| `--rand` | `rechts` | Korrekturrand: `rechts`, `links`, `beide`, `kein` |
| `--links/--rechts/--oben/--unten` | 20/25/20/15 | Seitenränder in mm |
| `--umlaute` | `striche` | `striche` (deine Umlaut-Striche überall), `vorlage` (alle Originale, Ä teils mit Punkten), `punkte` |
| `--unruhe` | 1.0 | 0 = sehr ordentlich, 1 = natürlich, 2 = hastig |
| `--seed` | aus Text | anderer Seed = andere „Tagesform“ derselben Handschrift |
| `--scan` | aus | sieht aus wie eingescannt (leicht schief, Papierton) |
| `--hintergrund` | – | Arbeitsblatt (PDF/PNG/JPG) als Untergrund, mit `::pos` beschriften |
| `-o` | | `.pdf` (mehrseitig) oder `.png`/`.jpg` (bei mehreren Seiten `_1`, `_2` …) |

Gute Voreinstellungen:
- **Mathe/Physik**: Standard (kariert, blau).
- **Deutsch/Englisch/Geschichte**: `--papier liniert`.
- **Mit Kuli geschrieben**: `--stift kuli`.

### Arbeitsblatt ausfüllen
1. Blatt als PDF/Bild bekommen. Seite als PNG rendern (`pdftoppm -r 100 -png blatt.pdf seite`) und
   ansehen, um die Positionen der Schreiblinien/Lücken in mm zu bestimmen
   (A4 = 210 × 297 mm; bei 100 dpi ist 1 mm ≈ 3,94 px; y von oben gemessen).
2. Für jede Antwort `::pos X Y B` setzen: Y = Höhe der Schreiblinie minus ca. 1 mm.
   Bei Brüchen die Grundlinie ca. 3 mm höher legen oder Brüche als `3/4` schreiben, wenn wenig Platz ist.
   `--zeilenabstand` auf den Linienabstand des Blatts setzen (oft 8–10 mm).
3. `python3 SKILL_DIR/scripts/schreiben.py antworten.txt -o ausgefuellt.pdf --hintergrund blatt.pdf --zeilenabstand 9`
4. Ergebnis als PNG ansehen und Positionen nachjustieren, bis nichts gedruckten Text überdeckt.
   Mehrseitige Blätter: `::seite` springt zur nächsten Seite des Hintergrunds.

### Eigene Schriftdatei
`schrift/MeineHandschrift.otf` (gebaut mit `scripts/schrift_bauen.py`) ist die Handschrift als
installierbare Schrift für Word, Pages, GoodNotes usw. (Stilsatz 1 = zweite Buchstabenvariante).
Für Abgaben ist `schreiben.py` realistischer (Variantenwechsel, Zittern, Brüche, Kästchen).

### Grenzen (ehrlich bleiben)
- Zeichnungen, Diagramme, Graphen und Tabellen mit Linien kann das Skript nicht zeichnen –
  dann dem Nutzer sagen, was er selbst ergänzen muss (oder beschreiben, wie es aussehen soll).
- Zeichen außerhalb der Vorlage (z. B. `∑`, `✓`, kyrillisch) werden ausgelassen (stderr-Hinweis).
- Nicht aus der Vorlage, sondern im Strich deiner Schrift nachgezeichnet: `× ÷ · ≈ ≠ → ⇒ ⇔ π α Δ ∞ € ° √ ∠ ⊥ ∈`.
- Dein `<` und `>` sind klein und flach geschrieben (wie in deiner Vorlage) – in Mathe-Abgaben
  beim Kontrollieren darauf achten, dass sie eindeutig lesbar sind.

### Handschrift erweitern / neu einlesen
Neue ausgefüllte Calligraphr-Vorlagen nach `vorlagen/` legen, in `vorlagen/vorlagen.json`
eintragen, welches Zeichen in welchem Feld steht, dann (braucht `pikepdf` + `pdftoppm`):
```bash
python3 SKILL_DIR/scripts/extrahieren.py --vorlagen vorlagen --ziel SKILL_DIR/glyphen
```
Mehr Varianten pro Buchstabe (z. B. eine dritte Vorlage mit a–z) machen das Schriftbild noch echter.
