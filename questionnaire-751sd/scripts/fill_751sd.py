#!/usr/bin/env python3
"""
Remplit le questionnaire DGFIP 751-SD (activité professionnelle) en superposant
texte et croix sur le PDF scanné (le formulaire n'a PAS de champs AcroForm).

Usage :
    python3 fill_751sd.py --scan SCAN.pdf --config data.json --out rempli.pdf
    python3 fill_751sd.py --scan SCAN.pdf --config data.json --out rempli.pdf --apercu
                                                   # écrit aussi une image par page, à regarder
    python3 fill_751sd.py --scan SCAN.pdf --check  # rend une grille de calibrage
    python3 fill_751sd.py ... --offset DX DY       # décale TOUT (px @150dpi) si scan translaté

Le fichier de config JSON est un simple dictionnaire {nom_de_champ: valeur} :
  - champ texte   -> valeur = chaîne
  - champ "check" -> valeur = true  (dessine une croix dans la case)
  - champ "block" -> valeur = liste de lignes (cadre 5)
Voir references/champs_et_coordonnees.md pour la liste complète des noms de champs.

Code retour : 0 = PDF produit ; 2 = PDF produit, mais un texte trop long est à
raccourcir ; 1 = donnée à corriger, aucun PDF produit.
"""
import argparse
import difflib
import io
import json
import os
import sys
from datetime import datetime

import pypdfium2 as pdfium
from pypdf import PdfReader, PdfWriter, Transformation
from pypdf.errors import PyPdfError
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

DPI = 150
S = 72.0 / DPI                       # pixel(@150dpi) -> point PDF
A4 = (595.2, 841.68)                 # largeur, hauteur en points
FONT = "Helvetica"                   # police standard des PDF, avec les accents français
TAILLE_MIN = 6                       # en dessous, le texte n'est plus lisible une fois imprimé
BORD_DROIT = 1195                    # limite droite du cadre imprimé (px @150dpi)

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

# Un seul statut d'occupation peut être coché
STATUTS = ["chk_proprietaire", "chk_locataire", "chk_sous_locataire", "chk_domiciliation_commerciale",
           "chk_domiciliation_gratuite"]
# Champs qui complètent une case : renseignés sans elle, ou elle sans eux, ils se contredisent
COMPLEMENTS = {"chk_exerce_domicile": "domicile_m2", "chk_parkings": "parkings_detail",
               "chk_membre_scm": "membre_scm_detail"}
PIECES = {"chk_locataire": "le bail", "chk_sous_locataire": "le contrat de sous-location",
          "chk_domiciliation_commerciale": "le contrat de domiciliation",
          "chk_domiciliation_gratuite": "la convention ou l'autorisation de domiciliation",
          "chk_option_is": "la lettre d'option à l'impôt sur les sociétés"}
EQUIVALENTS = str.maketrans({"\u202f": " ", "\u00a0": " ", "\u2212": "-", "\u2011": "-", "\u2610": "", "\u2192": "->"})

INK = (0.05, 0.05, 0.35)             # bleu encre


def texte(v):
    """Texte imprimable avec la police standard (jeu cp1252)."""
    return str(v).translate(EQUIVALENTS).encode("cp1252", errors="replace").decode("cp1252")


def verifier(config):
    """Erreurs qui empêchent de remplir, puis points à signaler."""
    erreurs, points = [], []
    for nom, val in config.items():
        f = FIELDS.get(nom)
        if not f:
            proche = difflib.get_close_matches(nom, FIELDS, 1)
            erreurs.append(f"champ inconnu « {nom} »" + (f", vouliez-vous dire « {proche[0]} » ?" if proche else ""))
        elif f["kind"] == "check" and not isinstance(val, bool):
            erreurs.append(f"« {nom} » est une case : mettre true ou false")
        elif f["kind"] == "block" and val and not isinstance(val, list):
            erreurs.append(f"« {nom} » attend une liste de lignes")
        elif isinstance(val, str) and ("votre cabinet" in val.lower() or "VOTRE VILLE" in val):
            erreurs.append(f"« {nom} » contient encore l'exemple « {val} » : mettre les coordonnées réelles")
        if nom.startswith("date_") and val:
            try:
                datetime.strptime(str(val), "%d/%m/%Y")
            except ValueError:
                erreurs.append(f"« {nom} » : date « {val} » impossible (attendu JJ/MM/AAAA)")
    coches = [s for s in STATUTS if config.get(s)]
    if len(coches) > 1:
        erreurs.append(f"un seul statut d'occupation peut être coché, reçu : {', '.join(coches)}")
    if not coches:
        points.append("aucun statut d'occupation coché")
    elif coches[0] != "chk_proprietaire" and not config.get("statut_detail"):
        points.append("statut_detail vide : préciser le propriétaire et la société hébergeante")
    for case, detail in COMPLEMENTS.items():
        if bool(config.get(case)) != bool(config.get(detail)):
            points.append(f"« {case} » et « {detail} » vont ensemble : un seul des deux est rempli")
    return erreurs, points


def build_overlay(config, npages, dx=0, dy=0):
    """Calque transparent au format A4, et liste des textes trop longs."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    trop_longs = []

    def ecrire(nom, f, y, t):
        """Réduit la police si le texte dépasse le cadre, jusqu'à une taille lisible."""
        t, taille = texte(t), f["size"]
        place = (BORD_DROIT - f["x"]) * S
        largeur = stringWidth(t, FONT, taille)
        if largeur > place:
            taille = max(TAILLE_MIN, taille * place / largeur)
            if stringWidth(t, FONT, taille) > place + 0.5:
                trop_longs.append(f"« {nom} » dépasse le cadre, le raccourcir : {t[:60]}…")
        c.setFont(FONT, taille)
        c.drawString((f["x"] + dx) * S, A4[1] - (y + dy) * S, t)

    for p in range(1, npages + 1):
        c.setFillColorRGB(*INK)
        for nom, val in config.items():
            f = FIELDS[nom]
            if f["page"] != p or val in (None, "", [], False):
                continue
            if f["kind"] == "block":
                for i, ligne in enumerate(val):
                    ecrire(nom, f, f["y"] + i * f["dy"], ligne)
            else:
                ecrire(nom, f, f["y"], "X" if f["kind"] == "check" else val)
        c.showPage()
    c.save()
    buf.seek(0)
    return PdfReader(buf), trop_longs


def fill(scan, config, out, dx=0, dy=0):
    base = PdfReader(scan)
    if len(base.pages) < 2:
        raise ValueError(f"{len(base.pages)} page dans ce PDF : le 751-SD en compte deux, il manque le verso")
    overlay, trop_longs = build_overlay(config, 2, dx, dy)
    w = PdfWriter()
    for i, page in enumerate(base.pages):
        if i < 2:
            if page.rotation:
                page.transfer_rotation_to_content()
            # Scan d'une autre taille que A4 : le calque suit la page
            b = page.mediabox
            page.merge_transformed_page(overlay.pages[i], Transformation().scale(
                float(b.width) / A4[0], float(b.height) / A4[1]).translate(float(b.left), float(b.bottom)))
        w.add_page(page)
    with open(out, "wb") as fh:
        w.write(fh)
    return trop_longs


def recapitulatif(config, points):
    """Contrôle à recopier dans la réponse : rempli, vide, à confirmer, à joindre."""
    rempli = {n: v for n, v in config.items() if v not in (None, "", [], False)}
    print("\nREMPLI")
    for n, v in rempli.items():
        print(f"  {n} : " + ("X" if v is True else " / ".join(v) if isinstance(v, list) else str(v)))
    vides = [n for n, f in FIELDS.items() if n not in rempli and f["kind"] == "text" and n not in ("fait_a_le", "qualite")]
    print("\nLAISSÉ VIDE, à compléter ou déjà imprimé sur le formulaire\n  " + ", ".join(vides))
    joindre = [p for c, p in PIECES.items() if config.get(c)]
    if joindre:
        print("\nÀ JOINDRE\n  " + "\n  ".join(joindre))
    if points:
        print("\nÀ CONFIRMER\n  " + "\n  ".join(points))
    print("\nÀ dater et signer par le client.")


def images(pdf, prefixe, grille=False):
    """Une image PNG par page à 150 dpi, avec en option une grille de coordonnées."""
    from PIL import ImageDraw
    doc = pdfium.PdfDocument(pdf)
    for n in range(min(2, len(doc))):
        im = doc[n].render(scale=DPI / 72).to_pil().convert("RGB")
        if grille:
            d = ImageDraw.Draw(im)
            for x in range(0, im.width, 50):
                d.line([(x, 0), (x, im.height)], fill=(255, 0, 0) if x % 100 == 0 else (255, 190, 190))
                if x % 100 == 0:
                    d.text((x + 1, 2), str(x), fill=(255, 0, 0))
            for y in range(0, im.height, 50):
                d.line([(0, y), (im.width, y)], fill=(0, 0, 255) if y % 100 == 0 else (190, 190, 255))
                if y % 100 == 0:
                    d.text((2, y + 1), str(y), fill=(0, 0, 255))
        nom = f"{prefixe}-{n + 1}.png"
        im.save(nom)
        print("image :", nom)
    doc.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scan", required=True, help="PDF du questionnaire vierge scanné")
    ap.add_argument("--config", help="JSON des champs à remplir")
    ap.add_argument("--out", default="751-SD_rempli.pdf")
    ap.add_argument("--offset", nargs=2, type=int, metavar=("DX", "DY"), default=[0, 0])
    ap.add_argument("--check", action="store_true", help="rend une grille de calibrage")
    ap.add_argument("--apercu", action="store_true", help="rend le PDF rempli en images")
    a = ap.parse_args()
    try:
        if a.check:
            images(a.scan, "calib", grille=True)
            return
        if not a.config:
            ap.error("--config est nécessaire pour remplir le questionnaire")
        with open(a.config, encoding="utf-8") as f:
            cfg = json.load(f)
        if not isinstance(cfg, dict) or not cfg:
            sys.exit("ERREUR : le JSON doit être un dictionnaire {champ: valeur}.")
        erreurs, points = verifier(cfg)
        if erreurs:
            sys.exit("ERREUR, aucun PDF produit :\n  " + "\n  ".join(erreurs))
        trop_longs = fill(a.scan, cfg, a.out, *a.offset)
    except (OSError, ValueError, PyPdfError, pdfium.PdfiumError) as ex:
        sys.exit(f"ERREUR, aucun PDF produit : {ex}")
    print("PDF rempli :", a.out)
    if a.apercu:
        images(a.out, os.path.splitext(a.out)[0])
    recapitulatif(cfg, points)
    for t in trop_longs:
        print("ATTENTION :", t)
    sys.exit(2 if trop_longs else 0)


if __name__ == "__main__":
    main()
