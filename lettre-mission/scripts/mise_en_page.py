"""
Mise en page du PDF : polices, styles et blocs graphiques de la lettre de mission.

Usage :
    python3 mise_en_page.py essai.pdf [--cabinet cabinet.json]     page d'essai : logo, couleur, signature

Utilisé aussi par genere_lettre.py. Aucun texte du contrat ici : voir textes.py.
"""
import argparse
import json
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor, white
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Flowable, Frame, Image, KeepTogether, PageBreak,
                                PageTemplate, Paragraph, Spacer, Table, TableStyle)

ASSETS = Path(__file__).resolve().parent.parent / "assets"
MARGE = 18 * mm
LARGEUR = A4[0] - 2 * MARGE
PIED = 19 * mm

ENCRE, CORPS, GRIS = HexColor("#13161d"), HexColor("#2a3344"), HexColor("#6f7786")
GRIS_CLAIR, FILET, FOND = HexColor("#858d9b"), HexColor("#e2e5eb"), HexColor("#faf7f8")


def polices():
    for p in ("Inter-Regular", "Inter-Medium", "Inter-SemiBold", "Fraunces-SemiBold"):
        pdfmetrics.registerFont(TTFont(p.replace("-Regular", ""), str(ASSETS / "fonts" / f"{p}.ttf")))
    pdfmetrics.registerFontFamily("Inter", normal="Inter", bold="Inter-SemiBold", italic="Inter", boldItalic="Inter-SemiBold")


def typo(s):
    """Espaces insécables : ponctuation double, milliers, symboles et références d'articles."""
    s = "" if s is None else str(s).replace("\u202f", "\u00a0")
    s = re.sub(r"\s+([;:!?%€»])", "\u00a0\\1", s)
    s = re.sub(r"(«|n°|\bL\.|\bD\.|\barticle|\barticles)\s+", "\\1\u00a0", s)
    return re.sub(r"(?<=\d)[ \u00a0](?=\d{3}(?!\d))", "\u00a0", s)


def riche(s):
    """Texte sûr pour un Paragraph ; **gras** est le seul balisage reconnu."""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(typo(s))).replace("\n", "<br/>")


def style(police="Inter", taille=9.5, interligne=1.55, couleur=CORPS, **k):
    return ParagraphStyle("s", fontName=police, fontSize=taille, leading=taille * interligne, textColor=couleur, **k)


class Espace(Flowable):
    """Petit intitulé en capitales espacées, coupé entre les mots s'il dépasse."""

    def __init__(self, texte, taille=7, couleur=GRIS_CLAIR, approche=0.14, aligne="g"):
        super().__init__()
        self.t, self.taille, self.couleur, self.aligne = typo(texte).upper(), taille, couleur, aligne
        self.approche = approche * taille

    def large(self, s):
        return pdfmetrics.stringWidth(s, "Inter-SemiBold", self.taille) + self.approche * max(0, len(s) - 1)

    def wrap(self, dispo, _):
        self.dispo, self.lignes = dispo, [""]
        for mot in self.t.split(" "):
            essai = f"{self.lignes[-1]} {mot}".strip()
            if self.lignes[-1] and self.large(essai) > dispo:
                self.lignes.append(mot)
            else:
                self.lignes[-1] = essai
        self.pas = self.taille * 1.3
        return dispo, self.pas * len(self.lignes)

    def draw(self):
        for i, ligne in enumerate(self.lignes):
            reste = self.dispo - self.large(ligne)
            t = self.canv.beginText({"g": 0, "d": reste, "c": reste / 2}[self.aligne],
                                    self.pas * (len(self.lignes) - i - 1) + self.taille * 0.28)
            t.setFont("Inter-SemiBold", self.taille)
            t.setFillColor(self.couleur)
            t.setCharSpace(self.approche)
            t.textLine(ligne)
            t.setCharSpace(0)
            self.canv.drawText(t)


class Entete(Flowable):
    """Logo ou nom du cabinet à gauche, coordonnées à droite."""

    def __init__(self, cab):
        super().__init__()
        self.cab = cab

    def wrap(self, dispo, _):
        self.dispo = dispo
        return dispo, 62

    def draw(self):
        c, cab, y = self.canv, self.cab, 52
        c.setFillColor(GRIS)
        c.setFont("Inter", 8)
        for t in (cab["adresse"], cab["cp_ville"], cab["tel"], cab["email"], f"SIRET {cab['siret']}"):
            c.drawRightString(self.dispo, y, typo(t))
            y -= 12
        logo = ASSETS / "logo.png"
        if logo.exists():
            img = ImageReader(str(logo))
            l, h = img.getSize()
            ech = min(15 * mm / h, self.dispo * 0.5 / l)
            c.drawImage(img, 0, 31 - h * ech / 2, l * ech, h * ech, mask="auto")
        else:
            c.setFillColor(HexColor(cab["accent"]))
            c.setFont("Inter-SemiBold", 15)
            c.drawString(0, 26, cab["nom"])


class Titre(Flowable):
    def __init__(self, surtitre, titre, accent):
        super().__init__()
        self.surtitre, self.titre, self.accent = surtitre, titre, accent

    def wrap(self, dispo, _):
        self.dispo = dispo
        return dispo, 66

    def draw(self):
        s = Espace(self.surtitre, 7.5, self.accent, 0.2)
        s.wrap(self.dispo, 20)
        s.drawOn(self.canv, 0, 56)
        o = self.canv.beginText(0, 19)
        o.setFont("Fraunces-SemiBold", 32)
        o.setFillColor(ENCRE)
        o.setCharSpace(-0.5)
        o.textLine(self.titre)
        self.canv.drawText(o)
        self.canv.setFillColor(self.accent)
        self.canv.roundRect(0, 0, 17 * mm, 2.25, 1.1, stroke=0, fill=1)


class Point(Flowable):
    """Pastille centrée (tableau de répartition)."""

    def __init__(self, couleur):
        super().__init__()
        self.couleur = couleur

    def wrap(self, dispo, _):
        self.dispo = dispo
        return dispo, 10

    def draw(self):
        self.canv.setFillColor(self.couleur)
        self.canv.circle(self.dispo / 2, 4.6, 2.9, stroke=0, fill=1)


class Ancre(Flowable):
    """Repère invisible pour l'outil de signature électronique."""

    def __init__(self, texte):
        super().__init__()
        self.t = texte

    def wrap(self, dispo, _):
        return dispo, 2

    def draw(self):
        self.canv.setFillColor(white)
        self.canv.setFont("Inter", 2)
        self.canv.drawString(0, 0, self.t)


# ── Blocs ───────────────────────────────────────────────────────────────

def cases(paires, colonnes, police="Inter-Medium", taille=9.5, contour=True):
    """Grille « intitulé au-dessus, valeur en dessous »."""
    cel = [[Espace(t), Spacer(0, 1 * mm), Paragraph(riche(v), style(police, taille, 1.35, ENCRE))] for t, v in paires]
    cel += [""] * (-len(cel) % colonnes)
    t = Table([cel[i:i + colonnes] for i in range(0, len(cel), colonnes)], colWidths=[LARGEUR / colonnes] * colonnes)
    regles = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 4.5 * mm),
              ("RIGHTPADDING", (0, 0), (-1, -1), 3 * mm), ("TOPPADDING", (0, 0), (-1, -1), 2.8 * mm),
              ("BOTTOMPADDING", (0, 0), (-1, -1), 3 * mm)]
    if contour:
        regles += [("BOX", (0, 0), (-1, -1), 0.75, FILET), ("ROUNDEDCORNERS", [8, 8, 8, 8])]
    t.setStyle(TableStyle(regles))
    return t


def titre_article(t, accent):
    return Paragraph(riche(t), style("Inter-SemiBold", 11.5, 1.3, accent))


def article(titre, blocs, accent, compact=False):
    """Titre solidaire du premier bloc. Un bloc est un texte, une liste de puces ou un élément graphique."""
    st = style(taille=8.4, interligne=1.48) if compact else style()
    tete = Paragraph(riche(titre), style("Inter-SemiBold", 9, 1.3, accent)) if compact else titre_article(titre, accent)
    espace = 1.3 * mm if compact else 2 * mm
    suite = []
    for b in blocs:
        if isinstance(b, str):
            suite.append([Paragraph(riche(b), st), Spacer(0, espace)])
        elif isinstance(b, list):
            puce = ParagraphStyle("p", parent=st, leftIndent=5 * mm, bulletIndent=0.6 * mm, spaceAfter=0.5 * mm,
                                  bulletFontName="Inter", bulletFontSize=st.fontSize)
            suite.append([Paragraph(riche(x), puce, bulletText="–") for x in b] + [Spacer(0, espace)])
        else:
            suite.append([b, Spacer(0, espace)])
    avant = Spacer(0, (2.6 if compact else 4.6) * mm)
    return [KeepTogether([avant, tete, Spacer(0, 1.4 * mm)] + suite[0])] + [e for s in suite[1:] for e in s]


def tableau(entetes, lignes, largeurs, accent):
    """Tableau de textes, dernière colonne alignée à droite."""
    n, st = len(entetes), style(taille=9, interligne=1.38)
    droite = style("Inter-SemiBold", 9, 1.38, accent, alignment=TA_RIGHT)
    donnees = [[Espace(h, 7, white, 0.06, "d" if j == n - 1 else "g") for j, h in enumerate(entetes)]]
    donnees += [[Paragraph(riche(v), droite if j == n - 1 else st) for j, v in enumerate(l)] for l in lignes]
    t = Table(donnees, colWidths=[x * LARGEUR for x in largeurs], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), accent), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, FOND]),
        ("LINEBELOW", (0, 1), (-1, -1), 0.6, FILET), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3.4 * mm), ("RIGHTPADDING", (0, 0), (-1, -1), 3.4 * mm),
        ("TOPPADDING", (0, 0), (-1, 0), 2.1 * mm), ("BOTTOMPADDING", (0, 0), (-1, 0), 2.1 * mm),
        ("TOPPADDING", (0, 1), (-1, -1), 1.4 * mm), ("BOTTOMPADDING", (0, 1), (-1, -1), 1.9 * mm)]))
    return t


def tableau_repartition(sections, accent):
    st = style(taille=8.4, interligne=1.3)
    donnees = [[Espace("Travaux", 7, white, 0.06), Espace("Cabinet", 7, white, 0.06, "c"), Espace("Client", 7, white, 0.06, "c")]]
    regles = [("BACKGROUND", (0, 0), (-1, 0), accent), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
              ("LINEBELOW", (0, 1), (-1, -1), 0.6, FILET), ("LEFTPADDING", (0, 0), (0, -1), 3.4 * mm),
              ("TOPPADDING", (0, 0), (-1, -1), 0.7 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.1 * mm)]
    for titre, lignes in sections:
        n = len(donnees)
        donnees.append([Paragraph(riche(titre), style("Inter-SemiBold", 8.4, 1.3, accent)), "", ""])
        regles += [("SPAN", (0, n), (-1, n)), ("BACKGROUND", (0, n), (-1, n), FOND), ("NOSPLIT", (0, n), (-1, n + 1))]
        donnees += [[Paragraph(riche(t), st), Point(accent) if q in ("cabinet", "les deux") else "",
                     Point(accent) if q in ("client", "les deux") else ""] for t, q in lignes]
    t = Table(donnees, colWidths=[LARGEUR - 44 * mm, 22 * mm, 22 * mm], repeatRows=1)
    t.setStyle(TableStyle(regles))
    return t


def signatures(cab, client, qualite, lieu, date_lettre):
    nom, note = style("Inter-SemiBold", 9.5, 1.35, ENCRE), style("Inter", 8.4, 1.4, GRIS)
    gauche = [Espace("Pour le cabinet"), Spacer(0, 1 * mm), Paragraph(riche(cab["signataire"]), nom),
              Paragraph(riche(f"Expert-comptable, {cab['nom']}"), note),
              Paragraph(riche(f"Fait à {lieu}, le {date_lettre}"), note), Spacer(0, 2 * mm)]
    image = ASSETS / "signature.png"
    if image.exists():
        l, h = ImageReader(str(image)).getSize()
        ech = min(55 * mm / l, 20 * mm / h)
        img = Image(str(image), l * ech, h * ech)
        img.hAlign = "LEFT"
        gauche.append(img)
    else:
        gauche.append(Spacer(0, 20 * mm))
    droite = [Espace("Pour le client"), Spacer(0, 1 * mm), Paragraph(riche(client), nom), Paragraph(riche(qualite), note),
              Paragraph(riche("Date, mention « Bon pour accord » et signature :"), note), Spacer(0, 2 * mm)]
    if cab.get("ancre_signature"):
        droite.append(Ancre(cab["ancre_signature"]))
    droite.append(Spacer(0, 20 * mm))
    t = Table([[gauche, droite]], colWidths=[LARGEUR / 2] * 2)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOX", (0, 0), (-1, -1), 0.75, FILET),
                           ("ROUNDEDCORNERS", [8, 8, 8, 8]), ("LINEAFTER", (0, 0), (0, 0), 0.75, FILET),
                           ("LEFTPADDING", (0, 0), (-1, -1), 4.5 * mm), ("TOPPADDING", (0, 0), (-1, -1), 3.4 * mm),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 2 * mm)]))
    return t


def ecrire(faire_suite, cab, titre, sortie):
    """Deux passages : le premier compte les pages, le second les numérote."""
    pages = 0
    for _ in range(2):
        def pied(c, doc, total=pages):
            c.saveState()
            c.setFillColor(HexColor("#f6f7f9"))
            c.rect(0, 0, A4[0], PIED - 5 * mm, stroke=0, fill=1)
            p = Paragraph(riche(f"{cab['nom']}, {cab['forme']}, SIRET {cab['siret']}. {cab['ordre']}."),
                          style("Inter", 6.8, 1.5, GRIS))
            _, h = p.wrap(LARGEUR - 25 * mm, PIED)
            p.drawOn(c, MARGE, (PIED - 5 * mm - h) / 2)
            c.setFont("Inter-Medium", 7.5)
            c.setFillColor(GRIS)
            c.drawRightString(A4[0] - MARGE, (PIED - 5 * mm) / 2 - 2.6, f"Page {doc.page} / {total}")
            c.restoreState()

        doc = BaseDocTemplate(str(sortie), pagesize=A4, title=titre, author=cab["nom"])
        cadre = Frame(MARGE, PIED, LARGEUR, A4[1] - PIED - 14 * mm, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
        doc.addPageTemplates(PageTemplate(id="page", frames=[cadre], onPage=pied))
        doc.build(faire_suite())
        pages = doc.page
    return pages


def essai(cab, sortie):
    """Une page avec chaque élément réglable, pour valider l'apparence avant la première lettre."""
    polices()
    accent = HexColor(cab["accent"])
    lignes = [["Assureur", cab["assureur"]], ["Préavis", f"{cab.get('preavis_mois', 3)} mois"],
              ["TVA des honoraires", f"{cab.get('taux_tva', 20)} %"]]
    for cle, nom in (("plafond_responsabilite", "Plafond de responsabilité (euros)"), ("prescription_ans", "Prescription (années)"),
                     ("indemnite_rupture_pourcent", "Indemnité de rupture (%)"), ("indice_revision", "Indice de révision"), ("tribunal", "Tribunal")):
        lignes.append([nom, cab.get(cle) or "Clause non écrite"])
    return ecrire(lambda: [Entete(cab), Spacer(0, 5 * mm), Titre("Page d'essai", "Réglages du cabinet", accent), Spacer(0, 6 * mm),
                           tableau(["Réglage", "Valeur"], lignes, [0.45, 0.55], accent), Spacer(0, 8 * mm),
                           signatures(cab, "Client d'essai", "Représentant", cab["ville"], "jour de la lettre")],
                  cab, "Page d'essai", sortie)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sortie")
    ap.add_argument("--cabinet", default=str(ASSETS / "cabinet.json"))
    args = ap.parse_args()
    try:
        essai(json.loads(Path(args.cabinet).read_text(encoding="utf-8")), args.sortie)
    except KeyError as ex:
        sys.exit(f"REFUS, aucun fichier produit : réglage {ex} absent de {args.cabinet}.")
    except (OSError, ValueError, TypeError, AttributeError) as ex:
        sys.exit(f"REFUS, aucun fichier produit : {args.cabinet} ({ex}).")
    for nom in ("logo.png", "signature.png"):
        print(f"{nom} : {'trouvé' if (ASSETS / nom).exists() else 'absent'}")
    print(f"Page d'essai créée : {args.sortie}")
