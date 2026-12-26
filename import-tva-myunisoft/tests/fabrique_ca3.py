#!/usr/bin/env python3
"""Fabrique les CA3 d'essai du skill : société et montants inventés.

    python3 tests/fabrique_ca3.py        (depuis le dossier du skill)

Les PDF sont rédigés en texte simple (.txt) pour rester lisibles et contrôlables.
Ils reproduisent les repères que lit le script, pas la mise en page du formulaire.
"""
import os

ICI = os.path.dirname(os.path.abspath(__file__))


def pdf_texte(pages, chemin):
    """PDF 1.4 minimal, tout en ASCII. Une page = liste de (x, y depuis le haut, texte)."""
    def chaine(t):
        return "".join(c if 32 <= ord(c) < 127 and c not in "()\\" else f"\\{c.encode('cp1252')[0]:03o}" for c in t)

    objets = ["<< /Type /Catalog /Pages 2 0 R >>",
              f"<< /Type /Pages /Count {len(pages)} /Kids [{' '.join(f'{4 + 2 * i} 0 R' for i in range(len(pages)))}] >>",
              "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    for i, lignes in enumerate(pages):
        flux = "\n".join(f"BT /F1 9 Tf {x} {842 - y} Td ({chaine(t)}) Tj ET" for x, y, t in lignes)
        objets.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {5 + 2 * i} 0 R "
                      "/Resources << /Font << /F1 3 0 R >> >> >>")
        objets.append(f"<< /Length {len(flux)} >>\nstream\n{flux}\nendstream")
    texte, positions = "%PDF-1.4\n", []
    for n, o in enumerate(objets, 1):
        positions.append(len(texte))
        texte += f"{n} 0 obj\n{o}\nendobj\n"
    table = len(texte)
    texte += f"xref\n0 {len(objets) + 1}\n0000000000 65535 f \n" + "".join(f"{p:010d} 00000 n \n" for p in positions)
    texte += f"trailer\n<< /Size {len(objets) + 1} /Root 1 0 R >>\nstartxref\n{table}\n%%EOF\n"
    with open(os.path.join(ICI, chemin), "w", encoding="ascii", newline="") as f:
        f.write(texte)


def milliers(n):
    return f"{n:,}".replace(",", " ")


def ca3(mois, base20, base10, tva_abs, report=0, tva20=None):
    """Deux pages : opérations et TVA brute, puis TVA déductible et résultat."""
    tva20 = round(base20 * .2) if tva20 is None else tva20
    tva10 = round(base10 * .1)
    brute, deductible = tva20 + tva10, tva_abs + report
    p1 = [(40, 40, "3310-CA3-SD"), (40, 60, f"PÉRIODE DE DÉCLARATION {mois}"),
          (40, 80, "Dénomination de l'établissement"), (320, 80, "EXEMPLE SARL"),
          (40, 100, "FR 44 123 456 789 000 12"),
          (40, 140, "Ventes, prestations de services"), (330, 140, "0979"), (380, 140, milliers(base20 + base10)),
          (380, 180, "Base hors taxe"), (490, 180, "Taxe due"),
          (40, 200, "Taux normal 20 %"), (330, 200, "0207"), (390, 200, milliers(base20)), (500, 200, milliers(tva20))]
    if base10:
        p1 += [(40, 220, "Taux réduit 10 %"), (330, 220, "0151"), (390, 220, milliers(base10)), (500, 220, milliers(tva10))]
    p1 += [(40, 260, "Total de la TVA brute due (lignes 08 à 5B)"), (500, 260, milliers(brute))]
    p2 = [(40, 40, "Autres biens et services"), (330, 40, "0702"), (500, 40, milliers(tva_abs))]
    if report:
        p2 += [(40, 60, "Report du crédit"), (330, 60, "8001"), (500, 60, milliers(report))]
    p2 += [(40, 80, "Total TVA déductible (lignes 19 à 2C)"), (500, 80, milliers(deductible))]
    if deductible > brute:
        p2 += [(40, 120, "Crédit de TVA"), (330, 120, "0705"), (500, 120, milliers(deductible - brute)),
               (40, 140, "Crédit à reporter"), (330, 140, "8003"), (500, 140, milliers(deductible - brute))]
    else:
        due = milliers(brute - deductible)
        p2 += [(40, 120, "TVA due"), (330, 120, "8900"), (500, 120, due), (40, 140, "TVA nette due"), (330, 140, "8901"),
               (500, 140, due), (40, 160, "Total à payer"), (330, 160, "9992"), (500, 160, due)]
    return [p1, p2]


if __name__ == "__main__":
    pdf_texte(ca3("JANVIER 2026", 1000, 0, 500), "ca3-janvier-pdf.txt")                     # crédit 300
    pdf_texte(ca3("FÉVRIER 2026", 12000, 2500, 1750, report=300), "ca3-fevrier-pdf.txt")    # TVA due 600
    pdf_texte(ca3("MARS 2026", 5000, 0, 200), "ca3-mars-pdf.txt")                            # TVA due 800
    pdf_texte(ca3("AVRIL 2026", 5000, 0, 200, tva20=1500), "ca3-taxe-fausse-pdf.txt")        # 5 000 x 20 % = 1 000
    pdf_texte(ca3("FÉVRIER 2026", 12000, 2500, 1750), "ca3-report-oublie-pdf.txt")
    pdf_texte([[(40, 40, "Facture, sans rapport avec une CA3")]], "autre-document-pdf.txt")
