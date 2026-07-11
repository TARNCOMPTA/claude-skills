#!/usr/bin/env python3
"""
Remplit le questionnaire DGFIP 751-SD (activité professionnelle) en superposant
texte et croix sur le PDF scanné (le formulaire n'a PAS de champs AcroForm).

Usage :
    python fill_751sd.py --scan SCAN.pdf --config data.json --out rempli.pdf
    python fill_751sd.py --scan SCAN.pdf --check            # rend une grille de calibrage
    python fill_751sd.py ... --offset DX DY                  # décale TOUT (px @150dpi) si scan translaté

Le fichier de config JSON est un simple dictionnaire {nom_de_champ: valeur} :
  - champ texte  -> valeur = chaîne
  - champ "check"-> valeur = true  (dessine une croix dans la case)
  - champ "block"-> valeur = liste de lignes (cadre 5)
Voir references/champs_et_coordonnees.md pour la liste complète des noms de champs.
"""
import argparse, io, json, os, sys, subprocess

from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from pypdf import PdfReader, PdfWriter

DPI = 150
S = 72.0 / DPI                       # pixel(@150dpi) -> point PDF
A4 = (595.2, 841.68)                 # largeur, hauteur en points

FONT = "DV"
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

# ---------------------------------------------------------------------------
# CARTE DES CHAMPS  (coordonnées mesurées sur le modèle 751-SD standard, @150dpi)
# px = position horizontale (bord gauche du texte / de la croix)
# py = ligne de base du texte (ou base de la croix) en pixels depuis le HAUT
# kind : "text" | "check" | "block"
# ---------------------------------------------------------------------------
FIELDS = {
    # ---- PAGE 1 · Cadre 1 : identification -------------------------------
    "adresse_courriel":          dict(page=1, kind="text",  x=462, y=690, size=9),
    "telephone_portable":        dict(page=1, kind="text",  x=462, y=720, size=9),
    "telephone_fixe":            dict(page=1, kind="text",  x=462, y=748, size=9),
    "date_debut_activite":       dict(page=1, kind="text",  x=462, y=780, size=9),
    "date_cloture_1er_exercice": dict(page=1, kind="text",  x=462, y=808, size=9),
    # ---- PAGE 1 · Cadre 2 : comptable ------------------------------------
    "comptable_nom_adresse":     dict(page=1, kind="text",  x=462, y=875, size=8.5),
    "comptable_tel_courriel":    dict(page=1, kind="text",  x=462, y=901, size=8.5),
    "oga":                       dict(page=1, kind="text",  x=462, y=928, size=8.5),
    # ---- PAGE 1 · Cadre 3 : locaux ---------------------------------------
    "chk_exerce_domicile":       dict(page=1, kind="check", x=475, y=963, size=12),
    "domicile_m2":               dict(page=1, kind="text",  x=1108, y=1002, size=9),
    "situation_locaux":          dict(page=1, kind="text",  x=462, y=1155, size=9),
    "numero_lot":                dict(page=1, kind="text",  x=462, y=1195, size=9),
    "precedent_occupant":        dict(page=1, kind="text",  x=462, y=1233, size=9),
    "superficie_totale":         dict(page=1, kind="text",  x=462, y=1272, size=9),
    "affect_professionnel":      dict(page=1, kind="text",  x=470, y=1332, size=8),
    "affect_industriel":         dict(page=1, kind="text",  x=470, y=1362, size=8),
    "affect_commercial":         dict(page=1, kind="text",  x=470, y=1390, size=8),
    "affect_habitation":         dict(page=1, kind="text",  x=470, y=1418, size=8),
    "util_magasin":              dict(page=1, kind="text",  x=470, y=1492, size=8),
    "util_entrepot":             dict(page=1, kind="text",  x=470, y=1520, size=8),
    "util_bureaux":              dict(page=1, kind="text",  x=470, y=1548, size=8),
    "util_autres":               dict(page=1, kind="text",  x=470, y=1576, size=8),
    # ---- PAGE 2 : statut d'occupation ------------------------------------
    "chk_proprietaire":              dict(page=2, kind="check", x=415, y=67,  size=13),
    "chk_locataire":                 dict(page=2, kind="check", x=415, y=157, size=13),
    "chk_sous_locataire":            dict(page=2, kind="check", x=415, y=225, size=13),
    "chk_domiciliation_commerciale": dict(page=2, kind="check", x=415, y=315, size=13),
    "chk_domiciliation_gratuite":    dict(page=2, kind="check", x=415, y=390, size=13),
    "statut_detail":                 dict(page=2, kind="text",  x=418, y=438, size=7),
    "autres_locataires":             dict(page=2, kind="text",  x=418, y=478, size=8.5),
    "chk_parkings":                  dict(page=2, kind="check", x=415, y=525, size=13),
    "parkings_detail":               dict(page=2, kind="text",  x=418, y=560, size=7),
    "chk_meuble_tourisme":           dict(page=2, kind="check", x=415, y=612, size=13),
    "chk_meuble_autre_1459":         dict(page=2, kind="check", x=415, y=645, size=13),
    "chk_autre_local_meuble":        dict(page=2, kind="check", x=415, y=677, size=13),
    # ---- PAGE 2 · Cadre 4 : divers ---------------------------------------
    "chk_option_is":                 dict(page=2, kind="check", x=415, y=765, size=13),
    "chk_membre_scm":                dict(page=2, kind="check", x=415, y=840, size=13),
    "membre_scm_detail":             dict(page=2, kind="text",  x=418, y=882, size=6.8),
    "chk_chambre_metiers":           dict(page=2, kind="check", x=415, y=903, size=13),
    # ---- PAGE 2 · Cadre 5 : autre / compléments --------------------------
    "cadre5":                        dict(page=2, kind="block", x=55,  y=1004, size=8.5, dy=20),
    # ---- PAGE 2 : date, qualité et signature (optionnel) -----------------
    "fait_a_le":                     dict(page=2, kind="text",  x=690, y=1360, size=9),
    "qualite":                       dict(page=2, kind="text",  x=690, y=1385, size=9),
}

INK = (0.05, 0.05, 0.35)             # bleu encre


def build_overlay(config, npages, dx=0, dy=0):
    pdfmetrics.registerFont(TTFont(FONT, FONT_PATH))
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)

    def X(px): return (px + dx) * S
    def Y(py): return A4[1] - (py + dy) * S

    by_page = {p: [] for p in range(1, npages + 1)}
    for name, val in config.items():
        if name not in FIELDS:
            print(f"  [!] champ inconnu ignoré : {name}", file=sys.stderr)
            continue
        f = FIELDS[name]
        by_page[f["page"]].append((f, val))

    for p in range(1, npages + 1):
        c.setFillColorRGB(*INK)
        for f, val in by_page[p]:
            if f["kind"] == "check":
                if val:
                    c.setFont(FONT, f["size"])
                    c.drawString(X(f["x"]), Y(f["y"]), "X")
            elif f["kind"] == "text":
                if val not in (None, "", []):
                    c.setFont(FONT, f["size"])
                    c.drawString(X(f["x"]), Y(f["y"]), str(val))
            elif f["kind"] == "block":
                if val:
                    c.setFont(FONT, f["size"])
                    yy = f["y"]
                    for line in val:
                        c.drawString(X(f["x"]), Y(yy), str(line))
                        yy += f["dy"]
        c.showPage()
    c.save()
    buf.seek(0)
    return PdfReader(buf)


def fill(scan, config, out, dx=0, dy=0):
    base = PdfReader(scan)
    overlay = build_overlay(config, len(base.pages), dx, dy)
    w = PdfWriter()
    for i, page in enumerate(base.pages):
        if i < len(overlay.pages):
            page.merge_page(overlay.pages[i])
        w.add_page(page)
    with open(out, "wb") as fh:
        w.write(fh)
    print("PDF rempli :", out)


def calibrate(scan, out_prefix="calib"):
    """Rend chaque page en PNG avec une grille de coordonnées (px @150dpi)."""
    from PIL import Image, ImageDraw
    tmp = "_calib_src.png"
    subprocess.run(["pdftoppm", "-png", "-r", str(DPI), scan, "_cpg"], check=True)
    pages = sorted(f for f in os.listdir(".") if f.startswith("_cpg") and f.endswith(".png"))
    for f in pages:
        im = Image.open(f).convert("RGB"); d = ImageDraw.Draw(im); W, H = im.size
        for x in range(0, W, 50):
            d.line([(x, 0), (x, H)], fill=(255, 0, 0) if x % 100 == 0 else (255, 190, 190))
            if x % 100 == 0: d.text((x + 1, 2), str(x), fill=(255, 0, 0))
        for y in range(0, H, 50):
            d.line([(0, y), (W, y)], fill=(0, 0, 255) if y % 100 == 0 else (190, 190, 255))
            if y % 100 == 0: d.text((2, y + 1), str(y), fill=(0, 0, 255))
        name = f"{out_prefix}-{f.replace('_cpg-', '').replace('.png','')}.png"
        im.save(name); print("grille :", name)
        os.remove(f)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan", required=True)
    ap.add_argument("--config")
    ap.add_argument("--out", default="751-SD_rempli.pdf")
    ap.add_argument("--offset", nargs=2, type=int, metavar=("DX", "DY"), default=[0, 0])
    ap.add_argument("--check", action="store_true", help="rend une grille de calibrage")
    a = ap.parse_args()
    if a.check:
        calibrate(a.scan)
    else:
        cfg = json.load(open(a.config, encoding="utf-8"))
        fill(a.scan, cfg, a.out, a.offset[0], a.offset[1])
