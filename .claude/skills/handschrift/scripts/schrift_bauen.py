#!/usr/bin/env python3
"""Baut aus den ausgeschnittenen Zeichen eine echte Schriftdatei (OpenType .otf).

    python3 schrift_bauen.py -o MeineHandschrift.otf

Die Schrift lässt sich in Word, Pages, GoodNotes, Canva … installieren.
Variante 2 jedes Buchstabens steckt als Stilsatz 1 (ss01) mit drin.
Für das realistischste Ergebnis (zwei Varianten im Wechsel, natürliches Zittern,
Brüche, Kästchenrechnen) bleibt schreiben.py die bessere Wahl – die Schrift ist das Extra.

Benötigt: fonttools, potracer (pip install fonttools potracer), numpy, Pillow.
"""
import argparse
import os
import sys


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schreiben import Schrift  # noqa: E402

UPM = 1000
XH = 430                    # x-Höhe in Schrifteinheiten


def umriss(variante, skal, lsb):
    import potrace
    m = variante.a > 0.5
    pfade = potrace.Bitmap(~m).trace(turdsize=6, alphamax=1.0, opttolerance=0.2)
    x0 = variante.links_px
    gl = variante.gl

    def P(p):
        return ((p.x - x0) * skal + lsb, (gl - p.y) * skal)

    konturen = []
    for c in pfade:
        segs = []
        start = P(c.start_point)
        for s in c.segments:
            if s.is_corner:
                segs.append(("l", P(s.c)))
                segs.append(("l", P(s.end_point)))
            else:
                segs.append(("c", P(s.c1), P(s.c2), P(s.end_point)))
        konturen.append((start, segs))
    return konturen


def main():
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.t2CharStringPen import T2CharStringPen

    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--ausgabe", default="MeineHandschrift.otf")
    ap.add_argument("--name", default="Meine Handschrift")
    args = ap.parse_args()

    s = Schrift()
    skal = XH / s.ppu
    rand = int(0.085 * XH)
    namen = [".notdef", "space"]
    cmap = {32: "space"}
    charstrings = {}
    breiten = {".notdef": (500, 0), "space": (int(0.8 * XH), 0)}
    alt = []

    def glyph_bauen(name, var):
        pen = T2CharStringPen(0, None)
        for start, segs in umriss(var, skal, rand):
            pen.moveTo(start)
            for sg in segs:
                if sg[0] == "l":
                    pen.lineTo(sg[1])
                else:
                    pen.curveTo(sg[1], sg[2], sg[3])
            pen.closePath()
        w = int(round((var.rechts_px - var.links_px) * skal + 2 * rand))
        cs = pen.getCharString()
        charstrings[name] = cs
        breiten[name] = (w, rand)

    for ch, vs in sorted(s.gl.items()):
        if ch == "¨":
            continue
        name = f"uni{ord(ch):04X}"
        glyph_bauen(name, vs[0])
        namen.append(name)
        cmap[ord(ch)] = name
        if len(vs) > 1:
            glyph_bauen(name + ".alt", vs[1])
            namen.append(name + ".alt")
            alt.append((name, name + ".alt"))

    leer = T2CharStringPen(500, None)
    leer.moveTo((50, 0)); leer.lineTo((450, 0)); leer.lineTo((450, 700)); leer.lineTo((50, 700)); leer.closePath()
    leer.moveTo((100, 50)); leer.lineTo((100, 650)); leer.lineTo((400, 650)); leer.lineTo((400, 50)); leer.closePath()
    charstrings[".notdef"] = leer.getCharString()
    charstrings["space"] = T2CharStringPen(breiten["space"][0], None).getCharString()

    fb = FontBuilder(UPM, isTTF=False)
    fb.setupGlyphOrder(namen)
    fb.setupCharacterMap(cmap)
    fb.setupCFF(args.name.replace(" ", ""), {"FullName": args.name}, charstrings, {})
    fb.setupHorizontalMetrics(breiten)
    asc, desc = int(XH * 2.0), -int(XH * 0.75)
    fb.setupHorizontalHeader(ascent=asc, descent=desc)
    fb.setupNameTable({"familyName": args.name, "styleName": "Regular"})
    fb.setupOS2(sTypoAscender=asc, sTypoDescender=desc, usWinAscent=asc, usWinDescent=-desc,
                sxHeight=XH, sCapHeight=int(XH * s.klassen["gross"]))
    fb.setupPost()
    if alt:
        from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
        fea = "feature ss01 {\n" + "".join(f"  sub {a} by {b};\n" for a, b in alt) + "} ss01;\n"
        fea += "feature salt {\n" + "".join(f"  sub {a} by {b};\n" for a, b in alt) + "} salt;\n"
        addOpenTypeFeaturesFromString(fb.font, fea)
    fb.save(args.ausgabe)
    print(f"{args.ausgabe}: {len(cmap) - 1} Zeichen, {len(alt)} Zweitvarianten")


if __name__ == "__main__":
    main()
