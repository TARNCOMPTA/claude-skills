#!/usr/bin/env python3
"""Écrit le récapitulatif PDF d'un fichier SEPA, à relire et signer avant l'envoi à la banque.

Usage : python recapitulatif.py FICHIER.xml [-o recapitulatif.pdf]
Les chiffres viennent du fichier XML lui-même, pas du tableau de départ. Code de sortie : 0 créé, 2 refusé.
"""
import argparse
import sys
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

import regles_sepa as regles
from verifie_sepa import Invalide, lire_xml, verifier


def ecrire(d, sortie, remarques):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    bleu, gris, trait, ocre = colors.HexColor("#1F3A5F"), colors.HexColor("#5B6472"), colors.HexColor("#D5DAE2"), colors.HexColor("#A34E00")

    def st(taille=9, gras=False, couleur=colors.HexColor("#1B2330"), aligne=0, **k):
        return ParagraphStyle("s", fontName="Helvetica-Bold" if gras else "Helvetica", fontSize=taille, leading=taille * 1.32, textColor=couleur, alignment=aligne, **k)

    def par(texte, *a, **k):
        return Paragraph(escape(str(texte)), st(*a, **k))

    def jour(v):
        return f"{v[8:10]}/{v[5:7]}/{v[:4]}"
    virement = d["genre"] == "virement"
    n, total = len(d["ordres"]), sum(o["montant"] for o in d["ordres"])
    l0 = d["lots"][0]
    s = "s" if n > 1 else ""
    corps = [par(f"{'Virements' if virement else 'Prélèvements'} SEPA à valider", 18, True, bleu), Spacer(1, 2 * mm),
             par(f"{l0['nom']}", 11, True), par(f"Compte {'débité' if virement else 'crédité'} : {regles.groupe(l0['iban'])}", 9, False, gris)]
    if not virement:
        corps.append(par(f"Identifiant créancier : {l0['ics']}, mandats {l0['mandat']}", 9, False, gris))
    corps.append(par(f"Fichier {d['fichier']}, format {d['version']}, message {d['id']}", 9, False, gris))
    dates = sorted({l["date"][:10] for l in d["lots"]})
    cartes = Table([[par("Total", 9, False, gris), par("Nombre", 9, False, gris), par("Exécution" if virement else "Échéance", 9, False, gris)],
                    [par(regles.euros(total), 17, True, bleu), par(f"{n} {'virement' if virement else 'prélèvement'}{s}", 13, True), par(" et ".join(map(jour, dates)) if len(dates) < 3 else f"{len(dates)} dates", 13, True)]],
                   colWidths=[64 * mm, 50 * mm, 55 * mm])
    cartes.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F1F4F9")), ("LINEABOVE", (0, 0), (-1, 0), 2, bleu), ("LEFTPADDING", (0, 0), (-1, -1), 9),
                                ("TOPPADDING", (0, 0), (-1, 0), 7), ("BOTTOMPADDING", (0, 1), (-1, 1), 10), ("VALIGN", (0, 1), (-1, 1), "MIDDLE")]))
    corps += [Spacer(1, 5 * mm), cartes, Spacer(1, 5 * mm)]
    if remarques:
        corps.append(par(f"À vérifier avant l'envoi ({len(remarques)})", 12, True, ocre))
        corps += [Paragraph(escape(r[0].upper() + r[1:]), st(9, leftIndent=10, bulletIndent=0, spaceBefore=3), bulletText="•") for r in remarques]
        corps.append(Spacer(1, 5 * mm))
    for l in d["lots"]:
        titre = f"{'Exécution' if virement else 'Échéance'} du {jour(l['date'])}" + ("" if virement else f", {dict(RCUR='récurrents', FRST='premiers', OOFF='ponctuels', FNAL='derniers').get(l['sequence'], '')}")
        corps.append(par(f"{titre} : {len(l['ordres'])} opération{'s' if len(l['ordres']) > 1 else ''}, {regles.euros(sum(o['montant'] for o in l['ordres']))}", 11, True, bleu, spaceAfter=4))
        lignes = [[par("Bénéficiaire" if virement else "Débiteur", 8, True, gris), par("Compte", 8, True, gris), par("Libellé" if virement else "Libellé et mandat", 8, True, gris), par("Montant", 8, True, gris, 2)]]
        for o in l["ordres"]:
            detail = o["libelle"] or o["reference"]
            if not virement:
                detail += f"\nMandat {o['rum']} du {jour(o['signature'])}" + (" (nouveau compte)" if o["change"] else "")
            lignes.append([par(o["nom"], 9, True), par(regles.groupe(o["iban"]), 8), Paragraph(escape(detail.strip()).replace("\n", "<br/>"), st(8, couleur=gris)), par(regles.euros(o["montant"]), 9, True, aligne=2)])
        t = Table(lignes, colWidths=[39 * mm, 53 * mm, 50 * mm, 27 * mm], repeatRows=1)
        t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), .5, trait), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (0, -1), 0), ("RIGHTPADDING", (-1, 0), (-1, -1), 0),
                               ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        corps += [t, Spacer(1, 6 * mm)]
    signature = Table([[par("Contrôlé par", 9, False, gris), par("Date", 9, False, gris), par("Signature", 9, False, gris)]], colWidths=[60 * mm, 40 * mm, 69 * mm], rowHeights=[18 * mm])
    signature.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), .5, trait), ("INNERGRID", (0, 0), (-1, -1), .5, trait), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    conseil = "Après le dépôt, comparer ce total et ce nombre à ceux qu'affiche la banque avant de valider." if virement else \
        "Après le dépôt, comparer ce total à celui de la banque. Garder les mandats signés : ils font preuve en cas de contestation."
    corps.append(KeepTogether([signature, Spacer(1, 3 * mm), par(conseil, 8.5, False, gris)]))

    def pied(c, doc):
        c.setFont("Helvetica", 7.5)
        c.setFillColor(gris)
        c.drawString(18 * mm, 10 * mm, f"{l0['nom']} · {d['fichier']}"[:100])
        c.drawRightString(192 * mm, 10 * mm, f"Page {doc.page}")
    SimpleDocTemplate(str(sortie), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=18 * mm, title=f"Récapitulatif {d['fichier']}", invariant=1).build(corps, onFirstPage=pied, onLaterPages=pied)


def main():
    p = argparse.ArgumentParser(description="Crée le récapitulatif PDF d'un fichier SEPA.")
    p.add_argument("fichier")
    p.add_argument("-o", "--sortie")
    a = p.parse_args()
    try:
        d = lire_xml(a.fichier)
        err, rem = verifier(d, date.today())
        if err:
            raise Invalide("fichier à corriger d'abord : " + " ; ".join(err[:5]))
    except Invalide as e:
        print(f"Récapitulatif impossible : {e}.")
        sys.exit(2)
    sortie = Path(a.sortie or Path(a.fichier).with_suffix(".pdf"))
    sortie.parent.mkdir(parents=True, exist_ok=True)
    ecrire(d, sortie, rem)
    print(f"Récapitulatif : {sortie}")


if __name__ == "__main__":
    main()
