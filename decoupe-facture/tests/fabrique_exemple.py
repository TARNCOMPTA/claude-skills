#!/usr/bin/env python3
"""Fabrique les pièces d'essai du skill : trois pièces fictives sur une même page.

    python3 tests/fabrique_exemple.py        (depuis le dossier du skill)

Écrit tests/scan-exemple.png et tests/scan-exemple-pdf.txt, un PDF rédigé en texte
simple pour rester lisible et contrôlable. Aucune société ni montant réels.
"""
import os

from PIL import Image, ImageDraw, ImageFont

ICI = os.path.dirname(os.path.abspath(__file__))
PIECES = [
    ("BOULANGERIE EXEMPLE", ["1 rue Fictive 00000 VILLE", "15/01/2026  08:12", "", "2 BAGUETTES        2,40",
                             "1 TARTE           18,00", "", "TOTAL TTC EUR     20,40", "CB               20,40"]),
    ("STATION EXEMPLE", ["Route Fictive 00000 VILLE", "16/01/2026  18:40", "", "GAZOLE  35,20 L", "PRIX/L   1,650", "",
                         "TOTAL TTC EUR     58,08"]),
    ("PAPETERIE EXEMPLE", ["FACTURE F-0042", "17/01/2026", "", "RAMETTES A4 x5    24,50", "STYLOS x10         8,00",
                           "HT                32,50", "TVA 20 %           6,50", "", "TOTAL TTC EUR     39,00"]),
]


def ticket(titre, lignes, l=520, h=560):
    img = Image.new("RGB", (l, h), "#fdfdfb")
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, l - 1, h - 1), outline="#c9c9c4", width=2)
    d.text((28, 26), titre, font=ImageFont.load_default(34), fill="#1c1c1c")
    for i, t in enumerate(lignes):
        d.text((28, 92 + i * 46), t, font=ImageFont.load_default(27), fill="#2b2b2b")
    return img


def scan():
    page = Image.new("RGB", (1240, 1754), "#e9e9e6")
    t = [ticket(*p) for p in PIECES]
    page.paste(t[0], (60, 70))
    # Ticket posé de travers sur la vitre
    page.paste(t[1].rotate(-7, expand=True, fillcolor="#e9e9e6", resample=Image.BICUBIC), (640, 60))
    # Facture posée à l'envers
    page.paste(t[2].rotate(180), (200, 900))
    page.convert("P", palette=Image.ADAPTIVE, colors=32).save(os.path.join(ICI, "scan-exemple.png"), optimize=True)


def pdf_texte(pages, chemin):
    """PDF 1.4 minimal, tout en ASCII : chaque page est une liste de commandes de dessin."""
    objets = ["<< /Type /Catalog /Pages 2 0 R >>",
              f"<< /Type /Pages /Count {len(pages)} /Kids [{' '.join(f'{4 + 2 * i} 0 R' for i in range(len(pages)))}] >>",
              "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    for i, contenu in enumerate(pages):
        flux = "\n".join(contenu)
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
    with open(chemin, "w", encoding="ascii", newline="") as f:
        f.write(texte)


if __name__ == "__main__":
    scan()
    dessin = []
    for k, (titre, lignes) in enumerate(PIECES[:2]):
        x, y = 40, 780 - k * 400
        dessin += [f"{x} {y - 300} 260 330 re S", f"BT /F1 16 Tf {x + 14} {y} Td ({titre}) Tj ET"]
        dessin += [f"BT /F1 11 Tf {x + 14} {y - 30 - 24 * i} Td ({t}) Tj ET" for i, t in enumerate(lignes) if t]
    pdf_texte([dessin], os.path.join(ICI, "scan-exemple-pdf.txt"))
