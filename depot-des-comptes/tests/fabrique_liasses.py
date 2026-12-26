#!/usr/bin/env python3
"""Fabrique les liasses d'essai du skill : sociétés et montants inventés.

    python3 tests/fabrique_liasses.py        (depuis le dossier du skill)

Les PDF sont rédigés en texte simple (.txt) pour rester lisibles et contrôlables.
Ils reproduisent les repères que cherche le script, pas la mise en page complète.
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


def identite(nom, cloture="31122025"):
    return [(40, 40, "N° 2065-SD   IMPOT SUR LES SOCIETES"), (40, 60, "Cegid Quadra"),
            (40, 75, f"01012025{cloture} x 123 456 789 00012 {nom}    1 rue Fictive"), (40, 95, "00000 VILLE")]


def tableau(numero, titre, lignes):
    return [(40, 40, f"N° {numero}   {titre}")] + [(40, 80 + 18 * i, f"{l}   {m}") for i, (l, m) in enumerate(lignes)]


ACTIF = [("Immobilisations corporelles", "42 000"), ("Créances clients", "18 500"), ("Disponibilités", "9 500"), ("TOTAL ACTIF", "70 000")]
PASSIF = [("Capital social", "10 000"), ("Résultat de l'exercice", "12 000"), ("Dettes", "48 000"), ("TOTAL PASSIF", "70 000")]
RESULTAT = [("Chiffre d'affaires net", "150 000"), ("Charges d'exploitation", "136 000"), ("Impôt", "2 000"), ("BENEFICE", "12 000")]

if __name__ == "__main__":
    simplifie = [identite("EXEMPLE SARL"),
                 tableau("2033-A-SD", "BILAN SIMPLIFIE", ACTIF + PASSIF),
                 tableau("2033-B-SD", "COMPTE DE RESULTAT SIMPLIFIE", RESULTAT),
                 tableau("2033-C-SD", "IMMOBILISATIONS", [("Total", "42 000")]),
                 [(40, 40, "DETAIL BILAN ACTIF"), (40, 60, "411000 Clients   18 500")],
                 [(40, 40, "DETAIL COMPTE DE RESULTAT"), (40, 60, "706000 Prestations   150 000")]]
    normal = [identite("MENUISERIE EXEMPLE SAS", "30062025"),
              tableau("2050-SD", "BILAN ACTIF", ACTIF), tableau("2051-SD", "BILAN PASSIF", PASSIF),
              tableau("2052-SD", "COMPTE DE RESULTAT", RESULTAT[:2]), tableau("2053-SD", "COMPTE DE RESULTAT (SUITE)", RESULTAT[2:]),
              tableau("2054-SD", "IMMOBILISATIONS", [("Total", "42 000")])]
    pdf_texte(simplifie, "liasse-simplifiee-pdf.txt")
    pdf_texte(normal, "liasse-normale-pdf.txt")
    pdf_texte([[(40, 40, "Autre logiciel, sans repère connu")]] + simplifie[1:3], "liasse-autre-logiciel-pdf.txt")
    pdf_texte([[(40, 40, "ANNEXE"), (40, 60, "Règles et méthodes comptables")]], "annexe-pdf.txt")
