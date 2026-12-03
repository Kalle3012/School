#!/usr/bin/env python3
"""Schreibt Text in deiner Handschrift auf Papier (PDF oder PNG).

Beispiele:
    python3 schreiben.py loesung.txt -o loesung.pdf
    python3 schreiben.py loesung.txt -o loesung.pdf --papier liniert --farbe schwarz
    echo "Hallo Welt" | python3 schreiben.py - -o hallo.png

Auszeichnung im Text (siehe SKILL.md für alle Details):
    # Aufgabe 1            Überschrift (unterstrichen)
    __Text__               einfach unterstreichen
    ==Ergebnis==           doppelt unterstreichen (Endergebnis)
    \\frac{3}{4}  \\sqrt{x}  x^2  x^{10}  a_1  \\cdot \\times \\pm \\approx \\neq \\le \\ge \\Rightarrow \\pi
    | 1234                 Kästchen-Zeile: jedes Zeichen in ein Kästchen (schriftliches Rechnen)
    |------  /  |======    Strich unter der vorigen Kästchen-Zeile (einfach / doppelt)
    ::seite                neue Seite
    ::pos 20 85 [150]      weiterschreiben ab x=20 mm, Grundlinie y=85 mm (optional Breite)
    ::abstand 2            2 Zeilen frei lassen

Benötigt nur Python 3, numpy und Pillow.
"""
import argparse
import hashlib
import json
import math
import os
import re
import sys
import unicodedata

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HIER = os.path.dirname(os.path.abspath(__file__))
GLYPH_DIR = os.path.join(HIER, "..", "glyphen")
MM_PRO_ZOLL = 25.4

FARBEN = {
    "blau": (24, 44, 140),
    "kuli": (30, 52, 150),
    "koenigsblau": (20, 60, 190),
    "schwarz": (22, 22, 28),
    "rot": (190, 30, 35),
    "gruen": (20, 110, 50),
}

warnungen = set()


def warne(t):
    if t not in warnungen:
        warnungen.add(t)
        print("Hinweis:", t, file=sys.stderr)


# =========================================================================
#  Glyphen laden
# =========================================================================
class Variante:
    def __init__(self, bild, grundlinie, ppu, quelle=0):
        self.quelle = quelle                  # Nummer der Calligraphr-Vorlage
        self.a = bild                         # float32 0..1, gespeicherte Auflösung
        self.gl = grundlinie                  # y-Pixel der Grundlinie
        self.ppu = ppu
        m = bild > 0.3
        zeilen = np.where(m.any(1))[0]
        spalten = np.where(m.any(0))[0]
        self.oben_u = (self.gl - zeilen[0]) / ppu         # Oberkante Tinte über Grundlinie
        self.unten_u = (self.gl - zeilen[-1] - 1) / ppu
        self.links_px = spalten[0]
        self.rechts_px = spalten[-1] + 1
        # Profil: pro (zweiter) Zeile linkester / rechtester Tintenpunkt
        ys, ls, rs = [], [], []
        for y in zeilen[::2]:
            xs = np.where(m[y])[0]
            ys.append((self.gl - y) / ppu)
            ls.append(xs[0] / ppu)
            rs.append((xs[-1] + 1) / ppu)
        self.prof = (np.array(ys), np.array(ls), np.array(rs))


class Schrift:
    def __init__(self, stift="original", umlaute="striche"):
        j = json.load(open(os.path.join(GLYPH_DIR, "glyphen.json"), encoding="utf-8"))
        self.ppu = j["einheit_px"]
        self.klassen = j["klassen"]
        self.strich = j["strich"]
        self.stift = stift
        self.umlaute = umlaute
        self.gl = {}
        for ch, vs in j["glyphen"].items():
            self.gl[ch] = [Variante(self._lade(v["datei"]), v["grundlinie"], self.ppu, v.get("quelle", 0))
                           for v in vs]
        self.akzente = {}                      # Zeichen -> Liste deiner Umlaut-Zeichen (Striche/Punkte)
        for a in j.get("akzente", []):
            bild = self._lade(a["bild"])
            m = bild > 0.3
            ys, xs = np.where(m.any(1))[0], np.where(m.any(0))[0]
            spalten = m.any(0)[xs[0]:xs[-1] + 1] if len(xs) else np.array([])
            # Strich = breit und ohne Lücke (zwei Punkte haben eine Lücke dazwischen)
            strich = (len(ys) and (xs[-1] - xs[0] + 1) / (ys[-1] - ys[0] + 1) > 2.2
                      and spalten.all() and a["fuer"] != "¨")
            self.akzente.setdefault(a["fuer"], []).append(dict(a, bild=bild, strich=bool(strich)))
        if stift == "kuli":
            self.strich *= 0.62
        elif stift == "fein":
            self.strich *= 0.8
        self._umlaute_bauen()

    def _lade(self, datei):
        a = np.array(Image.open(os.path.join(GLYPH_DIR, datei)).convert("L")).astype(np.float32) / 255.0
        if self.stift in ("kuli", "fein"):
            n = 9 if self.stift == "kuli" else 5
            im = Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(n))
            im = im.filter(ImageFilter.GaussianBlur(0.8))
            a = np.array(im).astype(np.float32) / 255.0
            t = np.clip((a - 0.2) / 0.5, 0, 1)
            a = t * t * (3 - 2 * t)
        return a

    def _akzent_auf(self, basis, akz, abstand, mitte_x):
        """Setzt ein Akzentbild über eine Basis-Variante -> neue Variante."""
        a = basis.a
        ppu = self.ppu
        ak = akz
        akz_ys = np.where(ak.max(1) > 0.1)[0]
        akz_xs = np.where(ak.max(0) > 0.1)[0]
        ak = ak[akz_ys[0]:akz_ys[-1] + 1, akz_xs[0]:akz_xs[-1] + 1]
        top_basis = int(round(basis.gl - basis.oben_u * ppu))
        mitte_b = (basis.links_px + basis.rechts_px) / 2
        y_unten = top_basis - int(round(abstand * ppu))
        y_oben = y_unten - ak.shape[0]
        x0 = int(round(mitte_b + mitte_x * ppu - ak.shape[1] / 2))
        rand_o = max(0, -y_oben + 2)
        rand_l = max(0, -x0 + 2)
        rand_r = max(0, x0 + ak.shape[1] - a.shape[1] + 2)
        neu = np.pad(a, ((rand_o, 0), (rand_l, rand_r)))
        y_oben += rand_o
        x0 += rand_l
        neu[y_oben:y_oben + ak.shape[0], x0:x0 + ak.shape[1]] = np.maximum(
            neu[y_oben:y_oben + ak.shape[0], x0:x0 + ak.shape[1]], ak)
        return Variante(neu, basis.gl + rand_o, ppu, basis.quelle)

    def _umlaute_bauen(self):
        punkte = (self.akzente.get("¨") or [None])[0]
        alle_striche = [a for lst in self.akzente.values() for a in lst if a["strich"]]
        for u, b in {"ä": "a", "ö": "o", "ü": "u", "Ä": "A", "Ö": "O", "Ü": "U"}.items():
            if b not in self.gl:
                continue
            eigene = self.akzente.get(u, [])
            orig = self.gl.get(u, [])
            if self.umlaute == "punkte" and punkte:
                self.gl[u] = [self._akzent_auf(v, punkte["bild"], 0.22, 0.0) for v in self.gl[b]]
                continue
            if self.umlaute == "striche":
                # nur Originale mit Strich behalten, Akzente nur Striche
                strich_q = {a.get("quelle") for a in eigene if a["strich"]}
                orig = [v for v in orig if v.quelle in strich_q]
                eigene = [a for a in eigene if a["strich"]] or [a for a in alle_striche if a["fuer"].isupper() == u.isupper()]
            if not eigene:
                self.gl[u] = orig
                continue
            # Basis-Varianten aus Vorlagen ohne eigenes Umlaut-Original bekommen deinen Akzent
            mit_original = {v.quelle for v in orig}
            zusatz = []
            for i, v in enumerate(vb for vb in self.gl[b] if vb.quelle not in mit_original):
                akz = eigene[i % len(eigene)]
                zusatz.append(self._akzent_auf(v, akz["bild"], max(0.08, akz["abstand"]), akz["mitte_x"]))
            self.gl[u] = orig + zusatz


# =========================================================================
#  Zeichnen von Strichen (für Symbole, Bruchstriche, Unterstreichungen)
# =========================================================================
def glaetten(pts, n=8):
    """Catmull-Rom durch die Punkte."""
    if len(pts) < 3:
        return pts
    p = [pts[0]] + list(pts) + [pts[-1]]
    out = []
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = map(np.array, (p[i - 1], p[i], p[i + 1], p[i + 2]))
        for t in np.linspace(0, 1, n, endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(np.array(pts[-1]))
    return [tuple(q) for q in out]


class Tinte:
    """Graustufen-Tintenebene einer Seite (0 = leer, 1 = volle Tinte)."""

    def __init__(self, w, h):
        self.a = np.zeros((h, w), np.float32)

    def bild(self, img, x, y, deck=1.0):
        h, w = img.shape
        x0, y0 = int(round(x)), int(round(y))
        H, W = self.a.shape
        ax0, ay0 = max(0, x0), max(0, y0)
        ax1, ay1 = min(W, x0 + w), min(H, y0 + h)
        if ax0 >= ax1 or ay0 >= ay1:
            return
        sub = img[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0] * deck
        self.a[ay0:ay1, ax0:ax1] = np.maximum(self.a[ay0:ay1, ax0:ax1], sub)

    def strich(self, pts, breite, rng, wackel=0.0, deck=1.0, glatt=True):
        """pts in Seitenpixeln. Zeichnet einen leicht unruhigen Stiftstrich."""
        if glatt and len(pts) >= 3:
            pts = glaetten(pts)
        # fein unterteilen und quer verwackeln (niederfrequent)
        dicht = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            d = math.hypot(b[0] - a[0], b[1] - a[1])
            n = max(1, int(d / 3))
            for t in np.linspace(0, 1, n + 1)[1:]:
                dicht.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
        if wackel > 0 and len(dicht) > 2:
            n = len(dicht)
            phase = rng.uniform(0, 6.28, 3)
            frq = rng.uniform(0.5, 2.0, 3)
            neu = []
            for i, (x, y) in enumerate(dicht):
                j = max(1, min(n - 2, i))
                dx = dicht[j + 1][0] - dicht[j - 1][0]
                dy = dicht[j + 1][1] - dicht[j - 1][1]
                l = math.hypot(dx, dy) or 1
                nx, ny = -dy / l, dx / l
                t = i / (n - 1)
                o = wackel * sum(math.sin(2 * math.pi * f * t + p) for f, p in zip(frq, phase)) / 3
                neu.append((x + nx * o, y + ny * o))
            dicht = neu
        SS = 4
        xs = [p[0] for p in dicht]
        ys = [p[1] for p in dicht]
        r = breite / 2 + 2
        x0, y0 = int(min(xs) - r), int(min(ys) - r)
        x1, y1 = int(max(xs) + r) + 1, int(max(ys) + r) + 1
        im = Image.new("L", ((x1 - x0) * SS, (y1 - y0) * SS), 0)
        dr = ImageDraw.Draw(im)
        P = [((x - x0) * SS, (y - y0) * SS) for x, y in dicht]
        bw = max(1, int(round(breite * SS)))
        if len(P) > 1:
            dr.line(P, fill=255, width=bw, joint="curve")
        rr = breite * SS / 2
        for (x, y) in (P[0], P[-1]) if len(P) > 1 else P:
            dr.ellipse([x - rr, y - rr, x + rr, y + rr], fill=255)
        im = im.resize((x1 - x0, y1 - y0), Image.LANCZOS)
        self.bild(np.array(im).astype(np.float32) / 255.0, x0, y0, deck)


# =========================================================================
#  Synthetische Zeichen (nicht in der Vorlage) – im Stil deiner Striche
#  Koordinaten in x-Höhen, y nach oben, Grundlinie = 0.
# =========================================================================
def _kreis(cx, cy, rx, ry, a0=0, a1=360, n=24):
    return [(cx + rx * math.cos(math.radians(a)), cy + ry * math.sin(math.radians(a)))
            for a in np.linspace(a0, a1, n)]


SYMBOLE = {
    "·": (0.32, [[(0.16, 0.5)]]),
    "×": (0.66, [[(0.08, 0.14), (0.58, 0.74)], [(0.08, 0.74), (0.58, 0.14)]]),
    "÷": (0.74, [[(0.06, 0.48), (0.68, 0.5)], [(0.37, 0.88)], [(0.37, 0.1)]]),
    "<": (0.74, [[(0.68, 0.98), (0.07, 0.56), (0.68, 0.12)]]),
    ">": (0.74, [[(0.07, 0.98), (0.68, 0.56), (0.07, 0.12)]]),
    "≤": (0.74, [[(0.68, 1.14), (0.07, 0.78), (0.68, 0.42)], [(0.07, 0.08), (0.68, 0.1)]]),
    "≥": (0.74, [[(0.07, 1.14), (0.68, 0.78), (0.07, 0.42)], [(0.07, 0.1), (0.68, 0.08)]]),
    "→": (1.15, [[(0.05, 0.52), (1.05, 0.54)], [(0.8, 0.8), (1.07, 0.54), (0.82, 0.28)]]),
    "←": (1.15, [[(1.1, 0.52), (0.1, 0.54)], [(0.35, 0.8), (0.08, 0.54), (0.33, 0.28)]]),
    "⇒": (1.2, [[(0.05, 0.7), (0.92, 0.7)], [(0.05, 0.36), (0.92, 0.36)],
                [(0.74, 1.0), (1.12, 0.53), (0.74, 0.06)]]),
    "⇔": (1.4, [[(0.25, 0.7), (1.15, 0.7)], [(0.25, 0.36), (1.15, 0.36)],
                [(1.0, 1.0), (1.36, 0.53), (1.0, 0.06)], [(0.4, 1.0), (0.04, 0.53), (0.4, 0.06)]]),
    "≈": (0.84, [[(0.05, 0.66), (0.22, 0.78), (0.42, 0.66), (0.62, 0.56), (0.8, 0.68)],
                 [(0.05, 0.3), (0.22, 0.42), (0.42, 0.3), (0.62, 0.2), (0.8, 0.32)]]),
    "~": (0.84, [[(0.05, 0.46), (0.22, 0.6), (0.42, 0.48), (0.62, 0.36), (0.8, 0.5)]]),
    "°": (0.5, [_kreis(0.24, 1.36, 0.14, 0.15, 90, 450, 16)]),
    "π": (1.0, [[(0.0, 0.88), (0.2, 0.98), (0.96, 0.98)], [(0.32, 0.97), (0.28, 0.45), (0.18, 0.0)],
                [(0.7, 0.97), (0.68, 0.25), (0.78, 0.0), (0.94, 0.08)]]),
    "Δ": (1.25, [[(0.62, 1.5), (0.06, 0.02), (1.18, 0.04), (0.62, 1.5)]]),
    "α": (0.98, [[(0.96, 0.98), (0.75, 0.45), (0.5, 0.08), (0.22, 0.04), (0.06, 0.38), (0.16, 0.86),
                  (0.42, 0.98), (0.62, 0.62), (0.8, 0.1), (0.98, 0.02)]]),
    "∞": (1.3, [[(0.65, 0.5), (0.85, 0.82), (1.12, 0.8), (1.24, 0.5), (1.1, 0.2), (0.85, 0.2), (0.65, 0.5),
                 (0.45, 0.8), (0.18, 0.8), (0.06, 0.5), (0.2, 0.2), (0.45, 0.2), (0.65, 0.5)]]),
    "€": (1.0, [_kreis(0.62, 0.72, 0.52, 0.7, 50, 310, 20), [(0.0, 0.86), (0.68, 0.86)], [(0.0, 0.56), (0.62, 0.56)]]),
    "#": (1.0, [[(0.35, 1.3), (0.25, 0.0)], [(0.75, 1.3), (0.65, 0.0)], [(0.06, 0.9), (0.95, 0.9)], [(0.04, 0.42), (0.92, 0.42)]]),
    "*": (0.62, [[(0.31, 1.3), (0.31, 0.7)], [(0.05, 1.15), (0.57, 0.85)], [(0.05, 0.85), (0.57, 1.15)]]),
    "[": (0.45, [[(0.38, 1.62), (0.12, 1.62), (0.1, -0.38), (0.38, -0.38)]]),
    "]": (0.45, [[(0.07, 1.62), (0.33, 1.62), (0.35, -0.38), (0.07, -0.38)]]),
    "{": (0.55, [[(0.48, 1.62), (0.3, 1.5), (0.3, 0.75), (0.08, 0.62), (0.3, 0.49), (0.3, -0.26), (0.48, -0.38)]]),
    "}": (0.55, [[(0.07, 1.62), (0.25, 1.5), (0.25, 0.75), (0.47, 0.62), (0.25, 0.49), (0.25, -0.26), (0.07, -0.38)]]),
    "|": (0.36, [[(0.18, 1.62), (0.18, -0.38)]]),
    "_": (0.9, [[(0.0, -0.25), (0.9, -0.25)]]),
    "√": (1.0, [[(0.0, 0.5), (0.16, 0.6), (0.4, -0.05), (0.72, 1.6), (1.0, 1.6)]]),
    "∠": (0.9, [[(0.85, 1.05), (0.05, 0.02), (0.88, 0.02)]]),
    "⊥": (0.9, [[(0.45, 1.3), (0.45, 0.02)], [(0.03, 0.02), (0.88, 0.02)]]),
    "∈": (0.8, [_kreis(0.62, 0.5, 0.52, 0.48, 85, 275, 14), [(0.12, 0.5), (0.68, 0.5)]]),
    "^": (0.6, [[(0.05, 1.0), (0.3, 1.4), (0.55, 1.0)]]),
    "\\": (0.7, [[(0.05, 1.55), (0.65, -0.2)]]),
}
# Zeichen, die aus einem Vorlagenzeichen + Zusatzstrich entstehen (x relativ zur Tintenbreite 0..1)
ZUSAMMENGESETZT = {
    "≤": ("<", [[(0.0, -0.1), (1.0, -0.06)]]),
    "≥": (">", [[(0.0, -0.06), (1.0, -0.1)]]),
    "≠": ("=", [[(0.22, -0.12), (0.8, 1.12)]]),
    "±": ("+", [[(0.0, -0.08), (1.0, -0.06)]]),
    "$": ("S", [[(0.5, 1.75), (0.5, -0.25)]]),
}
ERSATZ = {
    "–": "-", "—": "-", "−": "-", "‐": "-", "‑": "-",
    "“": "\"", "”": "\"", "″": "\"", "«": "\"", "»": "\"",
    "‘": "'", "’": "'", "´": "'", "`": "'", "′": "'",
    "…": "...", "⋅": "·", "∙": "·", "•": "·", "✕": "×", "⨯": "×",
    "≦": "≤", "≧": "≥", "⟹": "⇒", "⟶": "→", "⟺": "⇔", "ẞ": "SS",
    " ": " ", " ": " ", " ": " ", "\t": "    ",
}
HOCH = dict(zip("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻", "0123456789+-"))
TIEF = dict(zip("₀₁₂₃₄₅₆₇₈₉", "0123456789"))
BRUECHE = {"½": ("1", "2"), "⅓": ("1", "3"), "¼": ("1", "4"), "¾": ("3", "4"), "⅔": ("2", "3"),
           "⅕": ("1", "5"), "⅛": ("1", "8")}


# =========================================================================
#  Boxen-Layout
# =========================================================================
class Ctx:
    def __init__(self, schrift, U, rng, opts):
        self.s = schrift
        self.U = U                  # x-Höhe in Seitenpixeln
        self.rng = rng
        self.o = opts
        self.letzte_var = {}
        self.unruhe = opts.unruhe   # 0 = sehr ordentlich, 1 = normal, 2 = krakelig

    def pen(self, k=1.0):
        return max(1.2, self.s.strich * self.U * k)


class Box:
    w = 0.0
    asc = 0.0
    desc = 0.0
    deko = 0

    def profil(self):
        """(y_oben_px, links_px, rechts_px) – Standard: Rechteck."""
        ys = np.linspace(-self.desc, self.asc, 12)
        return ys, np.zeros_like(ys), np.full_like(ys, self.w)

    def zeichnen(self, t, x, y):
        pass


class GlyphBox(Box):
    def __init__(self, ctx, ch, k=1.0, var=None):
        s, rng = ctx.s, ctx.rng
        vs = s.gl[ch]
        if var is None:
            if len(vs) == 1:
                var = 0
            else:
                last = ctx.letzte_var.get(ch)
                kand = [i for i in range(len(vs)) if i != last] if last is not None and rng.random() < 0.8 else list(range(len(vs)))
                var = int(rng.choice(kand))
        ctx.letzte_var[ch] = var
        v = vs[var]
        u = ctx.unruhe
        self.v = v
        self.ch = ch
        skal = 1 + rng.normal(0, 0.03 * u)
        self.f = ctx.U * k * skal / s.ppu                 # gespeicherte px -> Seitenpx
        self.dy = rng.normal(0, 0.035 * u) * ctx.U * k     # Grundlinien-Zittern (nach oben +)
        self.winkel = rng.normal(0, 1.3 * u)
        self.scher = rng.normal(0, 0.035 * u)
        self.sx = 1 + rng.normal(0, 0.035 * u)
        self.deck = float(np.clip(rng.normal(0.97, 0.025), 0.88, 1.0))
        h, w = v.a.shape
        self.w = w * self.f * self.sx
        self.asc = v.oben_u * ctx.U * k * skal + self.dy
        self.desc = -v.unten_u * ctx.U * k * skal - self.dy
        self.k = k

    def _matrix(self):
        a = math.radians(self.winkel)
        ca, sa = math.cos(a), math.sin(a)
        sh = self.scher
        return ca, -sa + sh * ca, sa, ca + sh * sa

    def profil(self):
        # Umriss inkl. der zufälligen Drehung/Scherung, damit nichts kollidiert
        ys, ls, rs = self.v.prof
        k = self.v.ppu * self.f
        ys = ys * k
        ls = ls * k * self.sx
        rs = rs * k * self.sx
        cx = self.w / 2
        m00, m01, m10, m11 = self._matrix()
        out_y, out_l = [], []
        for xs in (ls, rs):
            dx, dy = xs - cx, -ys                       # Bildkoordinaten (y nach unten)
            nx = m00 * dx + m01 * dy + cx
            ny = m10 * dx + m11 * dy
            out_y.append(-ny + self.dy)
            out_l.append(nx)
        yl, yr = out_y
        xl, xr = out_l
        # als Punktwolke: jeder Randpunkt zählt für links und rechts
        pts_x = np.concatenate([xl, xr])
        return np.concatenate([yl, yr]), pts_x, pts_x

    def zeichnen(self, t, x, y):
        v = self.v
        h, w = v.a.shape
        nw, nh = max(1, int(round(w * self.f * self.sx))), max(1, int(round(h * self.f)))
        im = Image.fromarray((v.a * 255).astype(np.uint8)).resize((nw, nh), Image.LANCZOS)
        gl = v.gl * self.f
        # leichte Drehung + Scherung um den Grundlinienpunkt
        pad = int(0.25 * max(nw, nh)) + 2
        big = Image.new("L", (nw + 2 * pad, nh + 2 * pad), 0)
        big.paste(im, (pad, pad))
        cx, cy = pad + nw / 2, pad + gl
        # Ausgabe->Eingabe: inverse von (Drehung · Scherung)
        m00, m01, m10, m11 = self._matrix()
        det = m00 * m11 - m01 * m10
        i00, i01, i10, i11 = m11 / det, -m01 / det, -m10 / det, m00 / det
        c = cx - i00 * cx - i01 * cy
        f = cy - i10 * cx - i11 * cy
        big = big.transform(big.size, Image.AFFINE, (i00, i01, c, i10, i11, f), Image.BICUBIC)
        arr = np.array(big).astype(np.float32) / 255.0
        t.bild(arr, x - pad, y - gl - pad - self.dy, self.deck)


class StrichBox(Box):
    """Synthetisches Zeichen aus Strichen."""

    def __init__(self, ctx, breite, striche, k=1.0, basis=None):
        self.ctx = ctx
        self.k = k
        U = ctx.U * k
        self.basis = basis
        rng = ctx.rng
        self.dy = rng.normal(0, 0.03 * ctx.unruhe) * U
        if basis is not None:
            bw = (basis.v.rechts_px - basis.v.links_px) * basis.f * basis.sx
            bl = basis.v.links_px * basis.f * basis.sx
            self.striche = [[(bl + px * bw, py * U) for px, py in st] for st in striche]
            self.w = basis.w
        else:
            self.striche = [[(px * U, py * U) for px, py in st] for st in striche]
            self.w = breite * U
        ys = [p[1] for st in self.striche for p in st]
        pen = ctx.pen(k)
        self.asc = max(ys) + pen / 2 + self.dy
        self.desc = -min(ys) + pen / 2 - self.dy
        if basis is not None:
            self.asc = max(self.asc, basis.asc)
            self.desc = max(self.desc, basis.desc)
        # zufällige kleine Verformung je Auftreten
        self.striche = [[(px + rng.normal(0, 0.02) * U, py + rng.normal(0, 0.02) * U) for px, py in st]
                        for st in self.striche]

    def profil(self):
        pts = [p for st in self.striche for p in st]
        dense = []
        for st in self.striche:
            for a, b in zip(st, st[1:] or st):
                for tt in np.linspace(0, 1, 6):
                    dense.append((a[0] + (b[0] - a[0]) * tt, a[1] + (b[1] - a[1]) * tt))
        dense = dense or pts
        pen = self.ctx.pen(self.k) / 2
        ys = np.array([p[1] + self.dy for p in dense])
        xs = np.array([p[0] for p in dense])
        if self.basis is not None:
            by, bl, br = self.basis.profil()
            return (np.concatenate([ys, by]), np.concatenate([xs - pen, bl]), np.concatenate([xs + pen, br]))
        return ys, xs - pen, xs + pen

    def zeichnen(self, t, x, y):
        if self.basis is not None:
            self.basis.zeichnen(t, x, y)
        pen = self.ctx.pen(self.k)
        for st in self.striche:
            pts = [(x + px, y - py - self.dy) for px, py in st]
            if len(pts) == 1:
                px, py = pts[0]
                pts = [(px - pen * 0.12, py), (px + pen * 0.12, py + pen * 0.05)]
            t.strich(pts, pen, self.ctx.rng, wackel=0.04 * self.ctx.U * self.k, deck=0.97)


class Leer(Box):
    def __init__(self, w):
        self.w = w

    def profil(self):
        return np.array([]), np.array([]), np.array([])


class HBox(Box):
    """Reihe von Boxen mit optischem Abstand (wie beim echten Schreiben)."""

    def __init__(self, ctx, kinder, k=1.0, abstand=None):
        self.ctx = ctx
        self.kinder = []
        self.k = k
        U = ctx.U * k
        x = 0.0
        prev = []          # (box, x) der letzten Tinten-Boxen
        bins = 0.12 * U
        for b in kinder:
            if isinstance(b, Leer):
                self.kinder.append((b, x))
                x += b.w
                prev = []
                continue
            gap = (abstand if abstand is not None else 0.17) * U * (1 + ctx.rng.normal(0, 0.14 * ctx.unruhe))
            if prev:
                x_neu = self._kern(prev, b, bins, gap, U)
            else:
                x_neu = x
            self.kinder.append((b, x_neu))
            prev = (prev + [(b, x_neu)])[-2:]
            x = max(x, x_neu + b.w)
        self.w = x
        self.asc = max([b.asc for b, _ in self.kinder] + [0])
        self.desc = max([b.desc for b, _ in self.kinder] + [0])

    @staticmethod
    def _kern(prev, b, bins, gap, U):
        R = {}
        rechts_bbox = 0
        for pb, px in prev:
            ys, ls, rs = pb.profil()
            if len(ys):
                rechts_bbox = max(rechts_bbox, px + rs.max())
            for yy, r in zip(ys, rs):
                i = int(math.floor(yy / bins))
                for j in (i - 1, i, i + 1):
                    R[j] = max(R.get(j, -1e9), px + r)
        ys, ls, rs = b.profil()
        if not len(ys):
            return rechts_bbox + gap
        L = {}
        for yy, l in zip(ys, ls):
            i = int(math.floor(yy / bins))
            L[i] = min(L.get(i, 1e9), l)
        gem = [R[i] - L[i] for i in L if i in R]
        if gem:
            x = max(gem) + gap
        else:
            x = rechts_bbox - ls.min() + gap * 0.6
        # keine zu starke Überlappung der Umrisse
        x = max(x, rechts_bbox - ls.min() - 0.45 * U)
        x = max(x, prev[-1][1] + 0.25 * (prev[-1][0].w))
        return x

    def profil(self):
        Y, L, R = [], [], []
        for b, x in self.kinder:
            ys, ls, rs = b.profil()
            Y.append(ys)
            L.append(ls + x)
            R.append(rs + x)
        if not Y:
            return np.array([]), np.array([]), np.array([])
        return np.concatenate(Y), np.concatenate(L), np.concatenate(R)

    def zeichnen(self, t, x, y):
        for b, bx in self.kinder:
            b.zeichnen(t, x + bx, y)


class Verschoben(Box):
    """Hoch-/Tiefstellung."""

    def __init__(self, inhalt, dy):
        self.b = inhalt
        self.dy = dy
        self.w = inhalt.w
        self.asc = inhalt.asc + dy
        self.desc = max(0, inhalt.desc - dy)

    def profil(self):
        ys, ls, rs = self.b.profil()
        return ys + self.dy, ls, rs

    def zeichnen(self, t, x, y):
        self.b.zeichnen(t, x, y - self.dy)


class Bruch(Box):
    def __init__(self, ctx, z, n, k):
        self.ctx, self.z, self.n, self.k = ctx, z, n, k
        U = ctx.U * k
        rng = ctx.rng
        self.ueber = 0.12 * U
        breite = max(z.w, n.w) + 2 * self.ueber + 0.1 * U
        self.w = breite
        self.achse = 0.55 * U
        lp = 0.28 * U
        self.z_y = self.achse + lp + z.desc            # Grundlinie Zähler (über Grundlinie)
        self.n_y = self.achse - lp - n.asc             # Grundlinie Nenner
        self.asc = self.z_y + z.asc
        self.desc = max(0, -(self.n_y - n.desc))
        self.versatz = [rng.normal(0, 0.03) * U for _ in range(4)]

    def zeichnen(self, t, x, y):
        U = self.ctx.U * self.k
        zx = x + (self.w - self.z.w) / 2 + self.versatz[0]
        nx = x + (self.w - self.n.w) / 2 + self.versatz[1]
        self.z.zeichnen(t, zx, y - self.z_y)
        self.n.zeichnen(t, nx, y - self.n_y)
        ya = y - self.achse
        t.strich([(x + self.versatz[2], ya + self.versatz[3]), (x + self.w * 0.5, ya),
                  (x + self.w + self.versatz[3], ya - self.versatz[2] * 0.5)],
                 self.ctx.pen(self.k) * 0.9, self.ctx.rng, wackel=0.03 * U)


class Wurzel(Box):
    def __init__(self, ctx, inhalt, k, index=None):
        self.ctx, self.b, self.k = ctx, inhalt, k
        U = ctx.U * k
        self.idx = index
        self.links = 0.75 * U + (index.w * 0.6 if index else 0)
        self.w = self.links + inhalt.w + 0.25 * U
        self.oben = inhalt.asc + 0.28 * U
        self.asc = self.oben + ctx.pen(k)
        self.desc = max(inhalt.desc, 0.1 * U)

    def zeichnen(self, t, x, y):
        U = self.ctx.U * self.k
        L = x + self.links
        pts = [(L - 0.72 * U, y - 0.48 * U), (L - 0.56 * U, y - 0.58 * U), (L - 0.36 * U, y + 0.06 * U),
               (L - 0.05 * U, y - self.oben), (x + self.w, y - self.oben - 0.02 * U)]
        t.strich(pts, self.ctx.pen(self.k) * 0.9, self.ctx.rng, wackel=0.03 * U, glatt=False)
        if self.idx is not None:
            self.idx.zeichnen(t, L - 0.75 * U - self.idx.w * 0.4, y - 0.75 * U)
        self.b.zeichnen(t, L + 0.05 * U, y)


# =========================================================================
#  Parser für die Auszeichnung
# =========================================================================
TABZEICHEN = "\x1f"        # interne Markierung für >= 3 Leerzeichen (Tabulator)
BEFEHLE = {
    "cdot": "·", "times": "×", "div": "÷", "pm": "±", "approx": "≈", "neq": "≠", "ne": "≠",
    "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "Rightarrow": "⇒", "implies": "⇒", "Leftrightarrow": "⇔",
    "iff": "⇔", "rightarrow": "→", "to": "→", "leftarrow": "←", "pi": "π", "alpha": "α", "Delta": "Δ",
    "infty": "∞", "degree": "°", "circ": "°", "%": "%", "{": "{", "}": "}", "euro": "€", "angle": "∠",
    "perp": "⊥", "in": "∈", "cdots": "...", "ldots": "...", "dots": "...", "lt": "<", "gt": ">",
    "ast": "*", "mid": "|", "backslash": "\\", "sim": "~", "pounds": "£", "dollar": "$", "lbrace": "{",
    "rbrace": "}", "lbrack": "[", "rbrack": "]", "langle": "<", "rangle": ">", "hat": "^", "vert": "|", "colon": ":", "$": "$", "#": "#", "&": "&", "_": "_",
    "quad": "  ", "qquad": "    ", ",": " ", ";": " ", ":": " ", " ": " ", "!": "",
    "left": "", "right": "", "displaystyle": "", "big": "", "Big": "", "bigl": "", "bigr": "",
}
TEXTBEFEHLE = {"text", "mathrm", "textrm", "mbox", "operatorname", "mathbf", "textbf", "mathit", "textit", "emph"}


class Parser:
    """Wandelt eine Zeile in Knoten: ('z', ch, deko) | ('sp',) | ('frac', a, b, deko) |
    ('sqrt', a, idx, deko) | ('hoch', a, deko) | ('tief', a, deko)"""

    def __init__(self, s):
        # $…$ nur als Formel-Klammer behandeln, wenn direkt daran Text steht ($x^2$);
        # sonst ist $ ein Dollarzeichen ("15 $", "$ 20")
        self.s = re.sub(r"(?<![\\\S])\$(?=\S)([^$]+?)(?<=\S)\$(?!\w)", r"\1", s)
        self.i = 0
        self.deko = 0

    def gruppe(self):
        """Liest {…} oder ein einzelnes Zeichen/Befehl."""
        s = self.s
        while self.i < len(s) and s[self.i] == " ":
            self.i += 1
        if self.i >= len(s):
            return []
        if s[self.i] == "{":
            self.i += 1
            return self.liste(ende="}")
        if s[self.i] == "\\":
            return self.befehl()
        ch = s[self.i]
        self.i += 1
        return [("z", ch, self.deko)]

    def befehl(self):
        s = self.s
        self.i += 1
        m = re.match(r"[A-Za-z]+|.", s[self.i:])
        name = m.group(0) if m else ""
        self.i += len(name)
        if name in ("frac", "dfrac", "tfrac"):
            a = self.gruppe()
            b = self.gruppe()
            return [("frac", a, b, self.deko)]
        if name == "sqrt":
            idx = None
            if self.i < len(s) and s[self.i] == "[":
                j = s.index("]", self.i)
                idx = Parser(s[self.i + 1:j]).liste()
                self.i = j + 1
            return [("sqrt", self.gruppe(), idx, self.deko)]
        if name in TEXTBEFEHLE:
            return self.gruppe()
        if name in ("underline", "uline"):
            alt = self.deko
            self.deko = 1
            g = self.gruppe()
            self.deko = alt
            return g
        if name in ("boxed", "uuline"):
            alt = self.deko
            self.deko = 2
            g = self.gruppe()
            self.deko = alt
            return g
        if name in BEFEHLE:
            return [("z", c, self.deko) if c != " " else ("sp",) for c in BEFEHLE[name]]
        warne(f"Unbekannter Befehl \\{name} – wird als Text geschrieben")
        return [("z", c, self.deko) for c in name]

    def liste(self, ende=None):
        s = self.s
        out = []
        while self.i < len(s):
            c = s[self.i]
            if ende and c == ende:
                self.i += 1
                return out
            if s.startswith("==", self.i):
                self.deko = 0 if self.deko == 2 else 2
                self.i += 2
                continue
            if s.startswith("__", self.i):
                self.deko = 0 if self.deko == 1 else 1
                self.i += 2
                continue
            if c == "\\":
                out += self.befehl()
                continue
            if c in "^_" and (self.i + 1 >= len(s) or s[self.i + 1] == " "):
                self.i += 1
                out.append(("z", c, self.deko))     # einzelnes ^ oder _ als Zeichen
                continue
            if c == "^":
                self.i += 1
                out.append(("hoch", self.gruppe(), self.deko))
                continue
            if c == "_" and self.i + 1 < len(s) and (s[self.i + 1] == "{" or s[self.i + 1].isalnum()):
                self.i += 1
                out.append(("tief", self.gruppe(), self.deko))
                continue
            if c == "{" and ende is None:
                self.i += 1
                out += self.liste(ende="}")
                continue
            self.i += 1
            if c == TABZEICHEN:
                out.append(("tab",))
            elif c == " ":
                out.append(("sp",))
            elif c in HOCH:
                out.append(("hoch", [("z", HOCH[c], self.deko)], self.deko))
            elif c in TIEF:
                out.append(("tief", [("z", TIEF[c], self.deko)], self.deko))
            elif c in BRUECHE:
                a, b = BRUECHE[c]
                out.append(("frac", [("z", a, self.deko)], [("z", b, self.deko)], self.deko))
            elif c in ERSATZ and ERSATZ[c].strip() == "":
                out.append(("sp",))
            elif c == "*":
                out.append(("z", "·", self.deko))
            else:
                out.append(("z", c, self.deko))
        return out


def zeichen_box(ctx, ch, k):
    s = ctx.s
    if ch in s.gl:
        return [GlyphBox(ctx, ch, k)]
    if ch in ERSATZ:
        return [b for e in ERSATZ[ch] for b in (zeichen_box(ctx, e, k) if e != " " else [Leer(0.55 * ctx.U * k)])]
    if ch in ZUSAMMENGESETZT:
        b, st = ZUSAMMENGESETZT[ch]
        if b in s.gl:
            return [StrichBox(ctx, 0, st, k, basis=GlyphBox(ctx, b, k))]
    if ch in SYMBOLE:
        w, st = SYMBOLE[ch]
        return [StrichBox(ctx, w, st, k)]
    if ch == "„":
        return [GlyphBox(ctx, ",", k), GlyphBox(ctx, ",", k)]
    if ch == "‚":
        return [GlyphBox(ctx, ",", k)]
    if ch == "'" and "'" not in s.gl and "\"" in s.gl:
        return [GlyphBox(ctx, "\"", k)]
    # Akzente: é -> e + Strich
    zer = unicodedata.normalize("NFD", ch)
    if len(zer) > 1 and zer[0] in s.gl:
        b = GlyphBox(ctx, zer[0], k)
        top = b.v.oben_u + 0.15
        akz = {"́": [[(0.4, top), (0.75, top + 0.32)]], "̀": [[(0.3, top + 0.32), (0.65, top)]],
               "̂": [[(0.2, top), (0.5, top + 0.3), (0.8, top)]],
               "̃": [[(0.15, top + 0.05), (0.35, top + 0.25), (0.65, top + 0.08), (0.85, top + 0.25)]],
               "̈": [[(0.3, top + 0.1)], [(0.7, top + 0.1)]]}.get(zer[1])
        if akz:
            return [StrichBox(ctx, 0, akz, k, basis=b)]
        warne(f"Zeichen '{ch}' ohne Akzent geschrieben")
        return [b]
    if ch.lower() in s.gl and ch != ch.lower():
        return [GlyphBox(ctx, ch.lower(), k * 1.25)]
    warne(f"Zeichen '{ch}' (U+{ord(ch):04X}) gibt es nicht in deiner Handschrift – ausgelassen")
    return []


def knoten_zu_box(ctx, knoten, k=1.0):
    """Knotenliste (ohne Leerzeichen) -> HBox."""
    U = ctx.U
    boxen = []
    for kn in knoten:
        if kn[0] == "sp":
            boxen.append(Leer(0.55 * U * k))
        elif kn[0] == "z":
            boxen += zeichen_box(ctx, kn[1], k)
        elif kn[0] == "frac":
            kk = k * 0.88 if k >= 0.9 else k
            boxen.append(Bruch(ctx, knoten_zu_box(ctx, kn[1], kk), knoten_zu_box(ctx, kn[2], kk), k))
        elif kn[0] == "sqrt":
            idx = knoten_zu_box(ctx, kn[2], k * 0.55) if kn[2] else None
            boxen.append(Wurzel(ctx, knoten_zu_box(ctx, kn[1], k), k, idx))
        elif kn[0] == "hoch":
            b = knoten_zu_box(ctx, kn[1], k * 0.66)
            boxen.append(Verschoben(b, 0.78 * U * k))
        elif kn[0] == "tief":
            b = knoten_zu_box(ctx, kn[1], k * 0.66)
            boxen.append(Verschoben(b, -0.32 * U * k))
    return HBox(ctx, boxen, k)


def woerter(knoten):
    """Teilt in Wörter an Leerzeichen der obersten Ebene.
    Liefert [(knoten, leerzeichen_davor, tabspalte_oder_0)]."""
    out = []
    akt = []
    leer = 0
    spalte = 0
    tab_neu = 0
    for kn in knoten:
        if kn[0] in ("sp", "tab"):
            if akt:
                out.append((akt, leer, tab_neu))
                akt = []
                leer = 0
                tab_neu = 0
            if kn[0] == "tab":
                spalte += 1
                tab_neu = spalte
                leer = max(leer, 1)
            else:
                leer += 1
        else:
            akt.append(kn)
    if akt:
        out.append((akt, leer, tab_neu))
    return out


def tinte_lr(b):
    ys, ls, rs = b.profil()
    if not len(ys):
        return 0.0, b.w
    return float(ls.min()), float(rs.max())


OPERATOREN = set("=+-·×÷<>≤≥≈≠→⇒⇔±:|")


def ist_operator(knoten):
    zs = [kn[1] for kn in knoten if kn[0] == "z"]
    return bool(zs) and len(zs) == len(knoten) and all(z in OPERATOREN for z in zs)


def deko_von(knoten):
    d = [kn[-1] for kn in knoten if kn[0] != "sp"]
    return max(d) if d else 0


# =========================================================================
#  Papier & Seiten
# =========================================================================
class Seite:
    def __init__(self, opts, nr, hintergrund=None):
        self.o = opts
        self.dpi = opts.dpi
        self.W = int(round(210 / MM_PRO_ZOLL * self.dpi))
        self.H = int(round(297 / MM_PRO_ZOLL * self.dpi))
        self.tinte = Tinte(self.W, self.H)
        self.hg = hintergrund
        self.nr = nr

    def mm(self, v):
        return v / MM_PRO_ZOLL * self.dpi

    def papier(self):
        o = self.o
        W, H = self.W, self.H
        if self.hg is not None:
            return self.hg.convert("RGB").resize((W, H), Image.LANCZOS)
        if o.papier == "transparent":
            return None
        bg = Image.new("RGB", (W, H), (253, 253, 250))
        d = ImageDraw.Draw(bg)
        lw = max(1, int(round(self.mm(0.12))))
        farbe = (150, 178, 205)
        if o.papier == "kariert":
            k = self.mm(o.kaestchen)
            rand = self.mm(5)
            x = o.raster_x0
            while x > rand:
                x -= k
            xs = np.arange(x + k, W - rand, k)
            y = o.raster_y0
            while y > rand:
                y -= k
            ys = np.arange(y + k, H - rand, k)
            for xx in xs:
                d.line([(xx, ys[0]), (xx, ys[-1])], fill=farbe, width=lw)
            for yy in ys:
                d.line([(xs[0], yy), (xs[-1], yy)], fill=farbe, width=lw)
        elif o.papier == "liniert":
            y = o.erste_zeile
            while y < H - self.mm(10):
                d.line([(self.mm(5), y), (W - self.mm(5), y)], fill=farbe, width=lw)
                y += self.mm(o.zeilenabstand)
        if o.rand in ("rechts", "beide") and o.papier in ("kariert", "liniert"):
            x = o.rand_rechts_x
            d.line([(x, self.mm(5)), (x, H - self.mm(5))], fill=(120, 140, 160), width=lw + 1)
        if o.rand in ("links", "beide") and o.papier in ("kariert", "liniert"):
            x = o.rand_links_x
            d.line([(x, self.mm(5)), (x, H - self.mm(5))], fill=(120, 140, 160), width=lw + 1)
        return bg

    def fertig(self, farbe, scan=False, rng=None):
        bg = self.papier()
        a = np.clip(self.tinte.a, 0, 1)
        if self.o.stift == "kuli" and rng is not None:
            # leichte Körnung wie beim Kugelschreiber
            n = rng.random(a.shape).astype(np.float32)
            a = a * (0.86 + 0.14 * n)
        if bg is None:
            rgba = np.zeros((self.H, self.W, 4), np.uint8)
            rgba[..., :3] = farbe
            rgba[..., 3] = (a * 255).astype(np.uint8)
            return Image.fromarray(rgba, "RGBA")
        b = np.array(bg).astype(np.float32)
        f = np.array(farbe, np.float32)
        # Tinte ist lasierend: dunkelt den Untergrund ab (multiplikativ)
        ink = 1 - a[..., None] * (1 - f / 255.0)
        out = b * ink
        if scan and rng is not None:
            out = out * 0.97 + 4
            out += rng.normal(0, 2.2, out.shape[:2])[..., None]
            yy, xx = np.mgrid[0:self.H, 0:self.W]
            vig = 1 - 0.05 * (((xx / self.W - 0.5) ** 2 + (yy / self.H - 0.5) ** 2) * 2)
            out *= vig[..., None]
        img = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")
        if scan and rng is not None:
            img = img.rotate(rng.normal(0, 0.35), resample=Image.BICUBIC, fillcolor=(235, 235, 232))
            img = img.filter(ImageFilter.GaussianBlur(0.35))
        return img


def hintergrund_laden(pfad, dpi):
    if pfad.lower().endswith(".pdf"):
        import subprocess
        import tempfile
        tmp = tempfile.mkdtemp()
        subprocess.run(["pdftoppm", "-r", str(dpi), "-png", pfad, os.path.join(tmp, "s")], check=True)
        return [Image.open(os.path.join(tmp, f)) for f in sorted(os.listdir(tmp))]
    return [Image.open(pfad)]


# =========================================================================
#  Setzer: verteilt Zeilen auf Seiten
# =========================================================================
class Setzer:
    def __init__(self, opts, schrift):
        self.o = opts
        self.s = schrift
        self.seiten = []
        self.hg = hintergrund_laden(opts.hintergrund, opts.dpi) if opts.hintergrund else None
        seed = opts.seed
        self.rng = np.random.default_rng(seed)
        dpi = opts.dpi
        self.px = lambda mm: mm / MM_PRO_ZOLL * dpi
        self.U = self.px(opts.groesse)
        self.ctx = Ctx(schrift, self.U, self.rng, opts)
        # Raster / Linien festlegen
        if opts.papier == "kariert":
            self.box = self.px(opts.kaestchen)
            opts.raster_x0 = self.px(opts.links)
            opts.raster_y0 = self.px(opts.oben)
            self.teilung = self.box
            self.zeilen_teilung = opts.zeilen_kaestchen * self.box
        else:
            self.box = self.px(opts.kaestchen)
            self.teilung = self.px(opts.zeilenabstand)
            self.zeilen_teilung = self.teilung
            opts.erste_zeile = self.px(opts.oben)
        opts.rand_rechts_x = self.px(210 - opts.rechts)
        opts.rand_links_x = self.px(opts.links) - self.px(3)
        self.x_links = self.px(opts.links) + (self.px(2) if opts.rand in ("links", "beide") else 0)
        self.x_rechts = self.px(210 - opts.rechts) - self.px(2)
        self.neue_seite()

    # -- Seitenverwaltung ---------------------------------------------------
    def neue_seite(self):
        hg = None
        if self.hg:
            hg = self.hg[min(len(self.seiten), len(self.hg) - 1)]
        self.seite = Seite(self.o, len(self.seiten) + 1, hg)
        self.seiten.append(self.seite)
        # Grundlinie der ersten Zeile: auf eine Linie
        self.letzte_gl = None
        self.letztes_unten = self.px(self.o.oben) - self.U * 0.3
        self.naechste_min = self.px(self.o.oben) + self.zeilen_teilung - self.teilung
        self.x0 = self.x_links
        self.breite = self.x_rechts - self.x_links
        self.kaestchen_unten = None

    def auf_linie(self, y):
        """Rundet y auf die nächste Linie (Grundlinie) ≥ y."""
        if self.o.papier == "kariert":
            t, y0 = self.teilung, self.o.raster_y0
        elif self.o.papier == "liniert":
            t, y0 = self.teilung, self.o.erste_zeile
        else:
            return y
        n = math.ceil((y - y0) / t - 1e-6)
        return y0 + n * t

    def grundlinie_fuer(self, asc, desc, extra=0):
        if self.letzte_gl is None:
            y = max(self.naechste_min, self.letztes_unten + asc + 0.25 * self.U)
        else:
            y = max(self.letzte_gl + self.zeilen_teilung + extra * self.teilung,
                    self.letztes_unten + asc + 0.45 * self.U)
        y = self.auf_linie(y)
        if y + desc > self.seite.H - self.px(self.o.unten):
            self.neue_seite()
            return self.grundlinie_fuer(asc, desc)
        return y

    # -- Zeilen -----------------------------------------------------------
    def absatz(self, zeile, k=1.0, unterstreichen=0, einzug=0.0, extra=0, tabs=None):
        knoten = Parser(zeile).liste()
        ws = woerter(knoten)
        if not ws:
            return
        ctx = self.ctx
        U = self.U * k
        zeile_boxen = []           # [(box, deko, leer)]
        breite_verf = self.breite - einzug
        erste = True

        def ausgeben(boxen, erste_zeile):
            if not boxen:
                return
            asc = max(b.asc for b, _, _ in boxen)
            desc = max(b.desc for b, _, _ in boxen)
            dekos = any(d for _, d, _ in boxen) or unterstreichen
            if dekos:
                tief = max([b.desc for b, d, _ in boxen if d or unterstreichen] + [0])
                desc = max(desc, max(0.45 * U, tief + 0.18 * U) + 0.1 * U
                           + (0.3 * U if unterstreichen == 2 or any(d == 2 for _, d, _ in boxen) else 0))
            y = self.grundlinie_fuer(asc, desc, extra if erste_zeile else 0)
            self._zeile_zeichnen(boxen, y, einzug, unterstreichen, k, tabs)
            self.letzte_gl = y
            self.letztes_unten = y + desc

        # Wörter zu untrennbaren Gruppen zusammenfassen: nie direkt vor oder nach
        # einem Rechenzeichen umbrechen ("b = 3" bleibt zusammen)
        items = []
        for kn, leer, tab in ws:
            b = knoten_zu_box(ctx, kn, k)
            b.tab = tab
            sp = (0.8 * U * (1 + ctx.rng.normal(0, 0.1 * ctx.unruhe)) * leer) if leer else 0
            items.append((b, deko_von(kn), sp, ist_operator(kn) and not tab))
        def iw(it):
            l, r = tinte_lr(it[0])
            return r - l

        gruppen = []
        for i, it in enumerate(items):
            kleben = gruppen and (it[3] or items[i - 1][3])
            if kleben and sum(iw(j) + j[2] for j in gruppen[-1]) + iw(it) + it[2] < 0.6 * breite_verf:
                gruppen[-1].append(it)
            else:
                gruppen.append([it])
        lw = 0.0
        for g in gruppen:
            gw = sum(iw(j) + j[2] for j in g)
            if zeile_boxen and lw + gw > breite_verf:
                ausgeben(zeile_boxen, erste)
                erste = False
                zeile_boxen = []
                lw = 0
                g = [(g[0][0], g[0][1], 0, g[0][3])] + g[1:]
                gw = sum(iw(j) + j[2] for j in g)
            if gw > breite_verf:
                warne("Ein Wort/eine Formel ist breiter als die Zeile – wird überstehen")
            for b, d, sp, _ in g:
                zeile_boxen.append((b, d, sp))
            lw += gw
        ausgeben(zeile_boxen, erste)

    def _zeile_zeichnen(self, boxen, y, einzug, unterstreichen, k, tabs=None):
        rng = self.rng
        U = self.U * k
        u = self.o.unruhe
        steig = math.tan(math.radians(rng.normal(0, 0.35 * u)))  # Zeile leicht schief
        wellen = (rng.uniform(0, 6.28), rng.uniform(0.6, 1.6))
        x = self.x0 + einzug + rng.normal(0, 0.06 * U * u)
        start = x
        spans = []
        vorher = None
        for b, d, sp in boxen:
            l_ink, r_ink = tinte_lr(b)
            if vorher is not None and sp:
                # Wortabstand von Tinte zu Tinte messen
                x = vorher[0] + vorher[1] + sp - l_ink
            else:
                x += sp
            if getattr(b, "tab", 0) and tabs and b.tab <= len(tabs):
                x = max(x, self.x0 + tabs[b.tab - 1] - l_ink + rng.normal(0, 0.08 * U))
            vorher = (x, r_ink)
            dy = steig * (x - start) + 0.04 * U * u * math.sin(wellen[0] + wellen[1] * (x - start) / (8 * U))
            b.zeichnen(self.seite.tinte, x, y + dy)
            if d or unterstreichen:
                dd = max(d, unterstreichen)
                if spans and spans[-1][2] == dd and x - sp - spans[-1][1] < 2 * U:
                    spans[-1][1] = x + b.w
                    spans[-1][3] = max(spans[-1][3], b.desc)
                else:
                    spans.append([x, x + b.w, dd, b.desc])
            x += b.w
        for x0, x1, dd, tief in spans:
            self._unterstrich(x0, x1, y, dd, steig, start, U, tief)

    def _unterstrich(self, x0, x1, y, art, steig, start, U, tief=0.0):
        rng = self.rng
        pen = self.ctx.pen() * 0.85
        basis = max(0.45 * U, tief + 0.18 * U)
        for n in range(art):
            yy = y + basis + 0.3 * n * U
            a = x0 - 0.1 * U + rng.normal(0, 0.06 * U)
            b = x1 + 0.1 * U + rng.normal(0, 0.06 * U)
            d0 = steig * (a - start) + rng.normal(0, 0.04 * U)
            d1 = steig * (b - start) + rng.normal(0, 0.04 * U)
            self.seite.tinte.strich([(a, yy + d0), ((a + b) / 2, yy + (d0 + d1) / 2 + rng.normal(0, 0.03 * U)),
                                     (b, yy + d1)], pen, rng, wackel=0.04 * U)

    # -- Kästchenzeilen (schriftliches Rechnen) -----------------------------
    def kaestchen_zeile(self, inhalt):
        box = self.box
        inhalt = inhalt.rstrip()
        roh = inhalt.strip()
        x0 = self._kaestchen_x0()
        if roh and set(roh) <= set("-=_"):
            # Strich unter der vorigen Kästchenzeile
            if self.kaestchen_unten is None:
                return
            anfang = len(inhalt) - len(inhalt.lstrip())
            a = x0 + anfang * box
            b = x0 + len(inhalt) * box
            y = self.kaestchen_unten
            pen = self.ctx.pen() * 0.8
            doppelt = "=" in roh
            for n in range(2 if doppelt else 1):
                yy = y + ((-0.06 + n * 0.14) * box if doppelt else 0.02 * box)
                self.seite.tinte.strich([(a - 0.1 * box, yy + self.rng.normal(0, 0.03 * box)),
                                         (b + 0.1 * box, yy + self.rng.normal(0, 0.03 * box))],
                                        pen, self.rng, wackel=0.03 * box)
            return
        # Ziffern sollen ~ 3/4 Kästchen hoch sein
        k = 0.66 * box / (self.s.klassen.get("ziffer", 1.45) * self.U)
        if self.kaestchen_unten is None:
            unten = self.grundlinie_fuer(0.9 * box, 0)
            if self.letzte_gl is not None:
                unten = max(unten, self.auf_linie(self.letztes_unten + box))
        else:
            unten = self.kaestchen_unten + box
            if unten > self.seite.H - self.px(self.o.unten):
                self.neue_seite()
                unten = self.grundlinie_fuer(0.9 * box, 0)
        for i, ch in enumerate(inhalt):
            if ch == " ":
                continue
            bs = zeichen_box(self.ctx, ERSATZ.get(ch, ch if ch != "*" else "·"), k)
            if not bs:
                continue
            b = bs[0]
            mitte = x0 + (i + 0.5) * box + self.rng.normal(0, 0.03 * box)
            ys, ls, rs = b.profil()
            ink_mitte = (ls.min() + rs.max()) / 2 if len(ys) else b.w / 2
            gl = unten - 0.18 * box + self.rng.normal(0, 0.02 * box)
            if ch in ",.":
                mitte = x0 + (i + 0.95) * box
                ink_mitte = rs.max() if len(ys) else 0
            b.zeichnen(self.seite.tinte, mitte - ink_mitte, gl)
        self.kaestchen_unten = unten
        self.letzte_gl = unten
        self.letztes_unten = unten

    def _kaestchen_x0(self):
        if self.o.papier == "kariert":
            t = self.box
            x0 = self.o.raster_x0
            n = math.ceil((self.x0 - x0) / t - 1e-6)
            return x0 + n * t
        return self.x0

    # -- Steuerbefehle ------------------------------------------------------
    def befehl(self, zeile):
        teile = zeile[2:].split()
        if not teile:
            return
        b = teile[0].lower()
        if b == "seite":
            self.neue_seite()
        elif b == "abstand":
            n = float(teile[1]) if len(teile) > 1 else 1
            if self.letzte_gl is not None:
                self.letzte_gl += n * self.zeilen_teilung
                self.letztes_unten = self.letzte_gl
        elif b == "pos":
            x, y = float(teile[1]), float(teile[2])
            self.x0 = self.px(x)
            if len(teile) > 3:
                self.breite = self.px(float(teile[3]))
            else:
                self.breite = self.x_rechts - self.x0
            self.letzte_gl = None
            self.naechste_min = self.px(y)
            self.letztes_unten = -1e9          # Grundlinie liegt genau bei y
            self.kaestchen_unten = None
        elif b == "rand":
            self.x0 = self.x_links + self.px(float(teile[1]))
            self.breite = self.x_rechts - self.x0
        else:
            warne(f"Unbekannter Befehl ::{b}")

    # -- Gesamttext -----------------------------------------------------------
    def _tabspalten(self, zeilen):
        """Gemeinsame Tabulator-Positionen für einen Block aufeinanderfolgender Zeilen."""
        # Breite mehrfach "probeschreiben" (Varianten/Zittern), größten Wert nehmen
        messungen = [Ctx(self.s, self.U, np.random.default_rng(n), self.o) for n in range(5)]
        breiten = []
        for z in zeilen:
            einzug = (len(z) - len(z.lstrip(" "))) * 0.35 * self.U
            seg_w = []
            for seg in z.strip().split(TABZEICHEN):
                ws = woerter(Parser(seg).liste())
                ws_max = 0.0
                for mess in messungen:
                    w = 0.0
                    for i, (kn, leer, _) in enumerate(ws):
                        l, r = tinte_lr(knoten_zu_box(mess, kn))
                        w += (r - l) + (0.88 * self.U * leer if i else 0)
                    ws_max = max(ws_max, w)
                seg_w.append(ws_max)
            seg_w[0] += einzug
            breiten.append(seg_w)
        n = max(len(b) for b in breiten)
        spalten = []
        pos = 0.0
        for j in range(1, n):
            pos = max(pos + b[j - 1] for b in breiten if len(b) > j) + 2.0 * self.U
            spalten.append(pos)
        return spalten

    def text(self, txt):
        leerzeilen = 0
        alle = [re.sub(r"(?<=\S) {3,}(?=\S)", TABZEICHEN, z.rstrip())
                for z in txt.replace("\r\n", "\n").replace("\t", "   ").split("\n")]
        # Blöcke aufeinanderfolgender Zeilen mit Tabulatoren gemeinsam ausrichten
        tab_von = {}
        i = 0
        while i < len(alle):
            if TABZEICHEN in alle[i] and not alle[i].lstrip().startswith(("|", "::", "#")):
                j = i
                while j < len(alle) and alle[j].strip() and not alle[j].lstrip().startswith(("|", "::", "#")):
                    j += 1
                block = [z for z in alle[i:j] if TABZEICHEN in z]
                sp = self._tabspalten(block)
                for kk in range(i, j):
                    tab_von[kk] = sp
                i = j
            else:
                i += 1
        for nr, zeile in enumerate(alle):
            if zeile.startswith("::"):
                self.befehl(zeile)
                leerzeilen = 0
                continue
            if zeile.lstrip().startswith("|"):
                self.kaestchen_zeile(zeile.lstrip()[1:].replace(TABZEICHEN, "   "))
                leerzeilen = 0
                continue
            self.kaestchen_unten = None
            if not zeile.strip():
                leerzeilen += 1
                continue
            extra = 1 if leerzeilen and self.letzte_gl is not None else 0
            leerzeilen = 0
            einzug_n = len(zeile) - len(zeile.lstrip(" "))
            einzug = einzug_n * 0.35 * self.U
            inhalt = zeile.strip()
            m = re.match(r"^(#{1,3})\s+(.*)$", inhalt)
            if m:
                stufe = len(m.group(1))
                k = {1: 1.18, 2: 1.08, 3: 1.0}[stufe]
                ex = extra if self.letzte_gl is None else max(extra, 1 if stufe == 1 else extra)
                self.absatz(m.group(2), k=k, unterstreichen=1, einzug=einzug, extra=ex)
            else:
                self.absatz(inhalt, einzug=einzug, extra=extra, tabs=tab_von.get(nr))


# =========================================================================
def main():
    ap = argparse.ArgumentParser(description="Text in deiner Handschrift ausgeben")
    ap.add_argument("eingabe", help="Textdatei (UTF-8) oder - für stdin")
    ap.add_argument("-o", "--ausgabe", default="handschrift.pdf", help=".pdf oder .png")
    ap.add_argument("--papier", default="kariert", choices=["kariert", "liniert", "blanko", "transparent"])
    ap.add_argument("--farbe", default="blau", help="blau, koenigsblau, schwarz, rot, gruen oder #RRGGBB")
    ap.add_argument("--stift", default="original", choices=["original", "fein", "kuli"],
                    help="Strichstärke: original (wie Vorlage), fein, kuli (dünn, körnig)")
    ap.add_argument("--groesse", type=float, default=None, help="x-Höhe in mm (Standard 2.9 kariert / 2.7 sonst)")
    ap.add_argument("--zeilenabstand", type=float, default=8.5, help="mm (liniert/blanko)")
    ap.add_argument("--kaestchen", type=float, default=5.0, help="Kästchengröße in mm")
    ap.add_argument("--zeilen-kaestchen", dest="zeilen_kaestchen", type=int, default=2,
                    help="kariert: Zeilenabstand in Kästchen (Standard 2)")
    ap.add_argument("--rand", default="rechts", choices=["rechts", "links", "beide", "kein"])
    ap.add_argument("--links", type=float, default=20.0, help="linker Rand in mm")
    ap.add_argument("--rechts", type=float, default=25.0, help="rechter Rand (Korrekturrand) in mm")
    ap.add_argument("--oben", type=float, default=20.0)
    ap.add_argument("--unten", type=float, default=15.0)
    ap.add_argument("--umlaute", default="striche", choices=["striche", "vorlage", "punkte"],
                    help="striche = deine Umlaut-Striche (Standard), vorlage = alle Originale "
                         "(Ä teils mit Punkten), punkte = Punkte")
    ap.add_argument("--unruhe", type=float, default=1.0, help="0 = sehr ordentlich, 1 = natürlich, 2 = hastig")
    ap.add_argument("--seed", type=int, default=None, help="gleicher Seed = gleiches Schriftbild")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--scan", action="store_true", help="wie eingescannt/fotokopiert aussehen lassen")
    ap.add_argument("--hintergrund", default=None, help="Arbeitsblatt (PDF/PNG/JPG) zum Ausfüllen mit ::pos")
    o = ap.parse_args()

    txt = sys.stdin.read() if o.eingabe == "-" else open(o.eingabe, encoding="utf-8").read()
    if o.hintergrund and o.papier == "kariert":
        o.papier = "blanko"
    if o.groesse is None:
        o.groesse = 2.9 if o.papier == "kariert" else 2.7
    if o.seed is None:
        o.seed = int(hashlib.sha256(txt.encode()).hexdigest()[:8], 16)
    farbe = FARBEN.get(o.farbe)
    if farbe is None:
        m = re.match(r"^#?([0-9a-fA-F]{6})$", o.farbe)
        if not m:
            raise SystemExit(f"Unbekannte Farbe {o.farbe}")
        farbe = tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4))

    schrift = Schrift(o.stift, o.umlaute)
    setzer = Setzer(o, schrift)
    setzer.text(txt)
    rng = np.random.default_rng(o.seed + 1)
    bilder = [s.fertig(farbe, o.scan, rng) for s in setzer.seiten]

    ziel = o.ausgabe
    os.makedirs(os.path.dirname(os.path.abspath(ziel)), exist_ok=True)
    if ziel.lower().endswith(".pdf"):
        rgb = [b.convert("RGB") for b in bilder]
        rgb[0].save(ziel, save_all=True, append_images=rgb[1:], resolution=o.dpi)
        print(f"{ziel}  ({len(rgb)} Seite{'n' if len(rgb) > 1 else ''})")
    else:
        basis, end = os.path.splitext(ziel)
        end = end or ".png"
        for i, b in enumerate(bilder, 1):
            p = ziel if len(bilder) == 1 else f"{basis}_{i}{end}"
            if end.lower() in (".jpg", ".jpeg"):
                b.convert("RGB").save(p, quality=92, dpi=(o.dpi, o.dpi))
            else:
                b.save(p, dpi=(o.dpi, o.dpi))
            print(p)


if __name__ == "__main__":
    main()
