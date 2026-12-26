#!/usr/bin/env python3
"""
Générateur d'attestations d'expert-comptable, au format PDF.

Présentation : accent bordeaux, titre « Attestation » en Fraunces, texte en Inter,
en-tête logo et coordonnées, encadré bénéficiaire, sections à pastille, bloc
signature et pied de page légal.

Usage :
    python3 generate_attestation.py config.json sortie.pdf

Le contenu vient de config.json (voir references/structure_config.md). Les
coordonnées du cabinet, le signataire et la couleur viennent de assets/cabinet.json.
Le logo (assets/logo.png) et la signature (assets/signature.png) sont facultatifs.

Code retour : 0 = PDF produit ; 1 = donnée à corriger, aucun PDF produit.
"""
import argparse
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor, white
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Flowable, Frame, KeepTogether, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle)

ASSETS = Path(__file__).resolve().parent.parent / "assets"
MARGE = 17 * mm
LARGEUR = A4[0] - 2 * MARGE
PIED = 26 * mm

ENCRE, TEXTE, CORPS = HexColor("#13161d"), HexColor("#3a4252"), HexColor("#2a3344")
GRIS, GRIS_CLAIR, FILET = HexColor("#7a828f"), HexColor("#8b93a1"), HexColor("#e7eaef")
FOND_PAIR = HexColor("#faf7f8")

LEGAL = (
    "{nom} — {qualite}, membre de l'Ordre des Experts-Comptables — SIRET {siret}.",
    "Document établi conformément aux normes professionnelles. La responsabilité de "
    "l'expert-comptable est limitée aux travaux qui lui ont été confiés et aux documents qui lui "
    "ont été remis. Toute reproduction partielle est interdite sans autorisation.",
)
MENTION_FINALE_DEFAUT = (
    "La présente attestation est établie à la demande de l'intéressé(e) pour servir et valoir ce que "
    "de droit, sur la base des éléments comptables qui m'ont été communiqués."
)
MOIS_FR = ["", "janvier", "février", "mars", "avril", "mai", "juin", "juillet",
           "août", "septembre", "octobre", "novembre", "décembre"]
TYPES = {"rows", "table", "text"}


class DonneeInvalide(Exception):
    """Donnée à corriger : aucun PDF n'est produit."""


# ── Textes ──────────────────────────────────────────────────────────────

def typo(s):
    """Espaces insécables : ponctuation double, milliers et symboles ne se séparent pas."""
    s = "" if s is None else str(s).replace("\u202f", "\u00a0")
    s = re.sub(r"\s+([;:!?%€»])", "\u00a0\\1", s)
    s = re.sub(r"(«|n°)\s+", "\\1\u00a0", s)
    return re.sub(r"(?<=\d)[ \u00a0](?=\d{3}(?!\d))", "\u00a0", s)


def riche(s):
    """Texte prêt pour un Paragraph : caractères spéciaux neutralisés, retours à la ligne gardés."""
    return escape(typo(s)).replace("\n", "<br/>")


def fmt_date_fr(value):
    """'2025-06-26' -> '26 juin 2025'. Une date déjà en toutes lettres est gardée."""
    s = str(value or date.today().isoformat()).strip()
    if not re.fullmatch(r"[\d/.-]+", s):
        return s
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            d = datetime.strptime(s, fmt)
            return f"{'1er' if d.day == 1 else d.day} {MOIS_FR[d.month]} {d.year}"
        except ValueError:
            continue
    raise DonneeInvalide(f"fait_le : date « {s} » impossible (attendu AAAA-MM-JJ).")


# ── Vérification du contenu ─────────────────────────────────────────────

def textes(x):
    """Tous les textes du JSON, à n'importe quel niveau."""
    if isinstance(x, str):
        return [x]
    valeurs = x.values() if isinstance(x, dict) else x if isinstance(x, list) else []
    return [t for v in valeurs for t in textes(v)]


def verifier(cfg):
    if not isinstance(cfg, dict):
        raise DonneeInvalide("le JSON doit décrire une attestation, entre accolades.")
    benef = cfg.get("beneficiaire")
    if not isinstance(benef, dict) or not str(benef.get("nom") or "").strip():
        raise DonneeInvalide("beneficiaire.nom est obligatoire.")
    if not str(cfg.get("objet") or "").strip():
        raise DonneeInvalide("objet est obligatoire : c'est le fait attesté.")
    for i, sec in enumerate(cfg.get("sections") or [], 1):
        nom = f"section {i} (« {sec.get('titre', '')} »)"
        genre = sec.get("type", "text")
        if genre not in TYPES:
            raise DonneeInvalide(f"{nom} : type « {genre} » inconnu (rows, table ou text).")
        if genre == "text":
            if not str(sec.get("contenu") or "").strip():
                raise DonneeInvalide(f"{nom} : contenu vide.")
            continue
        lignes = sec.get("lignes") or []
        if not lignes:
            raise DonneeInvalide(f"{nom} : aucune ligne.")
        for n, ligne in enumerate(lignes, 1):
            if genre == "rows" and (not isinstance(ligne, dict) or ligne.get("valeur") in (None, "")):
                raise DonneeInvalide(f"{nom}, ligne {n} : valeur manquante. Ne pas l'inventer, la demander.")
            if genre == "table" and (not isinstance(ligne, list) or len(ligne) != len(sec.get("entetes") or [])):
                raise DonneeInvalide(f"{nom}, ligne {n} : autant de cellules que d'en-têtes attendu.")
    trous = [x for s in textes(cfg) for x in re.findall(r"\[[^\[\]]{2,40}\]|\bXX+\b|\bTODO\b", s)]
    if trous:
        raise DonneeInvalide(f"texte à compléter resté dans l'attestation : {', '.join(sorted(set(trous)))}.")


def lire_cabinet(cfg):
    chemin = ASSETS / "cabinet.json"
    try:
        cab = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex:
        raise DonneeInvalide(f"assets/cabinet.json illisible ({ex}).")
    for cle, dans_cfg in (("signataire", "soussigne_nom"), ("numero_ordre", "numero_ordre"), ("accent", "accent")):
        cab[cle] = cfg.get(dans_cfg) or cab.get(cle, "")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", cab["accent"] or ""):
        raise DonneeInvalide(f"accent : couleur « {cab['accent']} » illisible (attendu #RRVVBB).")
    return cab


# ── Éléments de mise en page ────────────────────────────────────────────

class Espace(Flowable):
    """Texte court en lettres espacées, coupé entre les mots s'il dépasse. Pastille en option."""

    def __init__(self, texte, police, taille, couleur, approche, pastille=None, aligne="g"):
        super().__init__()
        self.t, self.police, self.taille, self.couleur = str(texte), police, taille, couleur
        self.approche, self.pastille, self.aligne = approche * taille, pastille, aligne
        self.retrait = 5.25 + 2.4 * mm if pastille else 0

    def large(self, s):
        return pdfmetrics.stringWidth(s, self.police, self.taille) + self.approche * max(0, len(s) - 1)

    def wrap(self, dispo, _):
        self.dispo, self.lignes = dispo, [""]
        for mot in self.t.split(" "):
            essai = f"{self.lignes[-1]} {mot}".strip()
            if self.lignes[-1] and self.large(essai) > dispo - self.retrait:
                self.lignes.append(mot)
            else:
                self.lignes[-1] = essai
        self.pas = self.taille * 1.25
        return dispo, self.pas * len(self.lignes)

    def draw(self):
        c, h = self.canv, self.pas * len(self.lignes)
        if self.pastille:
            c.setFillColor(self.pastille)
            c.circle(2.62, h - self.pas / 2, 2.62, stroke=0, fill=1)
        for i, ligne in enumerate(self.lignes):
            x = self.dispo - self.large(ligne) if self.aligne == "d" else self.retrait
            t = c.beginText(x, h - self.pas * (i + 1) + self.taille * 0.27)
            t.setFont(self.police, self.taille)
            t.setFillColor(self.couleur)
            t.setCharSpace(self.approche)
            t.textLine(ligne)
            t.setCharSpace(0)
            c.drawText(t)


class Entete(Flowable):
    """Logo ou nom du cabinet à gauche, coordonnées à droite."""

    def __init__(self, cab):
        super().__init__()
        self.cab = cab

    def wrap(self, dispo, _):
        self.dispo = dispo
        return dispo, 73

    def draw(self):
        c, cab = self.canv, self.cab
        y = 73 - 10
        c.setFillColor(GRIS)
        c.setFont("Inter", 8.5)
        for t in (cab["adresse"], cab["cp"], cab["tel"], cab["email"]):
            c.drawRightString(self.dispo, y, t)
            y -= 14
        c.drawRightString(self.dispo, y - 1 * mm, f"SIRET {cab['siret']}")
        logo = ASSETS / "logo.png"
        if logo.exists():
            img = ImageReader(str(logo))
            l, h = img.getSize()
            ech = min(15 * mm / h, self.dispo * 0.55 / l)
            c.drawImage(img, 0, 36.5 - h * ech / 2, l * ech, h * ech, mask="auto")
        else:
            t = c.beginText(0, 31)
            t.setFont("Inter-SemiBold", 15)
            t.setFillColor(HexColor(cab["accent"]))
            t.setCharSpace(0.4)
            t.textLine(cab["nom"])
            c.drawText(t)


class Carte(Flowable):
    """Encadré à coins arrondis autour d'une suite d'éléments."""

    def __init__(self, contenu, marge_x=5.3 * mm, marge_y=4.2 * mm):
        super().__init__()
        self.contenu, self.mx, self.my = contenu, marge_x, marge_y

    def wrap(self, dispo, haut):
        self.l = dispo
        self.hauteurs = [e.wrap(dispo - 2 * self.mx, haut)[1] for e in self.contenu]
        self.h = sum(self.hauteurs) + 2 * self.my
        return dispo, self.h

    def draw(self):
        c = self.canv
        c.setStrokeColor(FILET)
        c.setLineWidth(0.75)
        c.roundRect(0, 0, self.l, self.h, 10.5, stroke=1, fill=0)
        y = self.h - self.my
        for e, h in zip(self.contenu, self.hauteurs):
            y -= h
            e.drawOn(c, self.mx, y)


class Titre(Flowable):
    """Surtitre, titre « Attestation » et filet d'accent."""

    def __init__(self, accent):
        super().__init__()
        self.accent = accent

    def wrap(self, dispo, _):
        return dispo, 76

    def draw(self):
        c = self.canv
        for t, police, taille, couleur, approche, y in (
                ("EXPERTISE COMPTABLE", "Inter-SemiBold", 8, self.accent, 2.4, 67),
                ("Attestation", "Fraunces-SemiBold", 38, ENCRE, -0.76, 23)):
            o = c.beginText(0, y)
            o.setFont(police, taille)
            o.setFillColor(couleur)
            o.setCharSpace(approche)
            o.textLine(t)
            c.drawText(o)
        c.setFillColor(self.accent)
        c.roundRect(0, 0, 17 * mm, 2.25, 1.1, stroke=0, fill=1)


def style(police, taille, interligne, couleur, **k):
    return ParagraphStyle("s", fontName=police, fontSize=taille, leading=taille * interligne, textColor=couleur, **k)


def libelle(t):
    return Espace(t.upper(), "Inter-SemiBold", 7, GRIS_CLAIR, 0.16)


def intitule(t, accent):
    return Espace(typo(t).upper(), "Inter-SemiBold", 8, accent, 0.14, pastille=accent)


def fiche_beneficiaire(benef, accent):
    val = style("Inter-Medium", 10.5, 1.4, HexColor("#15181f"))
    contenu = [intitule("Bénéficiaire / Client", accent), Spacer(0, 3 * mm), libelle("Dénomination / Nom"),
               Spacer(0, 1.5 * mm), Paragraph(riche(benef["nom"]), val)]
    cases = [(t, benef.get(c)) for t, c in (("SIREN / SIRET", "siren"), ("Adresse", "adresse")) if benef.get(c)]
    if cases:
        ligne = [[libelle(t), Spacer(0, 1.5 * mm), Paragraph(riche(v), val)] for t, v in cases]
        table = Table([ligne], colWidths=[(LARGEUR - 10.6 * mm) / len(ligne)] * len(ligne))
        table.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 6 * mm),
                                   ("TOPPADDING", (0, 0), (-1, -1), 4 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        contenu.append(table)
    return Carte(contenu)


def lignes_valeurs(sec, accent):
    gauche, droite = style("Inter", 10.5, 1.3, TEXTE), style("Inter-SemiBold", 10.5, 1.3, accent, alignment=TA_RIGHT)
    donnees = [[Paragraph(riche(l.get("libelle", "")), gauche), Paragraph(riche(l["valeur"]), droite)] for l in sec["lignes"]]
    plus_large = max(pdfmetrics.stringWidth(typo(l["valeur"]), "Inter-SemiBold", 10.5) for l in sec["lignes"])
    droite_l = min(max(plus_large + 10 * mm + 2, 40 * mm), LARGEUR * 0.6)
    t = Table(donnees, colWidths=[LARGEUR - droite_l, droite_l])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.75, FILET), ("ROUNDEDCORNERS", [9, 9, 9, 9]),
                           ("ROWBACKGROUNDS", (0, 0), (-1, -1), [white, FOND_PAIR]), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 5 * mm), ("RIGHTPADDING", (0, 0), (-1, -1), 5 * mm),
                           ("TOPPADDING", (0, 0), (-1, -1), 2.7 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2 * mm)]))
    return t


def tableau(sec, accent):
    """Colonnes au plus juste de leur contenu, étirées sur la largeur. Dernière colonne à droite."""
    entetes, lignes, n = sec["entetes"], sec["lignes"], len(sec["entetes"])
    fin = n - 1 if n > 1 else -1
    voulu = [max([pdfmetrics.stringWidth(typo(entetes[j]).upper(), "Inter-SemiBold", 8) * 1.12]
                 + [pdfmetrics.stringWidth(typo(l[j]), "Inter-SemiBold", 10) for l in lignes]) + 9 * mm for j in range(n)]
    larg = [v * LARGEUR / sum(voulu) for v in voulu]
    normal, fort = style("Inter", 10, 1.3, CORPS), style("Inter-SemiBold", 10, 1.3, accent, alignment=TA_RIGHT)
    donnees = [[Espace(typo(h).upper(), "Inter-SemiBold", 8, white, 0.06, aligne="d" if j == fin else "g")
                for j, h in enumerate(entetes)]]
    donnees += [[Paragraph(riche(v), fort if j == fin else normal) for j, v in enumerate(l)] for l in lignes]
    t = Table(donnees, colWidths=larg, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), accent), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, FOND_PAIR]),
                           ("LINEBELOW", (0, 1), (-1, -1), 0.75, HexColor("#edeff3")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 4 * mm), ("RIGHTPADDING", (0, 0), (-1, -1), 4 * mm),
                           ("TOPPADDING", (0, 0), (-1, 0), 3 * mm), ("BOTTOMPADDING", (0, 0), (-1, 0), 3 * mm),
                           ("TOPPADDING", (0, 1), (-1, -1), 2.4 * mm), ("BOTTOMPADDING", (0, 1), (-1, -1), 2.9 * mm)]))
    return t


def bloc(titre, contenu, accent, insecable=True):
    """Intitulé solidaire de son contenu ; un long tableau peut passer sur deux pages."""
    tete = [Spacer(0, 6.4 * mm), intitule(titre, accent), Spacer(0, (2.6 if isinstance(contenu, Table) else 3.6) * mm)] if titre else [Spacer(0, 4 * mm)]
    return [KeepTogether(tete + [contenu])] if insecable else [CondPageBreak(45 * mm), *tete, contenu]


def signature(cfg, cab):
    val = style("Inter-Medium", 10.5, 1.4, HexColor("#15181f"))
    lieu = [libelle("Fait à"), Spacer(0, 1.5 * mm), Paragraph(riche(cfg.get("fait_a") or cab["ville"]), val)]
    quand = [libelle("Le"), Spacer(0, 1.5 * mm), Paragraph(riche(fmt_date_fr(cfg.get("fait_le"))), val)]
    droite = [libelle("Signature et cachet"), Spacer(0, 1.5 * mm)]
    image = ASSETS / "signature.png"
    if image.exists():
        from reportlab.platypus import Image
        l, h = ImageReader(str(image)).getSize()
        ech = min(60 * mm / l, 21 * mm / h)
        img = Image(str(image), l * ech, h * ech)
        img.hAlign = "CENTER"
        droite += [img, Spacer(0, max(0, 21 * mm - h * ech))]
    else:
        droite.append(Spacer(0, 21 * mm))
    droite += [Paragraph(riche(cab["signataire"]), style("Inter-SemiBold", 9.5, 1.3, ENCRE, alignment=TA_CENTER)),
               Paragraph(riche(f"{cab['qualite_signataire']} — {cab['nom']}"), style("Inter", 8.5, 1.3, GRIS, alignment=TA_CENTER))]
    t = Table([[lieu, quand, droite]], colWidths=[36 * mm, LARGEUR - 102 * mm, 66 * mm])
    t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                           ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


# ── Document ────────────────────────────────────────────────────────────

def pied(cab):
    def dessine(c, _doc):
        c.saveState()
        c.setFillColor(HexColor("#f6f7f9"))
        c.rect(0, 0, A4[0], PIED - 2 * mm, stroke=0, fill=1)
        p = Paragraph("<br/>".join(riche(t.format(**cab)) for t in LEGAL),
                      style("Inter", 7, 1.7, HexColor("#8a919e"), alignment=TA_CENTER))
        _, h = p.wrap(LARGEUR, PIED)
        p.drawOn(c, MARGE, (PIED - 2 * mm - h) / 2 + 1 * mm)
        c.restoreState()
    return dessine


def construire(cfg, cab, sortie):
    for police in ("Inter-Regular", "Inter-Medium", "Inter-SemiBold", "Fraunces-SemiBold"):
        pdfmetrics.registerFont(TTFont(police.replace("-Regular", ""), str(ASSETS / "fonts" / f"{police}.ttf")))
    pdfmetrics.registerFontFamily("Inter", normal="Inter", bold="Inter-SemiBold", italic="Inter", boldItalic="Inter-SemiBold")
    accent = HexColor(cab["accent"])
    corps = style("Inter", 10.5, 1.85, CORPS)
    encre = "#13161d"
    intro = (f"Je soussigné(e), <font name='Inter-SemiBold' color='{encre}'>{riche(cab['signataire'])}</font>, agissant en "
             "qualité d'expert-comptable inscrit(e) au Tableau de l'Ordre des Experts-Comptables sous le "
             f"n°\u00a0<font name='Inter-SemiBold' color='{encre}'>{riche(cab['numero_ordre'])}</font>, atteste que\u00a0:")
    suite = [Entete(cab), Spacer(0, 5 * mm), Titre(accent), Spacer(0, 6.6 * mm), Paragraph(intro, style("Inter", 10.5, 1.8, TEXTE)),
             Spacer(0, 4.5 * mm), fiche_beneficiaire(cfg["beneficiaire"], accent)]
    suite += bloc("Objet de l'attestation", Paragraph(riche(cfg["objet"]), corps), accent)
    for sec in cfg.get("sections") or []:
        genre = sec.get("type", "text")
        if genre == "text":
            contenu = Paragraph(riche(sec["contenu"]), corps)
        else:
            contenu = lignes_valeurs(sec, accent) if genre == "rows" else tableau(sec, accent)
        suite += bloc(sec.get("titre"), contenu, accent, insecable=len(sec.get("lignes") or []) <= 12)
    suite.append(KeepTogether([Spacer(0, 4.5 * mm), Paragraph(riche(cfg.get("mention_finale") or MENTION_FINALE_DEFAUT),
                                                              style("Inter", 9, 1.8, GRIS)),
                               Spacer(0, 5 * mm), signature(cfg, cab)]))
    doc = BaseDocTemplate(str(sortie), pagesize=A4, title=f"Attestation – {cfg['beneficiaire']['nom']}", author=cab["nom"])
    cadre = Frame(MARGE, PIED, LARGEUR, A4[1] - PIED - 13 * mm, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    doc.addPageTemplates(PageTemplate(id="page", frames=[cadre], onPage=pied(cab)))
    doc.build(suite)
    return doc.page


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config", help="fichier JSON de l'attestation")
    ap.add_argument("sortie", help="PDF à produire")
    a = ap.parse_args()
    try:
        cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
        verifier(cfg)
        cab = lire_cabinet(cfg)
        pages = construire(cfg, cab, Path(a.sortie))
    except (OSError, ValueError, DonneeInvalide) as ex:
        sys.exit(f"ERREUR, aucun PDF produit : {ex}")
    print(f"PDF généré : {a.sortie} ({pages} page{'s' if pages > 1 else ''})")
    if "VOTRE CABINET" in cab["nom"] or cab["siret"].startswith("000 000"):
        print("ATTENTION : coordonnées d'exemple. Compléter assets/cabinet.json avant de remettre ce document.")
    if not (ASSETS / "signature.png").exists():
        print("Sans image de signature : à signer après impression ou en signature électronique.")


if __name__ == "__main__":
    main()
