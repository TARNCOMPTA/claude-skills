#!/usr/bin/env python3
"""Fabrique le questionnaire d'essai : un schéma du 751-SD, pas le formulaire officiel.

    python3 tests/fabrique_formulaire.py        (depuis le dossier du skill)

Le PDF est rédigé en texte simple (.txt) pour rester lisible et contrôlable. Il place
les intitulés à la hauteur des champs, ce qui suffit à vérifier la superposition.
"""
import os

ICI = os.path.dirname(os.path.abspath(__file__))
S = 72 / 150  # pixel à 150 dpi -> point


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


P1 = {690: "Adresse courriel", 720: "Téléphone portable", 748: "Téléphone fixe", 780: "Date de début d'activité",
      808: "Date de clôture du 1er exercice", 875: "Comptable : nom et adresse", 901: "Comptable : tél. et courriel",
      928: "Organisme de gestion agréé", 963: "Activité exercée au domicile", 1155: "Situation des locaux",
      1195: "Numéro de lot", 1233: "Précédent occupant", 1272: "Superficie totale"}
P2 = {67: "Propriétaire", 157: "Locataire", 225: "Sous-locataire", 315: "Domiciliation commerciale",
      390: "Domiciliation à titre gratuit", 438: "Précisions", 478: "Autres locataires", 525: "Places de parking",
      765: "Option pour l'IS", 840: "Membre d'une SCM", 882: "Précisions SCM", 903: "Chambre de métiers", 980: "Autres informations"}

if __name__ == "__main__":
    recto = [(170, 40, "SCHEMA D'ESSAI DU QUESTIONNAIRE 751-SD"), (170, 55, "Ceci n'est pas le formulaire officiel")]
    recto += [(26, round(y * S), t) for y, t in P1.items()]
    verso = [(26, round(y * S), t) for y, t in P2.items()]
    pdf_texte([recto, verso], "formulaire-schema-pdf.txt")
    pdf_texte([recto], "formulaire-recto-seul-pdf.txt")
