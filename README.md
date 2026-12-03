# School – Aufgaben in meiner Handschrift

Ein Claude-Skill, der Schulaufgaben sorgfältig löst und die Lösung in **meiner echten Handschrift**
ausgibt – als PDF/PNG auf kariertem oder liniertem Papier oder direkt in ein Arbeitsblatt.
Die Buchstaben stammen aus meinen ausgefüllten Calligraphr-Vorlagen (`vorlagen/`).

![Beispiel Mathe](beispiele/mathe.png)

## Benutzen

**Mit Claude Code in diesem Repo:** einfach fragen, z. B.
> Löse die Aufgaben auf dem Foto und schreib sie in meiner Handschrift.

oder `/handschrift`. Der Skill liegt in `.claude/skills/handschrift/` und wird automatisch geladen.

**In der Claude-App (claude.ai):** `handschrift-skill.zip` in den Einstellungen im Bereich
*Skills* hochladen – dann funktioniert es auch im normalen Chat.

**Direkt im Terminal:**
```bash
python3 .claude/skills/handschrift/scripts/schreiben.py beispiele/mathe.txt -o mathe.pdf
python3 .claude/skills/handschrift/scripts/schreiben.py beispiele/deutsch.txt -o deutsch.pdf --papier liniert --stift kuli
python3 .claude/skills/handschrift/scripts/schreiben.py beispiele/arbeitsblatt-antworten.txt \
    -o ausgefuellt.pdf --hintergrund beispiele/arbeitsblatt.pdf --zeilenabstand 9
```
Alle Optionen und die Textauszeichnung (Brüche, Wurzeln, Hochzahlen, doppelt unterstreichen,
schriftliches Rechnen in Kästchen, Tabulatoren für Umformungen …) stehen in
[`.claude/skills/handschrift/SKILL.md`](.claude/skills/handschrift/SKILL.md).
Benötigt nur Python 3 mit `numpy` und `Pillow`.

## Was drin ist

| Pfad | Inhalt |
|---|---|
| `.claude/skills/handschrift/SKILL.md` | Anleitung für Claude: lösen, nachprüfen, schreiben, kontrollieren |
| `.claude/skills/handschrift/scripts/schreiben.py` | Schreibt Text in meiner Handschrift (PDF/PNG) |
| `.claude/skills/handschrift/scripts/extrahieren.py` | Schneidet die Zeichen aus den Calligraphr-Vorlagen aus |
| `.claude/skills/handschrift/scripts/schrift_bauen.py` | Baut daraus eine installierbare Schrift (.otf) |
| `.claude/skills/handschrift/glyphen/` | 249 ausgeschnittene Zeichen (3 Varianten pro Buchstabe, 2 pro Ziffer) |
| `schrift/MeineHandschrift.otf` | Meine Handschrift als Schriftart für Word, Pages, GoodNotes … |
| `vorlagen/` | Die ausgefüllten Calligraphr-Vorlagen + Zuordnung der Felder |
| `beispiele/` | Beispiel-Eingaben und fertige Ausgaben |

## Warum es echt aussieht
- Jeder Buchstabe existiert dreimal (jede Ziffer zweimal) und wird abwechselnd benutzt – kein Buchstabe sieht zweimal gleich aus.
- Die Strichstärke ist über alle Vorlagen angeglichen; die Stiftfarbe der Vorlage ist egal (auch weiße Tinte aus dem Dunkelmodus).
- Jedes Zeichen wird minimal gedreht, geschert, skaliert und verschoben; Zeilen laufen leicht schief.
- Buchstabenabstände werden am tatsächlichen Umriss gemessen (wie beim echten Schreiben), nicht per Kasten.
- Größe und Grundlinie der Vorlagen wurden vereinheitlicht, aber nur teilweise – die Eigenheiten bleiben.
- Zeichen, die nicht in der Vorlage stehen (`× ÷ ≈ ≠ → ⇒ π € °` …), werden mit derselben Strichstärke „gezeichnet“; `≤ ≥ ≠ ±` werden aus deinen eigenen `< > = +` zusammengesetzt.

## Handschrift verbessern
Mehr Varianten = noch echter. Eine weitere Calligraphr-Vorlage (z. B. a–z, A–Z, 0–9 nochmal) ausfüllen,
nach `vorlagen/` legen, in `vorlagen/vorlagen.json` eintragen und neu einlesen:
```bash
pip install pikepdf      # und poppler-utils für pdftoppm
python3 .claude/skills/handschrift/scripts/extrahieren.py
python3 .claude/skills/handschrift/scripts/schrift_bauen.py -o schrift/MeineHandschrift.otf
```
Danach `handschrift-skill.zip` neu packen (`cd .claude/skills && zip -r ../../handschrift-skill.zip handschrift`).
