#!/usr/bin/env python3
"""Schneidet die Handschrift-Zeichen aus ausgefüllten Calligraphr-Vorlagen aus.

Aufruf (aus dem Repo-Wurzelordner):
    python3 .claude/skills/handschrift/scripts/extrahieren.py \
        --vorlagen vorlagen --ziel .claude/skills/handschrift/glyphen

Was passiert:
  * Jede PDF-Seite wird zweimal gerendert: einmal nur das Raster der Vorlage,
    einmal nur die Tinte (die Handschrift liegt bei iOS-Markup als Annotation
    über der Vorlage). So bleibt kein einziger Rasterstrich an den Zeichen hängen.
  * Das Raster wird automatisch erkannt, jedes Feld bekommt sein Zeichen aus
    vorlagen.json.
  * Größe und Grundlinie werden vereinheitlicht: Kleinbuchstaben bekommen eine
    gemeinsame x-Höhe, Großbuchstaben eine gemeinsame Versalhöhe usw. – aber nur
    teilweise, damit die natürliche Unregelmäßigkeit erhalten bleibt.
  * Ergebnis: glyphen/<name>.png (Graustufen-Alpha) + glyphen/glyphen.json.

Benötigt: pikepdf, numpy, Pillow und pdftoppm (poppler-utils).
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from collections import deque

import numpy as np
from PIL import Image, ImageFilter

DPI = 600            # Renderauflösung beim Ausschneiden
PPU = 110            # gespeicherte Pixel pro x-Höhe (Einheit)

# --- Zeichenklassen -------------------------------------------------------
X_KLEIN = set("acemnorsuvwxz")
OBERLAENGE = set("bdfhklt")
UNTERLAENGE = set("gpqy")
GROSS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
ZIFFERN = set("0123456789")
UMLAUT_BASIS = {"ä": "a", "ö": "o", "ü": "u", "Ä": "A", "Ö": "O", "Ü": "U"}

# Satzzeichen: (Anker, Zielposition in Einheiten der x-Höhe; Grundlinie = 0).
# "unten"/"oben"/"mitte" beziehen sich auf die Tinte des Zeichens.
# Werte mit "C" werden später mit der Versalhöhe ersetzt.
SATZZEICHEN = {
    ".": ("unten", 0.0),
    ",": ("oben", 0.24),
    ":": ("unten", 0.0),
    ";": ("oben", 0.95),
    "!": ("unten", 0.0),
    "?": ("unten", 0.0),
    "'": ("oben", "C"),
    "\"": ("oben", "C"),
    "-": ("mitte", 0.52),
    "+": ("mitte", 0.58),
    "=": ("mitte", 0.55),
    "(": ("mitte", "C/2-0.12"),
    ")": ("mitte", "C/2-0.12"),
    "/": ("mitte", "C/2-0.08"),
    "%": ("unten", 0.0),
    "&": ("unten", 0.0),
    "@": ("unten", -0.12),
    "¨": ("unten", 1.25),
    "#": ("unten", 0.0),
    "$": ("mitte", "C/2"),
    "£": ("unten", 0.0),
    "*": ("oben", "C"),
    "^": ("oben", "C"),
    "<": ("mitte", 0.55),
    ">": ("mitte", 0.55),
    "~": ("mitte", 0.52),
    "_": ("unten", -0.28),
    "`": ("oben", "C"),
    "‘": ("oben", "C"),
    "’": ("oben", "C"),
    "“": ("oben", "C"),
    "”": ("oben", "C"),
    "[": ("mitte", "C/2-0.12"),
    "]": ("mitte", "C/2-0.12"),
    "{": ("mitte", "C/2-0.12"),
    "}": ("mitte", "C/2-0.12"),
    "|": ("mitte", "C/2-0.12"),
    "\\": ("mitte", "C/2-0.08"),
}
# Zielhöhen (in x-Höhen) für Zeichen, deren Größe in den Vorlagen stark schwankt
ZIELHOEHE = {
    "(": "C+0.55", ")": "C+0.55", "[": "C+0.55", "]": "C+0.55", "{": "C+0.55", "}": "C+0.55",
    "|": "C+0.55", "/": "C+0.3", "\\": "C+0.3", "<": "0.85", ">": "0.85", "$": "C+0.35",
    "£": "C", "#": "C*0.95", "!": "C*0.97", "?": "C*0.97", "%": "C*0.97", "&": "C*0.97", "@": "C*1.15",
}


def log(*a):
    print(*a, file=sys.stderr)


# --- PDF in Vorlage und Tinte zerlegen ------------------------------------
def rendern(pdf, tmp):
    import pikepdf
    basis = os.path.join(tmp, os.path.splitext(os.path.basename(pdf))[0])
    p = pikepdf.open(pdf)
    for pg in p.pages:
        if "/Annots" in pg:
            del pg["/Annots"]
    p.save(basis + "_bg.pdf")
    p = pikepdf.open(pdf)
    for pg in p.pages:
        pg.Contents = p.make_stream(b"")
        # Stiftfarbe egal machen: Farbdaten der Tintenbilder schwarz färben, nur die
        # Form (SMask) bleibt. So klappt es auch mit weißer Tinte (iOS-Dunkelmodus),
        # Bleistift-Grau oder bunten Stiften.
        for an in pg.get("/Annots", []):
            ap = an.get("/AP")
            if ap is None or "/N" not in ap:
                continue
            for _, xo in ap.N.get("/Resources", {}).get("/XObject", {}).items():
                if xo.get("/Subtype") != "/Image" or xo.get("/SMask") is None:
                    continue
                w, h = int(xo.Width), int(xo.Height)
                xo.write(bytes(w * h))
                xo.ColorSpace = pikepdf.Name.DeviceGray
                xo.BitsPerComponent = 8
                for k in ("/DecodeParms", "/Decode", "/Intent"):
                    if k in xo:
                        del xo[k]
    p.save(basis + "_ink.pdf")
    seiten = []
    for teil in ("bg", "ink"):
        subprocess.run(["pdftoppm", "-r", str(DPI), "-gray", "-png",
                        f"{basis}_{teil}.pdf", f"{basis}_{teil}"], check=True)
    n = len(p.pages)
    for i in range(1, n + 1):
        def lade(teil):
            kand = [f for f in os.listdir(tmp)
                    if f.startswith(os.path.basename(basis) + f"_{teil}-") and f.endswith(".png")]
            kand.sort()
            return np.array(Image.open(os.path.join(tmp, kand[i - 1])).convert("L")).astype(np.float32)
        seiten.append((lade("bg"), lade("ink")))
    return seiten


def gruppieren(idx, abstand=3):
    gr = []
    for i in idx:
        if gr and i - gr[-1][-1] <= abstand:
            gr[-1].append(i)
        else:
            gr.append([i])
    return [int(round(np.mean(g))) for g in gr]


def raster_finden(bg):
    """Liefert Liste von Zeilen: (y_label, y_body_oben, y_body_unten, [x-Linien])."""
    h, w = bg.shape
    dunkel = bg < 200
    zeilen = gruppieren(np.where(dunkel[:, int(w * 0.15):int(w * 0.8)].mean(1) > 0.5)[0])
    # Paare: dünner Beschriftungsstreifen, dann hohes Schreibfeld
    ergebnis = []
    for a, b, c in zip(zeilen, zeilen[1:], zeilen[2:]):
        if (b - a) < 0.35 * (c - b):
            band = dunkel[b + 8:c - 8]
            xs = gruppieren(np.where(band.mean(0) > 0.9)[0])
            ergebnis.append((a, b, c, xs))
    return ergebnis


def komponenten(maske):
    """8er-Nachbarschaft, gibt Liste (fläche, y0, y1, x0, x1, pixelindizes)."""
    h, w = maske.shape
    lab = np.zeros(maske.shape, np.int32)
    erg = []
    ys, xs = np.nonzero(maske)
    for sy, sx in zip(ys, xs):
        if lab[sy, sx]:
            continue
        n = len(erg) + 1
        q = deque([(sy, sx)])
        lab[sy, sx] = n
        pix = []
        while q:
            y, x = q.popleft()
            pix.append((y, x))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < h and 0 <= xx < w and maske[yy, xx] and not lab[yy, xx]:
                        lab[yy, xx] = n
                        q.append((yy, xx))
        p = np.array(pix)
        erg.append(dict(flaeche=len(p), y0=p[:, 0].min(), y1=p[:, 0].max(),
                        x0=p[:, 1].min(), x1=p[:, 1].max(), id=n))
    return erg, lab


def zeichen_ausschneiden(bg, ink, belegung):
    roh = []
    zeilen = raster_finden(bg)
    for zi, zeile in enumerate(belegung):
        if zi >= len(zeilen):
            raise SystemExit(f"Zeile {zi} nicht im Raster gefunden")
        _, y0, y1, xs = zeilen[zi]
        for si, ch in enumerate(zeile):
            if ch is None:
                continue
            flecken_weg = False
            if isinstance(ch, dict):
                flecken_weg = ch.get("flecken_weg", False)
                ch = ch["z"]
            x0, x1 = xs[si], xs[si + 1]
            r = 10
            alpha = (255 - ink[y0 + r:y1 - r, x0 + r:x1 - r]) / 255.0
            maske = alpha > 0.25
            komp, lab = komponenten(maske)
            # Rauschen (Staubkörner) entfernen, echte Punkte (i, j, Umlaute) behalten
            gross = max((k["flaeche"] for k in komp), default=0)
            behalten = [k for k in komp if k["flaeche"] >= max(25, 0.004 * gross)]
            if flecken_weg:
                # z. B. versehentlicher Punkt neben dem Zeichen
                behalten = [k for k in behalten if k["flaeche"] >= 0.12 * gross]
            if not behalten:
                log(f"  ! Feld '{ch}' ist leer – übersprungen")
                continue
            keep = np.isin(lab, [k["id"] for k in behalten])
            # weiche Kanten der behaltenen Striche mitnehmen
            keep = np.array(Image.fromarray((keep * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))) > 0
            alpha = np.where(keep, alpha, 0.0)
            ys = np.where(alpha.max(1) > 0.05)[0]
            xs_ = np.where(alpha.max(0) > 0.05)[0]
            crop = alpha[ys[0]:ys[-1] + 1, xs_[0]:xs_[-1] + 1]
            komp_rel = [dict(k, y0=k["y0"] - ys[0], y1=k["y1"] - ys[0],
                             x0=k["x0"] - xs_[0], x1=k["x1"] - xs_[0]) for k in behalten]
            roh.append(dict(zeichen=ch, alpha=crop, komp=komp_rel))
    return roh


# --- Vermessen & Vereinheitlichen ----------------------------------------
def koerper_hoehe(g):
    """Höhe ohne Umlaut-Zeichen/Punkte: größte Komponente + was mit ihr überlappt."""
    k = sorted(g["komp"], key=lambda k: -k["flaeche"])
    haupt = k[0]
    y0 = haupt["y0"]
    for kk in k[1:]:
        if kk["y1"] > haupt["y0"] + 0.15 * (haupt["y1"] - haupt["y0"]):
            y0 = min(y0, kk["y0"])
    return g["alpha"].shape[0], y0


def strichstaerke(alpha):
    m = alpha > 0.5
    fl = m.sum()
    rand = (m & ~np.roll(m, 1, 0)).sum() + (m & ~np.roll(m, -1, 0)).sum() + \
           (m & ~np.roll(m, 1, 1)).sum() + (m & ~np.roll(m, -1, 1)).sum()
    return 2.0 * fl / max(rand / 1.6, 1)


def staerke_aendern(alpha, delta_px):
    """Striche um delta_px (gesamt, also beide Seiten zusammen) dicker/dünner machen."""
    F = 4
    r = int(round(abs(delta_px) / 2 * F))
    if r < 1:
        return alpha
    im = Image.fromarray((np.clip(alpha, 0, 1) * 255).astype(np.uint8))
    w, h = im.size
    gross = im.resize((w * F, h * F), Image.BILINEAR)
    filt = ImageFilter.MaxFilter if delta_px > 0 else ImageFilter.MinFilter
    gross = gross.filter(filt(2 * r + 1))
    klein = gross.resize((w, h), Image.BOX)
    return scharf(np.array(klein).astype(np.float32) / 255.0)


def scharf(alpha):
    """Weiche, leicht verschwommene Kanten in saubere Stiftkanten verwandeln."""
    im = Image.fromarray((np.clip(alpha, 0, 1) * 255).astype(np.uint8))
    im = im.filter(ImageFilter.GaussianBlur(1.1))
    a = np.array(im).astype(np.float32) / 255.0
    t = np.clip((a - 0.28) / 0.34, 0, 1)
    return t * t * (3 - 2 * t)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vorlagen", default="vorlagen")
    ap.add_argument("--ziel", default=os.path.join(os.path.dirname(__file__), "..", "glyphen"))
    args = ap.parse_args()

    belegung = json.load(open(os.path.join(args.vorlagen, "vorlagen.json"), encoding="utf-8"))
    alle = []   # (vorlage_nr, glyph)
    with tempfile.TemporaryDirectory() as tmp:
        for vnr, (datei, seiten_bel) in enumerate((k, v) for k, v in belegung.items() if not k.startswith("_")):
            log(f"Vorlage {datei}")
            seiten = rendern(os.path.join(args.vorlagen, datei), tmp)
            for snr, bel in enumerate(seiten_bel):
                bg, ink = seiten[snr]
                for g in zeichen_ausschneiden(bg, ink, bel):
                    g["vorlage"] = vnr
                    alle.append(g)
                log(f"  Seite {snr + 1}: {sum(len([c for c in z if c]) for z in bel)} Felder")

    vorlagen = sorted({g["vorlage"] for g in alle})

    # x-Höhe je Vorlage (die Vorlagen wurden unterschiedlich groß beschriftet)
    def median_h(v, menge):
        hs = [g["alpha"].shape[0] for g in alle if g["vorlage"] == v and g["zeichen"] in menge]
        return float(np.median(hs)) if hs else None

    einheit = {v: median_h(v, X_KLEIN) for v in vorlagen}
    # Vorlagen ohne Kleinbuchstaben (z. B. nur Ziffern/Symbole): Maßstab über
    # Zeichen bestimmen, die auch in einer vermessenen Vorlage vorkommen
    for v in vorlagen:
        if einheit[v] is not None:
            continue
        verh = []
        for g in alle:
            if g["vorlage"] != v:
                continue
            for r in alle:
                if r["zeichen"] == g["zeichen"] and einheit.get(r["vorlage"]) and r["vorlage"] != v:
                    verh.append(g["alpha"].shape[0] / r["alpha"].shape[0] * einheit[r["vorlage"]])
        if not verh:
            raise SystemExit(f"Vorlage {v + 1}: keine Kleinbuchstaben und keine gemeinsamen Zeichen – Größe unbekannt")
        einheit[v] = float(np.median(verh))
    log("x-Höhe je Vorlage (px):", einheit)

    def rel(g):
        return g["alpha"].shape[0] / einheit[g["vorlage"]]

    def klassenziel(menge):
        w = [rel(g) for g in alle if g["zeichen"] in menge]
        return float(np.median(w)) if w else None

    ziel_kl = {"x": 1.0, "ober": klassenziel(OBERLAENGE), "unter": klassenziel(UNTERLAENGE),
               "gross": klassenziel(GROSS - {"Q", "J"}), "ziffer": klassenziel(ZIFFERN)}
    if ziel_kl["ziffer"] is None:
        ziel_kl["ziffer"] = ziel_kl["gross"]
    # Ziffern etwas an die Versalhöhe angleichen (sieht in Rechnungen ruhiger aus)
    ziel_kl["ziffer"] = (ziel_kl["ziffer"] * ziel_kl["gross"]) ** 0.5
    log("Klassenhöhen (in x-Höhen):", {k: round(v, 2) for k, v in ziel_kl.items()})
    C = ziel_kl["gross"]

    def klasse(ch):
        if ch in X_KLEIN: return "x"
        if ch in OBERLAENGE: return "ober"
        if ch in UNTERLAENGE: return "unter"
        if ch in GROSS: return "gross"
        if ch in ZIFFERN: return "ziffer"
        return None

    # Strichstärke angleichen: kleiner geschriebene Buchstaben haben bei
    # gleichem Stift relativ dickere Striche und würden im Text "fett" herausstechen.
    staerke_v = {}
    for v in vorlagen:
        w = []
        for g in alle:
            if g["vorlage"] != v or not g["zeichen"].isalnum():
                continue
            f = PPU / einheit[v]
            im = Image.fromarray((g["alpha"] * 255).astype(np.uint8)).resize(
                (max(1, int(round(g["alpha"].shape[1] * f))), max(1, int(round(g["alpha"].shape[0] * f)))),
                Image.LANCZOS)
            w.append(strichstaerke(scharf(np.pad(np.array(im).astype(np.float32) / 255.0, 6))) / PPU)
        if w:
            staerke_v[v] = float(np.median(w))
    ziel_staerke = float(np.median(sorted(staerke_v.values()))) if staerke_v else None

    # eigene typische Höhe jedes Zeichens (über alle Varianten gemittelt)
    log("Strichstärke je Vorlage (x-Höhen):", {k + 1: round(v, 3) for k, v in staerke_v.items()},
        "-> Ziel", round(ziel_staerke, 3) if ziel_staerke else None)

    eigen = {}
    for ch in {g["zeichen"] for g in alle}:
        eigen[ch] = float(np.exp(np.mean([np.log(rel(g)) for g in alle if g["zeichen"] == ch])))

    os.makedirs(args.ziel, exist_ok=True)
    for f in os.listdir(args.ziel):
        if f.endswith(".png"):
            os.remove(os.path.join(args.ziel, f))

    daten = {"einheit_px": PPU, "klassen": ziel_kl, "glyphen": {}, "akzente": []}
    zaehler = {}
    staerken = []
    oben_i = None

    def speichern(ch, alpha_ppu, grundlinie_px, quelle):
        nr = zaehler.get(ch, 0) + 1
        zaehler[ch] = nr
        name = f"u{ord(ch):04x}_{nr}.png"
        a8 = (np.clip(alpha_ppu, 0, 1) * 255).astype(np.uint8)
        Image.fromarray(a8).save(os.path.join(args.ziel, name), optimize=True)
        daten["glyphen"].setdefault(ch, []).append(
            dict(datei=name, grundlinie=round(float(grundlinie_px), 2), quelle=quelle))

    # Reihenfolge: i vor j (j orientiert sich am i-Punkt)
    reihenfolge = sorted(alle, key=lambda g: (g["zeichen"] == "j", g["zeichen"], g["vorlage"]))
    for g in reihenfolge:
        ch = g["zeichen"]
        u = einheit[g["vorlage"]]
        h_px = g["alpha"].shape[0]
        k = klasse(ch)
        basis = UMLAUT_BASIS.get(ch)

        # 1) Skalierung (Einheiten pro Pixel des Originals)
        if ch in UMLAUT_BASIS:
            hk, y0k = koerper_hoehe(g)
            koerper = (hk - y0k) / u
            bk = klasse(basis)
            ziel = ziel_kl[bk] ** 0.6 * eigen.get(basis, ziel_kl[bk]) ** 0.4
            s = (ziel / koerper) ** 0.8
        elif k is not None:
            ziel = ziel_kl[k] ** 0.55 * eigen[ch] ** 0.45
            s = (ziel / rel(g)) ** 0.8
        elif ch in "ij":
            s = (eigen[ch] / rel(g)) ** 0.8
        elif ch in ZIELHOEHE:
            # Ausreißer in der Vorlage (z. B. riesiges "!", winzige "[") angleichen
            ziel = eval(ZIELHOEHE[ch].replace("C", str(C)))   # nur feste Ausdrücke von oben
            s = (ziel / rel(g)) ** 0.85
        else:
            s = 1.0
        s = float(np.clip(s, 0.45, 2.2) if ch in ZIELHOEHE else np.clip(s, 0.72, 1.38))
        faktor = s * PPU / u                     # Originalpixel -> gespeicherte Pixel

        neu_w = max(1, int(round(g["alpha"].shape[1] * faktor)))
        neu_h = max(1, int(round(h_px * faktor)))
        im = Image.fromarray((g["alpha"] * 255).astype(np.uint8)).resize((neu_w, neu_h), Image.LANCZOS)
        a = np.array(im).astype(np.float32) / 255.0
        pad = 6
        a = np.pad(a, pad)
        a = scharf(a)
        if ziel_staerke and (ch.isalnum() or ch in "ßäöüÄÖÜ"):
            # pro Zeichen zu 80 % an die gemeinsame Strichstärke angleichen (mit Nachmessen)
            ist = strichstaerke(a)
            soll = ist + 0.8 * (ziel_staerke * PPU - ist)
            for _ in range(3):
                if abs(ist - soll) < 0.4:
                    break
                a = staerke_aendern(a, soll - ist)
                ist = strichstaerke(a)
        oben_t, unten_t = pad, pad + neu_h        # Tintengrenzen im neuen Bild
        hoehe_u = neu_h / PPU

        # 2) Grundlinie festlegen (y-Pixel im Bild, auf dem die Grundlinie liegt)
        if ch in "gpqy":
            # Oberkante auf x-Höhe (leicht darüber, wie beim Schreiben üblich)
            gl = oben_t + 1.04 * PPU
        elif ch == "j":
            gl = oben_t + (oben_i if oben_i else 1.25) * PPU
        elif ch == "ß":
            gl = oben_t + ziel_kl["ober"] * 0.98 * PPU
        elif ch == "¨":
            # nur als Akzent für synthetische Umlaute gespeichert
            daten["akzente"].append(dict(typ="punkte", datei=None))
            gl = unten_t + 1.25 * PPU
        elif ch in SATZZEICHEN:
            anker, wert = SATZZEICHEN[ch]
            if isinstance(wert, str):
                wert = eval(wert.replace("C", str(C)))   # nur feste Ausdrücke von oben
            if anker == "unten":
                gl = unten_t + wert * PPU
            elif anker == "oben":
                gl = oben_t + wert * PPU
            else:
                gl = (oben_t + unten_t) / 2 + wert * PPU
        else:
            gl = unten_t                         # sitzt auf der Grundlinie
        if ch == "i":
            oben_i = hoehe_u if oben_i is None else (oben_i + hoehe_u) / 2

        staerken.append(strichstaerke(a) / PPU)
        speichern(ch, a, gl, g["vorlage"] + 1)

        # 3) Umlaut-Akzent merken, um Umlaute aus anderen Varianten zu bauen
        if ch in UMLAUT_BASIS:
            hk, y0k = koerper_hoehe(g)
            akz_unten = int(round(y0k * faktor)) + pad - 2
            if akz_unten > 4:
                akz = a[:akz_unten].copy()
                rest = a.copy()
                rest[:akz_unten] = 0
                xs_r = np.where(rest.max(0) > 0.1)[0]
                daten["akzente"].append(dict(
                    fuer=ch, bild=None, quelle=g["vorlage"] + 1,
                    mitte_rel=float(((xs_r[0] + xs_r[-1]) / 2) / a.shape[1]) if len(xs_r) else 0.5,
                ))
                name = f"akzent_{ord(ch):04x}_v{g['vorlage'] + 1}.png"
                Image.fromarray((akz * 255).astype(np.uint8)).save(os.path.join(args.ziel, name))
                ys_a = np.where(akz.max(1) > 0.1)[0]
                xs_a = np.where(akz.max(0) > 0.1)[0]
                koerper_oben = (y0k * faktor + pad)
                daten["akzente"][-1].update(
                    bild=name,
                    abstand=float((koerper_oben - ys_a[-1]) / PPU),          # Lücke Akzent–Körper
                    mitte_x=float(((xs_a[0] + xs_a[-1]) / 2 - (xs_r[0] + xs_r[-1]) / 2) / PPU) if len(xs_r) else 0.0,
                )
        if ch == "¨":
            name = "akzent_00a8.png"
            Image.fromarray((a * 255).astype(np.uint8)).save(os.path.join(args.ziel, name))
            daten["akzente"][-1].update(fuer="¨", bild=name)

    daten["strich"] = float(np.median(staerken))
    daten["akzente"] = [a for a in daten["akzente"] if a.get("bild")]
    with open(os.path.join(args.ziel, "glyphen.json"), "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False, indent=1)
    n = sum(len(v) for v in daten["glyphen"].values())
    log(f"Fertig: {n} Zeichenbilder für {len(daten['glyphen'])} Zeichen, Strichstärke {daten['strich']:.3f} x-Höhen")


if __name__ == "__main__":
    main()
