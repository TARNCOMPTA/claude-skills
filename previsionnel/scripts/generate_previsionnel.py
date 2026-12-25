#!/usr/bin/env python3
"""Produit le dossier prévisionnel PDF à partir du fichier d'hypothèses.

Usage :
    python generate_previsionnel.py <hypotheses.json> <sortie.pdf>

Les calculs et les contrôles sont dans calculs.py. Si une hypothèse est refusée ou si un
contrôle échoue, aucun PDF n'est écrit. Mêmes hypothèses, même PDF.

Personnalisez le bloc CABINET ci-dessous, ou le bloc « cabinet » des hypothèses. Votre
logo se dépose dans assets/logo.png ; sans lui, le nom du cabinet est écrit en toutes
lettres. Bibliothèque nécessaire : reportlab.
"""
import argparse
import os
import sys
import unicodedata
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Line, PolyLine, Circle, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Flowable, Frame, KeepTogether, NextPageTemplate, PageBreak,
                                PageTemplate, Paragraph, Spacer, Table, TableStyle)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from calculs import HypothesesInvalides, charger, fmt, lancer, pct, rapport  # noqa: E402

# Remplacez ces valeurs d'exemple par les coordonnées de VOTRE cabinet.
CABINET = {
    "nom": "VOTRE CABINET",
    "adresse": "0 rue de l'Exemple",
    "ville": "00000 VOTRE VILLE",
    "telephone": "00 00 00 00 00",
    "email": "contact@votre-cabinet.fr",
    "site": "www.votre-cabinet.fr",
}
LOGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "logo.png")

BLEU, TURQUOISE, CLAIR = colors.HexColor("#1E3FCC"), colors.HexColor("#5BC5C5"), colors.HexColor("#E8F0FE")
ENCRE, GRIS, FILET = colors.HexColor("#14213D"), colors.HexColor("#5A6478"), colors.HexColor("#D9DEE8")
# Séries des graphiques : contraste et lisibilité pour les daltoniens vérifiés
SERIES = [BLEU, colors.HexColor("#0F9B9B"), colors.HexColor("#D9730D")]

L, H = A4
MARGE = 42
UTILE = L - 2 * MARGE
TYPES = {"creation": "Création d'entreprise", "reprise": "Reprise d'entreprise", "financement": "Demande de financement", "continuation": "Plan de continuation"}


def propre(texte):
    """Les polices standard du PDF ne couvrent que l'alphabet occidental."""
    out = []
    for c in str(texte).replace("\u202f", "\u00a0").replace("\u2212", "-"):
        try:
            c.encode("cp1252")
        except UnicodeEncodeError:
            c = unicodedata.normalize("NFKD", c).encode("cp1252", "ignore").decode("cp1252") or "?"
        out.append(c)
    return "".join(out)


def style(nom, **k):
    base = dict(fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=ENCRE)
    base.update(k)
    return ParagraphStyle(nom, **base)


TEXTE = style("texte", alignment=TA_JUSTIFY, spaceAfter=8)
NOTE = style("note", fontSize=8, leading=11, textColor=GRIS, spaceBefore=4, spaceAfter=8)
TITRE = style("titre", fontName="Helvetica-Bold", fontSize=14, leading=18, textColor=BLEU, spaceAfter=8)
SOUS = style("sous", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=BLEU, spaceBefore=8, spaceAfter=5)


def P(texte, s=TEXTE):
    return Paragraph(escape(propre(texte)), s)


def tronque(texte, police, corps, largeur):
    texte = propre(texte)
    if stringWidth(texte, police, corps) <= largeur:
        return texte
    while texte and stringWidth(texte + "…", police, corps) > largeur:
        texte = texte[:-1]
    return texte.rstrip() + "…"


class Titre(Flowable):
    """Titre de section numéroté : note la page où il tombe, pour le sommaire."""

    def __init__(self, dossier, texte):
        super().__init__()
        self.d, self.texte = dossier, texte
        dossier.sections.append(texte)
        self.n = len(dossier.sections)
        self.p = P(f"{self.n}. {texte.upper()}", TITRE)
        self.spaceBefore = 24  # sans effet en haut de page

    def wrap(self, w, h):
        _, haut = self.p.wrap(w, h)
        return w, haut + 8

    def draw(self):
        self.d.pages[self.n] = self.canv.getPageNumber()
        cle = f"s{self.n}"
        self.canv.bookmarkPage(cle)
        self.canv.addOutlineEntry(propre(self.texte), cle, 0)
        self.p.drawOn(self.canv, 0, 8)


# ── Tableaux ─────────────────────────────────────────────────────

def cellule(v):
    if v is None:
        return "-"
    return v if isinstance(v, str) else fmt(v)


def tableau(entetes, lignes, largeurs, corps=8.5, serre=False):
    """`lignes` : (genre, [cellules]). Genres : '', 'total', 'titre', 'detail'."""
    ts = [("FONT", (0, 0), (-1, -1), "Helvetica", corps), ("TEXTCOLOR", (0, 0), (-1, -1), ENCRE),
          ("BACKGROUND", (0, 0), (-1, 0), TURQUOISE), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", corps),
          ("ALIGN", (1, 0), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
          ("LINEBELOW", (0, 0), (-1, -1), 0.3, FILET), ("TOPPADDING", (0, 0), (-1, -1), 2.2 if serre else 3.6),
          ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6 if serre else 4), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    donnees = [[tronque(e, "Helvetica-Bold", corps, w - 8) for e, w in zip(entetes, largeurs)]]
    for i, (genre, cells) in enumerate(lignes, 1):
        gras = genre in ("total", "titre")
        police = "Helvetica-Bold" if gras else "Helvetica-Oblique" if genre == "detail" else "Helvetica"
        premiere = tronque(cells[0], police, corps, largeurs[0] - (18 if genre == "detail" else 8))
        donnees.append([premiere] + [propre(cellule(c)) for c in cells[1:]])
        if genre == "total":
            ts += [("BACKGROUND", (0, i), (-1, i), CLAIR), ("FONT", (0, i), (-1, i), police, corps)]
        elif genre == "titre":
            ts += [("FONT", (0, i), (-1, i), police, corps), ("TEXTCOLOR", (0, i), (-1, i), BLEU)]
        elif genre == "detail":
            ts += [("FONT", (0, i), (-1, i), police, corps), ("TEXTCOLOR", (0, i), (-1, i), GRIS), ("LEFTPADDING", (0, i), (0, i), 14)]
    t = Table(donnees, colWidths=largeurs, repeatRows=1, hAlign="LEFT")
    t.setStyle(TableStyle(ts))
    return t


def annuel(r, lignes, entete="En euros", premieres=()):
    """Tableau à une colonne par exercice, avec d'éventuelles colonnes avant."""
    n = r["n"]
    col = min(82, (UTILE - 170 - 52 * len(premieres)) / n)
    largeurs = [UTILE - col * n - 52 * len(premieres)] + [52] * len(premieres) + [col] * n
    return tableau([entete, *premieres, *r["exercices"]], lignes, largeurs)


def utiles(lignes):
    """Retire les lignes de détail entièrement nulles."""
    return [(g, c) for g, c in lignes if g in ("total", "titre") or any(x for x in c[1:] if not isinstance(x, str))]


# ── Graphiques ───────────────────────────────────────────────────

def graduations(mini, maxi):
    ecart = max(maxi - mini, 1)
    pas = 10 ** (len(str(int(ecart))) - 1)
    for k in (0.2, 0.25, 0.5, 1, 2):
        if ecart / (pas * k) <= 6:
            pas *= k
            break
    bas, haut = -(-mini // pas) * pas if mini >= 0 else (mini // pas) * pas, -(-maxi // pas) * pas
    return [bas + i * pas for i in range(int(round((haut - bas) / pas)) + 1)]


def cadre(larg, haut, ticks, y, gauche):
    d = Drawing(larg, haut)
    for t in ticks:
        d.add(Line(gauche, y(t), larg, y(t), strokeColor=GRIS if t == 0 else FILET, strokeWidth=0.8 if t == 0 else 0.5))
        d.add(String(gauche - 5, y(t) - 2.5, propre(fmt(t)), fontName="Helvetica", fontSize=7, fillColor=GRIS, textAnchor="end"))
    return d


def legende(d, noms, haut, x):
    for nom, c in zip(noms, SERIES):
        d.add(Rect(x, haut - 9, 8, 8, fillColor=c, strokeColor=None))
        d.add(String(x + 12, haut - 8, propre(nom), fontName="Helvetica", fontSize=8, fillColor=ENCRE))
        x += 28 + stringWidth(propre(nom), "Helvetica", 8)


def barres(categories, series, haut=170):
    """Barres groupées, une valeur au bout de chacune. `series` : [(nom, valeurs)], 3 au plus."""
    valeurs = [v for _, s in series for v in s]
    ticks = graduations(min(0, *valeurs), max(0, *valeurs))
    gauche, bas, sommet = 52, 18, haut - (30 if len(series) > 1 else 14)
    y = lambda v: bas + (v - ticks[0]) / (ticks[-1] - ticks[0] or 1) * (sommet - bas)
    d = cadre(UTILE, haut, ticks, y, gauche)
    if len(series) > 1:
        legende(d, [n for n, _ in series], haut, gauche)
    bande = (UTILE - gauche) / len(categories)
    ecart = min(bande / len(series) * 0.92, 60)
    for i, cat in enumerate(categories):
        centre = gauche + bande * (i + 0.5)
        d.add(String(centre, 4, propre(cat), fontName="Helvetica", fontSize=8, fillColor=ENCRE, textAnchor="middle"))
        for j, (_, s) in enumerate(series):
            x = centre + (j - (len(series) - 1) / 2) * ecart
            y0, y1 = sorted((y(0), y(s[i])))
            d.add(Rect(x - 11, y0, 22, max(y1 - y0, 0.6), fillColor=SERIES[j], strokeColor=None))
            d.add(String(x, y1 + 3 if s[i] >= 0 else y0 - 9, propre(fmt(s[i])), fontName="Helvetica", fontSize=7, fillColor=ENCRE, textAnchor="middle"))
    return d


def courbe(mois, valeurs, haut=175):
    """Une seule série : point le plus bas et dernier point annotés."""
    ticks = graduations(min(0, *valeurs), max(0, *valeurs))
    gauche, bas, sommet = 52, 20, haut - 14
    y = lambda v: bas + (v - ticks[0]) / (ticks[-1] - ticks[0] or 1) * (sommet - bas)
    droite = UTILE - 34
    x = lambda i: gauche + 6 + (droite - gauche - 6) * i / max(1, len(valeurs) - 1)
    d = cadre(UTILE, haut, ticks, y, gauche)
    pas = max(1, len(mois) // 12)
    for i in range(0, len(mois), pas):
        d.add(String(x(i), 5, propre(mois[i]), fontName="Helvetica", fontSize=6.5, fillColor=GRIS, textAnchor="middle"))
    d.add(PolyLine([c for i, v in enumerate(valeurs) for c in (x(i), y(v))], strokeColor=BLEU, strokeWidth=2, strokeLineJoin=1, strokeLineCap=1))
    creux = valeurs.index(min(valeurs))
    for i in {creux, len(valeurs) - 1}:
        d.add(Circle(x(i), y(valeurs[i]), 4, fillColor=BLEU, strokeColor=colors.white, strokeWidth=1.5))
        dessous = i == creux and y(valeurs[i]) - 14 > bas
        ancre = "start" if x(i) < gauche + 40 else "middle"
        d.add(String(x(i), y(valeurs[i]) + (-13 if dessous else 8), propre(fmt(valeurs[i])), fontName="Helvetica-Bold", fontSize=8, fillColor=ENCRE, textAnchor=ancre))
    return d


# ── Dossier ──────────────────────────────────────────────────────

class Dossier:
    def __init__(self, r, chemin):
        self.r, self.chemin = r, chemin
        self.cabinet = {**CABINET, **{k: v for k, v in r["h"]["cabinet"].items() if v}}
        self.pages, self.total, self.sections = {}, 0, []
        debut, n = r["h"]["debut"], r["n"]
        fin_mois = (debut.month - 2) % 12 + 1
        fin_an = debut.year + n - (1 if debut.month == 1 else 0)
        self.periode = f"{debut.month:02d}/{debut.year} à {fin_mois:02d}/{fin_an}"

    # Pages
    def garde(self, c, doc):
        cl, cab = self.r["h"]["client"], self.cabinet
        c.saveState()
        c.setFillColor(BLEU)
        c.rect(0, 0, L, H, stroke=0, fill=1)
        c.setFillColor(TURQUOISE)
        c.rect(MARGE, H - 300, 70, 5, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 34)
        c.drawString(MARGE, H - 230, "DOSSIER")
        c.drawString(MARGE, H - 270, "PRÉVISIONNEL")
        c.setFont("Helvetica", 14)
        c.drawString(MARGE, H - 330, propre(f"{TYPES[self.r['h']['type']]} - Période : {self.periode}"))
        moitie = UTILE / 2 - 12

        def bloc(x, titre, lignes):
            y = 215
            c.setFillColor(TURQUOISE)
            c.setFont("Helvetica-Bold", 9)
            c.drawString(x, y + 20, titre)
            c.setFillColor(colors.white)
            for i, t in enumerate([t for t in lignes if t]):
                police, corps = ("Helvetica-Bold", 14) if i == 0 else ("Helvetica", 10)
                p = Paragraph(escape(propre(t)), style("bloc", fontName=police, fontSize=corps, leading=corps * 1.3, textColor=colors.white))
                _, h = p.wrap(moitie, 200)
                p.drawOn(c, x, y + 10 - h)
                y -= h + 2
        bloc(MARGE, "DOSSIER DE", [cl["nom"], cl["forme"], cl["activite"], cl["dirigeant"], cl["adresse"], cl["siren"] and f"SIREN {cl['siren']}",
                                   cl["naf"] and f"Code NAF {cl['naf']}", cl["telephone"], cl["email"]])
        bloc(MARGE + UTILE / 2 + 12, "ÉTABLI PAR", [cab["nom"], cab["adresse"], cab["ville"], cab["telephone"], cab["email"], cab["site"]])
        if os.path.isfile(LOGO):
            im = ImageReader(LOGO)
            w, h = im.getSize()
            k = min(150 / w, 60 / h)
            c.setFillColor(colors.white)
            c.roundRect(MARGE, H - 60 - h * k - 14, w * k + 20, h * k + 14, 6, stroke=0, fill=1)
            c.drawImage(im, MARGE + 10, H - 60 - h * k - 7, w * k, h * k, mask="auto")
        c.restoreState()

    def dos(self, c, doc):
        cab = self.cabinet
        c.saveState()
        c.setFillColor(BLEU)
        c.rect(0, 0, L, H, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 20)
        c.drawCentredString(L / 2, H / 2 + 40, tronque(cab["nom"], "Helvetica-Bold", 20, UTILE))
        c.setFont("Helvetica", 11)
        for i, t in enumerate(t for t in (cab["adresse"], cab["ville"], cab["telephone"], cab["email"], cab["site"]) if t):
            c.drawCentredString(L / 2, H / 2 + 12 - 17 * i, tronque(t, "Helvetica", 11, UTILE))
        c.restoreState()

    def interieur(self, c, doc):
        larg, haut = c._pagesize
        cl = self.r["h"]["client"]
        c.saveState()
        c.setFillColor(BLEU)
        c.rect(0, haut - 34, larg, 34, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica", 8.5)
        c.drawRightString(larg - MARGE, haut - 21, self.periode)
        c.setFont("Helvetica-Bold", 8.5)
        c.drawString(MARGE, haut - 21, tronque(f"{cl['nom']} - {cl['activite']}", "Helvetica-Bold", 8.5, larg - 2 * MARGE - 120))
        c.setFillColor(GRIS)
        c.setFont("Helvetica", 8)
        c.drawString(MARGE, 22, tronque(self.cabinet["nom"], "Helvetica", 8, larg / 2))
        c.drawRightString(larg - MARGE, 22, f"PAGE {c.getPageNumber()}/{self.total or 99}")
        c.restoreState()

    def produire(self):
        paysage = landscape(A4)
        for passe in range(3):  # le nombre de pages et le sommaire se stabilisent dès la deuxième
            avant, self.pages, self.sections = (dict(self.pages), self.total), {}, []
            self.connues = avant[0]
            doc = BaseDocTemplate(self.chemin, pagesize=A4, title=propre(f"Dossier prévisionnel - {self.r['h']['client']['nom']}"),
                                  author=propre(self.cabinet["nom"]), invariant=1, lang="fr-FR")
            plein = lambda i, t: Frame(MARGE, 40, t[0] - 2 * MARGE, t[1] - 40 - 52, id=i, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
            doc.addPageTemplates([
                PageTemplate("garde", [plein("g", A4)], onPage=self.garde, pagesize=A4),
                PageTemplate("page", [plein("p", A4)], onPage=self.interieur, pagesize=A4),
                PageTemplate("paysage", [plein("l", paysage)], onPage=self.interieur, pagesize=paysage),
                PageTemplate("dos", [plein("d", A4)], onPage=self.dos, pagesize=A4)])
            corps = self.contenu()
            doc.build([NextPageTemplate("page"), Spacer(1, 1), PageBreak()] + self.sommaire() + corps + [NextPageTemplate("dos"), PageBreak(), Spacer(1, 1)])
            self.total = doc.page
            if passe and avant == (self.pages, self.total):
                return

    def sommaire(self):
        out = [P("SOMMAIRE", TITRE)]
        lignes = [[propre(f"{i}. {s}"), str(self.connues.get(i, ""))] for i, s in enumerate(self.sections, 1)]
        t = Table(lignes, colWidths=[UTILE - 50, 50])
        t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 10.5), ("TEXTCOLOR", (0, 0), (-1, -1), ENCRE), ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                               ("LINEBELOW", (0, 0), (-1, -1), 0.4, FILET), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 7), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        return out + [t]

    # Contenu
    def contenu(self):
        r, h, A, n = self.r, self.r["h"], self.r["A"], self.r["n"]
        IS, Y, ex = h["regime"] == "IS", range(n), r["exercices"]
        out = []

        def section(titre, *suite, page=False):
            out.append(PageBreak() if page else CondPageBreak(260))
            tete = [Titre(self, titre), suite[0]]
            # Un tableau plus long qu'une demi-page se coupe, au lieu d'être repoussé
            out.extend(tete if suite[0].wrap(UTILE, H)[1] > 380 else [KeepTogether(tete)])
            out.extend(suite[1:])

        if h["introduction"]:
            section("Introduction", *[P(x) for x in h["introduction"]], page=True)
        if h["type"] == "continuation":
            p = h["plan"]
            section("Rappel de la procédure", *([P(x) for x in h["procedure"]] or [P("Le présent dossier accompagne un projet de plan de continuation.")]), page=not h["introduction"])
            reste = [p["montant"] - sum(p["echeances"][:y + 1]) for y in Y]
            out.append(KeepTogether([P("L'échéancier du passif à apurer :", SOUS), annuel(r, [
                ("", [p["libelle"] + " : échéance"] + p["echeances"]), ("total", ["Reste à apurer en fin d'exercice"] + reste)])]))

        section("Synthèse", annuel(r, [
            ("", ["Chiffre d'affaires"] + A["ca"]), ("", ["Marge globale"] + A["marge"]), ("", ["Excédent brut d'exploitation"] + A["ebe"]),
            ("", ["Résultat net" if IS else "Résultat de l'exercice"] + A["resultat"]), ("", ["Capacité d'autofinancement"] + A["caf"]),
            ("total", ["Trésorerie de clôture"] + A["tresorerie"])]), Spacer(1, 14),
            KeepTogether([P("L'activité et les résultats, en euros :", SOUS), barres(ex, [("Chiffre d'affaires", A["ca"]), ("Excédent brut d'exploitation", A["ebe"]), ("Résultat net" if IS else "Résultat", A["resultat"])])]),
            Spacer(1, 10), KeepTogether([P("La trésorerie en fin de mois, en euros :", SOUS), courbe(r["mois"], r["tresorerie"])]), page=True)

        # Hypothèses
        tva = {"mensuelle": "Réel normal, déclaration mensuelle", "trimestrielle": "Réel normal, déclaration trimestrielle", "franchise": "Franchise en base"}[h["tva"]]
        fiscal = "Impôt sur les sociétés" + (" (15 % jusqu'à 42 500 €, puis 25 %)" if h["is_reduit"] else " (25 %)") if IS else "Impôt sur le revenu"
        w2 = [190, UTILE - 190]
        generales = Table([[P(a, style("ca", fontSize=8.5, leading=11)), P(b, style("cb", fontSize=8.5, leading=11))] for a, b in [
            ("Nature du dossier", TYPES[h["type"]]), ("Période", f"{self.periode}, {n} exercice{'s' if n > 1 else ''} de 12 mois"), ("Imposition des bénéfices", fiscal), ("TVA", tva),
            ("Paiement des frais généraux", f"{h['achats']['delai_frais']} jours")] + ([
                ("Paiement des fournisseurs de marchandises", f"{h['achats']['delai']} jours"), ("Stock moyen", f"{h['achats']['stock']:g} jours d'achats consommés")] if any(A["conso"]) else [])], colWidths=w2)
        generales.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.3, FILET), ("BACKGROUND", (0, 0), (0, -1), CLAIR), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        w = [UTILE - 4 * 75, 75, 75, 75, 75]
        act = tableau(["Activité", "Taux de marge", "TVA", "TVA due sur", "Règlement"], [
            ("", [a["libelle"], pct(a["marge"]) if a["marge"] < 100 else "sans achats", pct(a["tva"]) if a["tva"] else "sans TVA", "encaissement" if a["encaissements"] else "facturation", f"{a['delai']} jours"]) for a in h["activites"]], w)
        conventions = [
            "Les calculs sont faits mois par mois. Les montants sont en euros, hors taxes sauf mention contraire.",
            "Les immobilisations sont amorties linéairement, au prorata des mois. Elles sont payées comptant.",
            "Les salaires nets sont payés dans le mois et les charges sociales le mois suivant. La retenue à la source est comprise dans le salaire net."]
        if h["dirigeants"]:
            conventions.append("Les cotisations du dirigeant sont payées chaque trimestre civil, le mois suivant, sans régularisation.")
        if h["tva"] != "franchise":
            conventions.append("La TVA est payée le mois suivant la période déclarée. Un crédit est reporté, sans demande de remboursement. La TVA sur achats est déduite à la facturation.")
        if IS:
            conventions.append("L'impôt sur les sociétés est payé par acomptes, calculés sur l'impôt précédent, puis soldé après la clôture. Les déficits sont reportés.")
        else:
            conventions.append("L'impôt sur le revenu et les prélèvements sociaux personnels ne sont pas chiffrés.")
        section("Hypothèses retenues", generales, P("Les activités :", SOUS), act, P("Les conventions de calcul :", SOUS), *[P("- " + c, style("puce", fontSize=8.5, leading=12, spaceAfter=3)) for c in conventions], page=True)

        # Investissements et financements
        inv = [("", [i["libelle"]] + i["annuel"]) for i in r["immos"] if i["nature"] != "existante"]
        section("Investissements", P("Les investissements prévus sur la période, hors taxes :", SOUS) if inv else P("Aucun investissement n'est prévu sur la période."), page=True)
        if inv:
            out.append(annuel(r, inv + [("total", ["Total des investissements"] + A["invest"])]))
        apports = {"capital": "Capital", "exploitant": "Apport de l'exploitant", "compte_courant": "Compte courant"}
        def par_an(x):
            return [x["montant"] if 12 * y < x["mois"] <= 12 * y + 12 else 0 for y in Y]
        def precise(libelle, genre):
            return libelle if genre.lower() in libelle.lower() else f"{libelle} ({genre.lower()})"
        fin = [("", [precise(a["libelle"], apports[a["type"]])] + par_an(a)) for a in h["apports"]]
        fin += [("", [e["libelle"]] + par_an(e)) for e in h["emprunts"] if not e["existant"]]
        fin += [("", [precise(s["libelle"], "Subvention")] + par_an(s)) for s in h["subventions"]]
        if fin:
            total = [sum(c[1 + y] for _, c in fin) for y in Y]
            section("Financements", P("Les ressources prévues sur la période :", SOUS), annuel(r, fin + [("total", ["Total des financements"] + total)]),
                    P("L'autofinancement et la variation du besoin en fonds de roulement figurent au plan de financement.", NOTE))

        if r["emprunts"]:
            section("Emprunts", P("Le remboursement des emprunts, par exercice :", SOUS))
            for e, src in zip(r["emprunts"], h["emprunts"]):
                detail = f"{fmt(src['montant'])} € {'restant dus' if src['existant'] else 'empruntés'}, {str(src['taux']).replace('.', ',')} % sur {src['duree']} mois"
                detail += f" dont {src['differe']} mois de différé" if src["differe"] else ""
                detail += f". Échéance hors assurance : {fmt(e['echeance'])} € par mois."
                out.append(KeepTogether([annuel(r, utiles([("titre", [e["libelle"]] + [""] * n), ("", ["Capital remboursé"] + r["an"](e["capital"])), ("", ["Intérêts"] + r["an"](e["interets"])),
                                                    ("", ["Assurance"] + r["an"](e["assurance"])), ("total", ["Capital restant dû en fin d'exercice"] + r["fin"](e["dette"]))])), P(detail, NOTE)]))

        # Activité et charges
        lignes = [("", [v["libelle"]] + v["annuel"]) for v in r["ventes"]] + [("total", ["Total du chiffre d'affaires"] + A["ca"])]
        if n > 1:
            lignes.append(("detail", ["Évolution", "-"] + [pct(100 * A["ca"][y] / A["ca"][y - 1] - 100) if A["ca"][y - 1] else "-" for y in range(1, n)]))
        section("Chiffre d'affaires prévisionnel", annuel(r, lignes), page=True)
        if len(r["ventes"]) > 1:
            tri = [(v["libelle"], v["annuel"]) for v in r["ventes"]]
            if len(tri) > 3:
                tri = tri[:2] + [("Autres activités", [sum(v[1][y] for v in tri[2:]) for y in Y])]
            out.append(KeepTogether([P("Le chiffre d'affaires par activité, en euros :", SOUS), barres(ex, tri)]))
        if any(A["conso"]):
            out.append(KeepTogether([P("La marge sur achats consommés :", SOUS), annuel(r, [
                ("", ["Chiffre d'affaires"] + A["ca"]), ("", ["Achats consommés"] + [-x for x in A["conso"]]), ("total", ["Marge globale"] + A["marge"]),
                ("detail", ["En % du chiffre d'affaires"] + [pct(100 * A["marge"][y] / A["ca"][y]) if A["ca"][y] else "-" for y in Y])])]))

        perso = []
        if r["postes"]:
            perso.append(("titre", ["Salariés"] + [""] * n))
            for p in r["postes"]:
                perso += [("", [f"{p['libelle']} : salaire brut"] + p["annuel"]), ("detail", [f"Charges patronales ({pct(p['taux'])})"] + p["charges"])]
        if r["dirigeants"]:
            perso.append(("titre", ["Dirigeants non salariés"] + [""] * n))
            for p in r["dirigeants"]:
                perso += [("", [f"{p['libelle']} : {'rémunération nette' if IS else 'prélèvements (hors charges)'}"] + p["annuel"]), ("detail", ["Cotisations sociales"] + p["charges"])]
        if perso:
            effectif = [sum(p["effectif"][y] for p in r["postes"]) for y in Y]
            fin_p = [("total", ["Total des charges de personnel"] + A["personnel"])]
            if r["postes"]:
                fin_p.append(("detail", ["Effectif salarié en fin d'exercice (temps plein)"] + [f"{e:g}".replace(".", ",") for e in effectif]))
            section("Salaires et charges sociales", annuel(r, perso + fin_p))

        fg = [("", [f["libelle"]] + f["annuel"]) for f in r["frais"]] + [("total", ["Total des frais généraux"] + A["externes"])]
        if r["lignes_impots"]:
            fg += [("", [f["libelle"]] + f["annuel"]) for f in r["lignes_impots"]] + [("total", ["Total des impôts et taxes"] + A["impots"])]
        section("Frais généraux, impôts et taxes", annuel(r, fg))

        if r["immos"]:
            lignes = [("", [i["libelle"], fmt(i["montant"]), "-" if i["duree"] is None or not i["duree"] else f"{i['duree']:g} ans".replace(".", ",")] + i["dotations"]) for i in r["immos"]]
            vnc = [dict(r["actif"])["Immobilisations brutes"][12 * y + 11] + dict(r["actif"])["Amortissements"][12 * y + 11] for y in Y]
            section("Amortissements", annuel(r, lignes + [("total", ["Dotations aux amortissements", "", ""] + A["dap"]), ("detail", ["Valeur nette en fin d'exercice", "", ""] + vnc)], premieres=("Base HT", "Durée")))

        # Résultats
        p100 = lambda v: [pct(100 * v[y] / A["ca"][y]) if A["ca"][y] else "-" for y in Y]
        def avec_pct(g, nom, v):
            pc = p100(v)
            return (g, [nom] + [c for y in Y for c in (v[y], pc[y])])
        neg = lambda v: [-x for x in v]
        col = min(62, (UTILE - 165) / n / 1.75)
        large = [UTILE - n * col * 1.75] + [col, col * 0.75] * n
        entetes = ["En euros"] + [c for e in ex for c in (e, "% CA")]
        cr = [avec_pct("", "Ventes de marchandises", A["ventes_m"]), avec_pct("", "Production vendue", A["production"]), avec_pct("", "Subventions d'exploitation", A["sub_exp"]),
              avec_pct("", "Quote-part des subventions d'investissement", A["quote"]),
              avec_pct("total", "Produits d'exploitation", [A["ca"][y] + A["sub_exp"][y] + A["quote"][y] for y in Y]),
              avec_pct("", "Achats consommés", A["conso"]), avec_pct("", "Autres achats et charges externes", A["externes"]), avec_pct("", "Impôts et taxes", A["impots"]),
              avec_pct("", "Salaires bruts", A["bruts"]), avec_pct("", "Charges sociales patronales", A["patronales"]), avec_pct("", "Rémunération du dirigeant", A["remun"]),
              avec_pct("", "Cotisations du dirigeant", A["cotis"]), avec_pct("", "Dotations aux amortissements", A["dap"]),
              avec_pct("total", "Charges d'exploitation", [A["conso"][y] + A["externes"][y] + A["impots"][y] + A["personnel"][y] + A["dap"][y] for y in Y]),
              avec_pct("total", "Résultat d'exploitation", A["rex"]), avec_pct("", "Charges financières", A["interets"]),
              avec_pct("total", "Résultat avant impôt", A["avant"])]
        cr += [avec_pct("", "Impôt sur les sociétés", A["impot"]), avec_pct("total", "Résultat net", A["resultat"])] if IS else []
        section("Compte de résultat prévisionnel", tableau(entetes, utiles(cr), large, corps=8 if n <= 3 else 6.5), page=True)
        if IS and r["detail_is"][-1]["deficit"]:
            out.append(P("Le déficit reportable en fin de période s'élève à " + fmt(r["detail_is"][-1]["deficit"]) + " €.", NOTE))

        sig = [avec_pct("", "Ventes de marchandises", A["ventes_m"]), avec_pct("", "Achats de marchandises consommés", neg(A["conso_m"])), avec_pct("total", "Marge commerciale", A["marge_m"]),
               avec_pct("", "Production vendue", A["production"]), avec_pct("", "Achats de matières consommés", neg(A["conso_p"])), avec_pct("total", "Marge globale", A["marge"]),
               avec_pct("", "Autres achats et charges externes", neg(A["externes"])), avec_pct("total", "Valeur ajoutée", A["va"]),
               avec_pct("", "Subventions d'exploitation", A["sub_exp"]), avec_pct("", "Impôts et taxes", neg(A["impots"])), avec_pct("", "Charges de personnel", neg(A["personnel"])),
               avec_pct("total", "Excédent brut d'exploitation", A["ebe"]), avec_pct("", "Quote-part des subventions d'investissement", A["quote"]), avec_pct("", "Dotations aux amortissements", neg(A["dap"])),
               avec_pct("total", "Résultat d'exploitation", A["rex"]), avec_pct("", "Charges financières", neg(A["interets"])), avec_pct("total", "Résultat courant avant impôt", A["avant"])]
        sig += [avec_pct("", "Impôt sur les sociétés", neg(A["impot"])), avec_pct("total", "Résultat net", A["resultat"])] if IS else []
        if not any(A["ventes_m"]):
            sig = [x for x in sig if x[1][0] != "Marge commerciale"]
        section("Soldes intermédiaires de gestion", tableau(entetes, utiles(sig), large, corps=8 if n <= 3 else 6.5), page=True)

        caf = [("", ["Résultat de l'exercice"] + A["resultat"]), ("", ["Dotations aux amortissements"] + A["dap"]), ("", ["Quote-part des subventions d'investissement"] + neg(A["quote"])),
               ("total", ["Capacité d'autofinancement"] + A["caf"]), ("", ["Prélèvements de l'exploitant"] + neg(A["prelevements"])), ("", ["Remboursements d'emprunts"] + neg(A["capital_e"])),
               ("", ["Échéances du plan"] + neg(A["plan"])), ("", ["Dividendes"] + neg(A["dividendes"])),
               ("total", ["Autofinancement disponible"] + [A["caf"][y] - A["prelevements"][y] - A["capital_e"][y] - A["plan"][y] - A["dividendes"][y] for y in Y])]
        section("Capacité d'autofinancement", annuel(r, utiles(caf)), page=True)
        ratio = lambda nom, v: ("", [nom] + p100(v))
        section("Ratios d'exploitation", annuel(r, [ratio("Marge globale", A["marge"]), ratio("Valeur ajoutée", A["va"]), ratio("Charges externes", A["externes"]), ratio("Charges de personnel", A["personnel"]),
                ratio("Excédent brut d'exploitation", A["ebe"]), ratio("Charges financières", A["interets"]), ratio("Capacité d'autofinancement", A["caf"]), ratio("Résultat", A["resultat"])], entete="En % du chiffre d'affaires"))

        jours = lambda v: "non atteint" if v is None or v > 360 else f"{v} jours"
        seuil = [("", ["Chiffre d'affaires"] + A["ca"]), ("", ["Charges variables"] + A["variables"]), ("total", ["Marge sur coûts variables"] + A["mcv"]), ("detail", ["En % du chiffre d'affaires"] + p100(A["mcv"])),
                 ("", ["Charges fixes nettes"] + A["fixes"]), ("total", ["Seuil de rentabilité économique"] + A["seuil"]), ("", ["Point mort"] + [jours(x) for x in A["point_mort"]]),
                 ("total", ["Seuil de rentabilité financier"] + A["seuil_fin"])]
        section("Seuil de rentabilité", annuel(r, seuil), P("Charges fixes avant impôt, nettes des subventions. Point mort calculé sur une année de 360 jours et une activité régulière. Le seuil financier remplace les amortissements par "
                "le remboursement du capital des emprunts" + ("" if IS else " et les prélèvements de l'exploitant") + (" et les échéances du plan" if h["plan"] else "") + ".", NOTE), page=True)
        if all(x is not None for x in A["seuil"]):
            out.append(KeepTogether([P("Le chiffre d'affaires et le seuil économique, en euros :", SOUS), barres(ex, [("Chiffre d'affaires", A["ca"]), ("Seuil de rentabilité", A["seuil"])], 160)]))

        B = r["B"]
        pos = lambda v: [max(0, x) for x in v]
        bfr = [("", ["Stocks"] + B["stock"]), ("", ["Créances clients"] + B["clients"]), ("", ["Crédit de TVA"] + pos(neg(B["tva"]))), ("", ["Créance d'impôt sur les sociétés"] + pos(neg(B["is"]))),
               ("total", ["Besoins"] + [B["stock"][y] + B["clients"][y] + max(0, -B["tva"][y]) + max(0, -B["is"][y]) for y in Y]),
               ("", ["Dettes fournisseurs"] + B["fournisseurs"]), ("", ["TVA à payer"] + pos(B["tva"])), ("", ["Dettes sociales"] + B["sociales"]), ("", ["Impôt sur les sociétés à payer"] + pos(B["is"])),
               ("total", ["Ressources"] + [B["fournisseurs"][y] + max(0, B["tva"][y]) + B["sociales"][y] + max(0, B["is"][y]) for y in Y]),
               ("total", ["Besoin en fonds de roulement"] + A["bfr"]), ("detail", ["En jours de chiffre d'affaires HT"] + [f"{360 * A['bfr'][y] / A['ca'][y]:.0f} jours" if A["ca"][y] else "-" for y in Y])]
        section("Besoin en fonds de roulement", annuel(r, utiles(bfr)), P("Un montant négatif est une ressource : l'activité est payée avant de payer ses dettes.", NOTE), page=True)

        ouverture = h["ouverture"]["tresorerie"]
        variation = [A["ressources"][y] - A["emplois"][y] for y in Y]
        plan = [("titre", ["Ressources"] + [""] * n), ("", ["Capacité d'autofinancement"] + A["caf"]), ("", ["Apports en capital" if IS else "Apports de l'exploitant"] + A["apport_capital"]), ("", ["Apports en comptes courants"] + A["cca_plus"]),
                ("", ["Emprunts"] + A["debloque"]), ("", ["Subventions d'investissement"] + A["sub_inv"]), ("total", ["Total des ressources"] + A["ressources"]),
                ("titre", ["Emplois"] + [""] * n), ("", ["Investissements"] + A["invest"]), ("", ["Remboursements d'emprunts"] + A["capital_e"]), ("", ["Dividendes"] + A["dividendes"]), ("", ["Prélèvements de l'exploitant"] + A["prelevements"]),
                ("", ["Remboursements de comptes courants"] + A["cca_moins"]), ("", ["Échéances du plan"] + A["plan"]), ("", ["Variation du besoin en fonds de roulement"] + A["var_bfr"]), ("total", ["Total des emplois"] + A["emplois"]),
                ("total", ["Variation de trésorerie"] + variation), ("", ["Trésorerie d'ouverture"] + [ouverture] + A["tresorerie"][:-1]), ("total", ["Trésorerie de clôture"] + A["tresorerie"])]
        section("Plan de financement", annuel(r, utiles(plan)), page=True)

        tre = [("titre", ["Encaissements"] + [""] * n)] + [("", [nom] + r["an"](s)) for nom, s in r["recettes"]] + [("total", ["Total des encaissements"] + r["an"](r["entrees"])), ("titre", ["Décaissements"] + [""] * n)]
        tre += [("", [nom] + r["an"](s)) for nom, s in r["depenses"]] + [("total", ["Total des décaissements"] + r["an"](r["sorties"])), ("total", ["Trésorerie de clôture"] + A["tresorerie"])]
        bas = min(r["tresorerie"])
        section("État de trésorerie", annuel(r, utiles(tre)), P(f"Point le plus bas : {fmt(bas)} € fin {r['mois'][r['tresorerie'].index(bas)]}. Le détail mensuel figure en annexe.", NOTE), page=True)

        act_, pas_ = {k: r["fin"](v) for k, v in r["actif"]}, {k: r["fin"](v) for k, v in r["passif"]}
        noms = list(pas_)
        i_dettes = noms.index("Emprunts")
        bilan_a = [("", ["Immobilisations brutes"] + act_["Immobilisations brutes"]), ("", ["Amortissements"] + act_["Amortissements"]),
                   ("total", ["Actif immobilisé net"] + [act_["Immobilisations brutes"][y] + act_["Amortissements"][y] for y in Y])]
        bilan_a += [("", [k] + v) for k, v in list(act_.items())[2:]] + [("total", ["Total de l'actif"] + r["fin"](r["total_actif"]))]
        bilan_p = [("", [k] + pas_[k]) for k in noms[:i_dettes]] + [("total", ["Capitaux propres"] + A["capitaux_propres"])]
        bilan_p += [("", [k] + pas_[k]) for k in noms[i_dettes:]] + [("total", ["Total du passif"] + r["fin"](r["total_passif"]))]
        section("Bilan prévisionnel", P("L'actif en fin d'exercice :", SOUS), annuel(r, utiles(bilan_a)), P("Le passif en fin d'exercice :", SOUS), annuel(r, utiles(bilan_p)), page=True)

        div = lambda a, b, u="": "-" if not b or b < 0 else (pct(100 * a / b) if u == "%" else f"{a / b:.1f}".replace(".", ",") + u)
        dispo = [A["caf"][y] + A["interets"][y] - A["prelevements"][y] for y in Y]
        structure = [("", ["Fonds de roulement"] + A["frng"]), ("", ["Besoin en fonds de roulement"] + A["bfr"]), ("total", ["Trésorerie nette"] + A["tresorerie"]),
                     ("", ["Autonomie financière (capitaux propres / bilan)"] + [div(A["capitaux_propres"][y], A["total_bilan"][y], "%") for y in Y]),
                     ("", ["Endettement (emprunts / capitaux propres)"] + [div(A["dette"][y], A["capitaux_propres"][y], "%") for y in Y]),
                     ("", ["Durée de remboursement (emprunts / CAF)"] + [div(A["dette"][y], A["caf"][y], " ans") for y in Y]),
                     ("", ["Couverture des annuités par l'autofinancement"] + [div(dispo[y], A["annuites"][y]) for y in Y])]
        section("Ratios de structure", annuel(r, structure), P("Couverture des annuités : capacité d'autofinancement avant intérêts" + ("" if IS else " et après prélèvements")
                + ", rapportée au capital et aux intérêts de l'exercice. Au-dessous de 1, l'activité ne couvre pas ses échéances.", NOTE),
                P("Les projections de ce dossier reposent sur les hypothèses fournies par le porteur du projet. Elles sont estimatives : les réalisations peuvent s'en écarter, parfois de façon importante.", TEXTE), page=True)

        # Annexes mensuelles
        out.append(NextPageTemplate("paysage"))
        large = landscape(A4)[0] - 2 * MARGE
        w = [large - 12 * 47 - 54] + [47] * 12 + [54]

        def mensuel(lignes, y, cloture):
            """`cloture` : ligne de solde, dont le total de l'année est la dernière valeur."""
            tr = slice(12 * y, 12 * y + 12)
            rows = [(g, [nom] + ([""] * 13 if s is None else list(s[tr]) + [s[tr][-1] if nom == cloture else sum(s[tr])])) for g, nom, s in lignes]
            return tableau(["En euros"] + r["mois"][tr] + ["Exercice"], utiles(rows), w, corps=7, serre=True)
        for y in Y:
            section(f"Annexe : trésorerie mensuelle {ex[y]}", mensuel([("titre", "Encaissements", None)] + [("", a, s) for a, s in r["recettes"]] + [("total", "Total des encaissements", r["entrees"]), ("titre", "Décaissements", None)]
                    + [("", a, s) for a, s in r["depenses"]] + [("total", "Total des décaissements", r["sorties"]), ("total", "Trésorerie en fin de mois", r["tresorerie"])], y, "Trésorerie en fin de mois"), page=True)
        if h["tva"] != "franchise":
            t = r["tva"]
            blocs = [mensuel([("", "TVA collectée exigible", t["exigible"]), ("", "TVA déductible sur achats et frais", t["biens"]), ("", "TVA déductible sur immobilisations", t["immo"]),
                              ("total", "TVA due au titre de la période", t["due"]), ("detail", "Crédit de TVA à reporter", t["credit"]), ("", "TVA payée dans le mois", t["payee"])], y, "Crédit de TVA à reporter") for y in Y]
            section("Annexe : TVA mensuelle", blocs[0], *[x for b in blocs[1:] for x in (Spacer(1, 16), KeepTogether([b]))], page=True)
        return out


def main():
    p = argparse.ArgumentParser(description="Produit le dossier prévisionnel PDF à partir des hypothèses.")
    p.add_argument("hypotheses", help="fichier JSON des hypothèses")
    p.add_argument("sortie", help="PDF à créer")
    a = p.parse_args()

    def action():
        r = charger(a.hypotheses)
        if not a.sortie.lower().endswith(".pdf"):
            raise HypothesesInvalides(["Le fichier de sortie doit se terminer par .pdf"])
        d = Dossier(r, a.sortie)
        try:
            d.produire()
        except OSError as e:
            raise HypothesesInvalides([f"Impossible d'écrire {a.sortie} : {e.strerror}"]) from e
        print(rapport(r))
        if d.cabinet["nom"] == CABINET["nom"] == "VOTRE CABINET":
            print("\nLe dossier porte les coordonnées d'exemple : remplir le bloc « cabinet ».")
        print(f"\nDossier produit : {a.sortie}, {d.total} pages")
    lancer(action)


if __name__ == "__main__":
    main()
