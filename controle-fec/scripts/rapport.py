#!/usr/bin/env python3
"""Met en page le résultat d'un contrôle de FEC : synthèse PDF et classeur Excel.

    python rapport.py controle-123456789FEC20251231.json -o sortie

Le JSON est celui que produit controle_fec.py. On peut le relire et retirer un constat justifié
(ou ajouter une clé "reponse" à un constat) avant de refaire la synthèse.
Sortie : 0 = documents écrits, 2 = JSON illisible.
Bibliothèques : reportlab, openpyxl.
"""
import argparse
import json
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from lecture_fec import A_CORRIGER, A_VERIFIER, INFO, euros, nombre, pluriel

CABINET = ""               # nom du cabinet, écrit en pied de page
BLEU, ENCRE, GRIS, TRAIT, FOND = "#1E3FCC", "#1B2230", "#5B6475", "#D9DEE8", "#F5F7FB"
COULEURS = {A_CORRIGER: "#B42318", A_VERIFIER: "#B45309", INFO: "#475569", "ok": "#0F766E"}
CLAIRS = {A_CORRIGER: "#FDF1F0", A_VERIFIER: "#FDF6EC", INFO: "#F5F7FB", "ok": "#EEF8F6"}
EXEMPLES_PDF = 4
ETATS = {"ok": "Sans anomalie", "sans objet": "Sans objet", A_CORRIGER: "À corriger", A_VERIFIER: "À vérifier", INFO: "Pour information"}
ENTETES_LIGNES = ["Constat", "Journal", "N° écriture", "Date", "Compte", "Libellé du compte", "Auxiliaire", "Nom du tiers",
                  "Pièce", "Date de pièce", "Libellé", "Débit", "Crédit", "Lettrage"]


def net(t):
    """Texte imprimable avec les polices PDF de base."""
    t = str(t).replace("\u202f", "\xa0").replace("−", "-").replace("\t", " ")
    return escape(t.encode("cp1252", "replace").decode("cp1252"))


def verdict(b, fichier):
    """(titre, phrase, couleur) d'un des deux bilans."""
    if b[A_CORRIGER]:
        plus = f", {b[A_VERIFIER]} à vérifier" if b[A_VERIFIER] else ""
        return f"{pluriel(b[A_CORRIGER], 'point')} à corriger{plus}", "Ne pas remettre ce fichier en l'état." if fichier else "À traiter avant d'arrêter les comptes.", A_CORRIGER
    if b[A_VERIFIER]:
        return f"{pluriel(b[A_VERIFIER], 'point')} à vérifier", "Aucune erreur certaine de forme." if fichier else "Aucune erreur certaine, des justifications à réunir.", A_VERIFIER
    return "Aucune anomalie relevée", "Conforme sur les points contrôlés." if fichier else "Rien à signaler sur les points contrôlés.", "ok"


def pdf(r, chemin):
    """Écrit la synthèse PDF."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import CondPageBreak, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    col = colors.HexColor
    largeur = A4[0] - 36 * mm

    def style(taille=9, gras=False, couleur=ENCRE, **k):
        k.setdefault("leading", taille * 1.36)
        return ParagraphStyle("s", fontName="Helvetica-Bold" if gras else "Helvetica", fontSize=taille, textColor=col(couleur), **k)
    corps, gris, petit = style(), style(8.5, couleur=GRIS), style(7.8, couleur=GRIS)
    droite, droite_gras = style(alignment=TA_RIGHT), style(9.5, True, alignment=TA_RIGHT)
    h2 = style(13, True, spaceBefore=10, spaceAfter=5)

    def table(lignes, largeurs, *regles, **k):
        base = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 2.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2)]
        return Table(lignes, largeurs, style=TableStyle(base + list(regles)), **k)

    def carte(c):
        """Un constat : ce qui a été vu, les exemples, ce qu'il faut faire."""
        coul = COULEURS[c["niveau"]]
        l = [[Paragraph(net(c["titre"]), style(10.5, True)), Paragraph(net(euros(c["montant"])) if c.get("montant") else "", droite_gras)],
             [Paragraph(net(c["detail"]), corps), ""]]
        regles = [("SPAN", (0, 1), (1, 1))]
        ex = c.get("exemples") or []
        for t, m in ex[:EXEMPLES_PDF]:
            l.append([Paragraph(net(t), style(8.3, leftIndent=8)), Paragraph(net(euros(m)) if m is not None else "", style(8.3, alignment=TA_RIGHT))])
        fin = []
        if len(ex) > EXEMPLES_PDF or c["nb"] > max(len(ex), 1) and not ex:
            reste = (len(ex) if 0 < len(ex) < 200 else c["nb"]) - min(len(ex), EXEMPLES_PDF)
            fin.append(f"<font color='{GRIS}' size='8'>{'et ' + nombre(reste) + (' autre' if reste == 1 else ' autres') if ex else nombre(c['nb']) + ' éléments'}, dans le classeur Excel.</font>".replace("\u202f", "\xa0"))
        if fin:
            regles.append(("SPAN", (0, len(l)), (1, len(l))))
            l.append([Paragraph(fin[0], style(8.3, leftIndent=8)), ""])
        for titre, t in (("À faire : ", c.get("action")), ("Réponse : ", c.get("reponse"))):
            if t:
                regles.append(("SPAN", (0, len(l)), (1, len(l))))
                l.append([Paragraph(f"<b>{titre}</b>{net(t)}", corps), ""])
        repere = c["code"] + (f" · {net(c['source'])}" if c.get("source") else "")
        regles.append(("SPAN", (0, len(l)), (1, len(l))))
        l.append([Paragraph(repere, petit), ""])
        n = len(l) - 1
        regles += [("LINEBEFORE", (0, 0), (0, n), 2.4, col(coul)), ("LEFTPADDING", (0, 0), (0, n), 9), ("BACKGROUND", (0, 0), (-1, n), col(CLAIRS[c["niveau"]])),
                   ("RIGHTPADDING", (-1, 0), (-1, n), 8), ("TOPPADDING", (0, 0), (-1, 0), 6), ("BOTTOMPADDING", (0, n), (-1, n), 6)]
        for i in range(1, n + 1):
            if any(x[0] == "SPAN" and x[1] == (0, i) for x in regles):
                regles.append(("RIGHTPADDING", (0, i), (-1, i), 8))
        return KeepTogether([table(l, [largeur - 32 * mm, 32 * mm], *regles), Spacer(1, 6)])

    e = []
    # -- Première page : l'essentiel
    e.append(Paragraph("Contrôle du fichier des écritures comptables", style(18, True, spaceAfter=3)))
    qui = " · ".join(t for t in (r["nom"], r["forme"], f"SIREN {r['siren']}" if r["siren"] else "") if t)
    if qui:
        e.append(Paragraph(net(qui), style(11, couleur=BLEU, gras=True)))
    e.append(Paragraph(net(f"Exercice du {r['debut']} au {r['cloture']}{' (en cours)' if r['en_cours'] else ''}, contrôlé le {r['date']}."), gris))
    e.append(Paragraph(net(f"{r['fichier']} : {nombre(r['nb_lignes'])} lignes" + (f", {nombre(r['nb_ecritures'])} écritures" if r["nb_ecritures"] else "")
                           + (f". Comparé à {r['precedent']}." if r["precedent"] else ".")), gris))
    e.append(Spacer(1, 9))
    cases = []
    for titre, b, f in (("Le fichier", r["bilan_fichier"], True), ("La comptabilité", r["bilan_comptes"], False)):
        t, phrase, n = verdict(b, f)
        cases.append(([Paragraph(titre, style(9, couleur=GRIS)), Paragraph(net(t), style(12.5, True, COULEURS[n], leading=16)), Paragraph(net(phrase), style(8.8))], n))
    demi = largeur / 2 - 3 * mm
    e.append(table([[cases[0][0], "", cases[1][0]]], [demi, 6 * mm, demi], *[x for k, i in ((cases[0][1], 0), (cases[1][1], 2)) for x in (
        ("BACKGROUND", (i, 0), (i, 0), col(CLAIRS[k])), ("LINEABOVE", (i, 0), (i, 0), 2.4, col(COULEURS[k])),
        ("LEFTPADDING", (i, 0), (i, 0), 10), ("RIGHTPADDING", (i, 0), (i, 0), 8), ("TOPPADDING", (i, 0), (i, 0), 8), ("BOTTOMPADDING", (i, 0), (i, 0), 9))]))
    urgents = [c for c in r["constats"] if c["niveau"] != INFO]
    if urgents:
        e.append(Paragraph("À traiter en premier" if len(urgents) > 5 else "À traiter", h2))
        l = [[Paragraph(f"<font color='{COULEURS[c['niveau']]}'><b>{'Corriger' if c['niveau'] == A_CORRIGER else 'Vérifier'}</b></font>", corps),
              Paragraph(net(c["titre"]), corps), Paragraph(net(euros(c["montant"])) if c.get("montant") else "", droite)] for c in urgents[:5]]
        e.append(table(l, [19 * mm, largeur - 51 * mm, 32 * mm], ("LINEBELOW", (0, 0), (-1, -1), .5, col(TRAIT)), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)))
    e.append(Paragraph("Chiffres clés", h2))
    ouverture = any(v is not None for _, _, v in r["chiffres"])
    l = [[Paragraph("", gris), Paragraph("À ce jour" if r["en_cours"] else "À la clôture", style(8.5, couleur=GRIS, alignment=TA_RIGHT)),
          Paragraph("Exercice précédent" if ouverture else "", style(8.5, couleur=GRIS, alignment=TA_RIGHT))]]
    for lib, v, o in r["chiffres"]:
        gras = lib.startswith("Résultat")
        l.append([Paragraph(net(lib), style(9, gras)), Paragraph(net(euros(v)), style(9, gras, alignment=TA_RIGHT)), Paragraph(net(euros(o)) if o is not None else ("-" if ouverture else ""), style(9, couleur=GRIS, alignment=TA_RIGHT))])
    e.append(table(l, [largeur - 80 * mm, 40 * mm, 40 * mm], ("LINEBELOW", (0, 0), (-1, -1), .5, col(TRAIT))))
    if r["bilan_fichier"][A_CORRIGER] and any(c["code"] in ("E01", "E02", "F04", "F05", "F08") and c["niveau"] == A_CORRIGER for c in r["constats"]):
        e.append(Spacer(1, 4))
        e.append(Paragraph("Le fichier a des défauts de forme : ces chiffres sont à prendre avec prudence.", style(8.5, couleur=COULEURS[A_CORRIGER])))

    # -- Constats
    for niveau, titre, intro in ((A_CORRIGER, "À corriger", "Erreurs certaines, ou règles non respectées."),
                                 (A_VERIFIER, "À vérifier", "Situations inhabituelles : elles peuvent être justifiées, encore faut-il avoir le justificatif.")):
        l = [c for c in r["constats"] if c["niveau"] == niveau]
        if l:
            premiere = carte(l[0])
            e.append(KeepTogether([Paragraph(f"{titre} ({len(l)})", h2), Paragraph(intro, style(9, couleur=GRIS, spaceAfter=6)), *premiere._content]))
            e += [carte(c) for c in l[1:]]
    infos = [c for c in r["constats"] if c["niveau"] == INFO]
    if infos:
        l = []
        for c in infos:
            ex = [t + (f" ({euros(m)})" if m is not None else "") for t, m in (c.get("exemples") or [])[:3]]
            l.append([Paragraph(f"<b>{net(c['titre'])}</b>" + (f" ({net(euros(c['montant']))})" if c.get("montant") else "") + f". {net(c['detail'])}"
                                + (f"<br/><font color='{GRIS}'>{net(' ; '.join(ex))}{' ; …' if len(c['exemples']) > 3 else ''}</font>" if ex else ""), style(8.6)),
                      Paragraph(c["code"], style(7.8, couleur=GRIS, alignment=TA_RIGHT))])
        bloc = table(l, [largeur - 12 * mm, 12 * mm], ("LINEBELOW", (0, 0), (-1, -1), .5, col(TRAIT)), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4))
        e += [CondPageBreak(45 * mm), Paragraph(f"Pour information ({len(infos)})", h2),
              Paragraph(f"Rien d'anormal en soi, ou montants inférieurs à {net(euros(r['seuil'], False))}.", style(9, couleur=GRIS, spaceAfter=4)), bloc]

    # -- Notice, contrôles faits, limites
    e += [CondPageBreak(50 * mm), Paragraph("À écrire dans la notice remise avec le fichier", h2),
          Paragraph("L'administration demande un descriptif du fichier (BOI-CF-IOR-60-40-20, § 390).", style(9, couleur=GRIS, spaceAfter=3))]
    puce = style(9, leftIndent=10, bulletIndent=0, spaceAfter=2)
    e += [Paragraph(net(t), puce, bulletText="•") for t in r["descriptif"]]
    e += [CondPageBreak(45 * mm), Paragraph("Ce que ce contrôle ne voit pas", h2)] + [Paragraph(net(t), puce, bulletText="•") for t in r["limites"]]
    e += [CondPageBreak(60 * mm), Paragraph(f"Contrôles effectués ({len(r['controles'])})", h2)]
    l = []
    for f, nom in r["familles"].items():
        faits = [c for c in r["controles"] if c["famille"] == f]
        if faits:
            blocs = [(titre, k, [net(c["titre"]) for c in faits if sel(c["etat"])]) for titre, k, sel in (
                ("Avec constat", COULEURS[A_VERIFIER], lambda t: t not in ("ok", "sans objet")), ("Sans anomalie", COULEURS["ok"], lambda t: t == "ok"), ("Sans objet", GRIS, lambda t: t == "sans objet"))]
            l.append([Paragraph(net(nom), style(8.4, True)), [Paragraph(f"<font color='{k}'><b>{titre}</b></font> : {' ; '.join(g)}.", style(8.2)) for titre, k, g in blocs if g]])
    e.append(table(l, [34 * mm, largeur - 34 * mm], ("LINEBELOW", (0, 0), (-1, -1), .5, col(TRAIT)), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)))
    e.append(Paragraph("Le motif de chaque contrôle sans objet et la règle appliquée figurent dans le classeur Excel, feuille Contrôles.", style(8, couleur=GRIS, spaceBefore=4)))

    pied = " · ".join(t for t in (CABINET, r["nom"] or (f"SIREN {r['siren']}" if r["siren"] else r["fichier"]), f"exercice clos le {r['cloture']}") if t)

    def page(c, d):
        c.setFont("Helvetica", 7.5)
        c.setFillColor(col(GRIS))
        c.drawString(18 * mm, 10 * mm, net(pied).replace("&amp;", "&"))
        c.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {d.page}")
    SimpleDocTemplate(str(chemin), pagesize=A4, leftMargin=18 * mm - 6, rightMargin=18 * mm - 6, topMargin=16 * mm, bottomMargin=18 * mm,
                      title=net(f"Contrôle du FEC {r['fichier']}"), author=CABINET).build(e, onFirstPage=page, onLaterPages=page)


def excel(r, chemin):
    """Écrit le classeur : constats, lignes à voir, balance, contrôles."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    propre = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
    wb = Workbook()
    wb.remove(wb.active)

    def feuille(nom, entetes, lignes, largeurs, montants=(), longs=()):
        f = wb.create_sheet(nom)
        f.append(entetes)
        for l in lignes:
            f.append([propre.sub("", v) if isinstance(v, str) else v for v in l])
        for c in f[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor=BLEU[1:])
            c.alignment = Alignment(vertical="center", wrap_text=True)
        for i, w in enumerate(largeurs, 1):
            f.column_dimensions[get_column_letter(i)].width = w
        for ligne in f.iter_rows(min_row=2):
            for c in ligne:
                if isinstance(c.value, str) and c.data_type == "f":   # un libellé « =… » n'est pas une formule
                    c.data_type = "s"
                if c.column in montants:
                    c.number_format = "#,##0.00"
                c.alignment = Alignment(vertical="top", wrap_text=c.column in longs)
        f.freeze_panes = "A2"
        f.auto_filter.ref = f.dimensions
        return f

    def e(c):
        return None if c is None else c / 100
    feuille("Constats", ["Niveau", "Code", "Constat", "Montant", "Nombre", "Ce qui a été vu", "À faire", "Source", "Réponse"],
            [[ETATS[c["niveau"]], c["code"], c["titre"], e(c.get("montant")), c["nb"], c["detail"].replace("\u202f", "\xa0"), c.get("action", ""), c.get("source", ""), c.get("reponse", "")] for c in r["constats"]],
            [16, 7, 44, 15, 9, 70, 60, 32, 40], (4,), (3, 6, 7, 8, 9))
    feuille("Détail", ["Code", "Constat", "Élément", "Montant"],
            [[c["code"], c["titre"], t.replace("\u202f", "\xa0"), e(m)] for c in r["constats"] for t, m in c.get("exemples") or []], [7, 44, 95, 15], (4,))
    feuille("Lignes à voir", ENTETES_LIGNES + ["Ligne du fichier"],
            [[c["code"], *l[:10], e(l[10]), e(l[11]), l[12], n] for c in r["constats"] for n in c["lignes"][:500] if (l := r["lignes"].get(str(n)))],
            [9, 9, 11, 12, 14, 30, 14, 28, 16, 12, 46, 14, 14, 9, 10], (12, 13))
    feuille("Balance", ["Compte", "Libellé", "À-nouveaux", "Débit", "Crédit", "Solde"],
            [[c, lib, a / 100, d / 100, k / 100, (a + d - k) / 100] for c, lib, a, d, k in r["balance"]], [16, 44, 16, 16, 16, 16], (3, 4, 5, 6))
    feuille("Contrôles", ["Code", "Famille", "Contrôle", "Résultat", "Motif", "Source"],
            [[c["code"], r["familles"].get(c["famille"], ""), c["titre"], ETATS[c["etat"]], c["note"], c["source"]] for c in r["controles"]],
            [7, 28, 58, 15, 48, 44])
    wb.save(str(chemin))


def main():
    p = argparse.ArgumentParser(description="Refait la synthèse PDF et le classeur Excel à partir du JSON d'un contrôle.")
    p.add_argument("json", help="fichier produit par controle_fec.py")
    p.add_argument("-o", "--sortie", default=".", help="dossier de sortie")
    a = p.parse_args()
    try:
        r = json.loads(Path(a.json).read_text(encoding="utf-8"))
        manque = [k for k in ("constats", "controles", "chiffres", "balance", "lignes") if k not in r]
        if manque:
            raise ValueError("clés absentes : " + ", ".join(manque))
    except (OSError, ValueError, TypeError) as e:
        print(f"JSON refusé : {e}. Attendu : le fichier écrit par controle_fec.py.", file=sys.stderr)
        return 2
    # Les constats ont pu être retirés ou reclassés à la main : on recompte
    for cle, sel in (("bilan_fichier", True), ("bilan_comptes", False)):
        r[cle] = {n: sum(c["niveau"] == n and bool(c.get("fichier")) == sel for c in r["constats"]) for n in (A_CORRIGER, A_VERIFIER, INFO)}
    Path(a.sortie).mkdir(parents=True, exist_ok=True)
    base = Path(a.sortie) / Path(a.json).stem
    pdf(r, f"{base}.pdf")
    excel(r, f"{base}.xlsx")
    print(f"Synthèse : {base}.pdf\nDétail   : {base}.xlsx")
    return 0


if __name__ == "__main__":
    sys.exit(main())
