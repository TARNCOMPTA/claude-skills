#!/usr/bin/env python3
"""
Générateur d'attestations — format PDF (modèle personnalisable).

Produit une attestation d'expert-comptable :
accent bordeaux #8d1f4f, titre « Attestation » en Fraunces,
texte en Inter, en-tête logo + coordonnées, encadré bénéficiaire,
sections à pastille, bloc signature et pied de page légal.

Personnalisez le dictionnaire CABINET ci-dessous avec vos coordonnées,
et déposez votre logo (assets/logo.png) et votre signature
(assets/signature.png) — voir assets/LISEZMOI.md. Sans ces images, le
document se génère quand même (nom du cabinet en toutes lettres à la place).

Usage :
    python generate_attestation.py <config.json> <sortie.pdf>

Le schéma JSON est documenté dans references/structure_config.md.
"""

import sys
import json
import html
import re
from pathlib import Path
from datetime import datetime, date

from weasyprint import HTML

SCRIPT_DIR = Path(__file__).resolve().parent
ASSETS = SCRIPT_DIR.parent / "assets"
FONTS = ASSETS / "fonts"
STYLE_CSS = SCRIPT_DIR / "style.css"

# ---------------------------------------------------------------------------
# Constantes cabinet (charte figée — ne pas mettre dans le JSON)
# ---------------------------------------------------------------------------
ACCENT_DEFAULT = "#8d1f4f"

# ⚠️ Remplacez ces valeurs d'exemple par les coordonnées de VOTRE cabinet.
CABINET = {
    "nom": "VOTRE CABINET",
    "qualite": "Expertise comptable & Conseil",
    "adresse": "0 rue de l'Exemple",
    "cp": "00000 VOTRE VILLE",
    "tel": "Tél. 00 00 00 00 00",
    "email": "contact@votre-cabinet.fr",
    "siret": "000 000 000 00000",
}
SIGNATAIRE_DEFAUT = "Prénom NOM"
NUMERO_ORDRE_DEFAUT = "0000000000"
QUALITE_SIGNATAIRE = "Expert-comptable"

LEGAL_LINE1 = (
    "{nom} — {qualite}, membre de l'Ordre des Experts-Comptables — "
    "SIRET {siret}."
)
LEGAL_LINE2 = (
    "Document établi conformément aux normes professionnelles. La responsabilité "
    "de l'expert-comptable est limitée aux travaux qui lui ont été confiés et aux "
    "documents qui lui ont été remis. Toute reproduction partielle est interdite "
    "sans autorisation."
)

MENTION_FINALE_DEFAUT = (
    "La présente attestation est établie à la demande de l'intéressé(e) pour servir "
    "et valoir ce que de droit, sur la base des éléments comptables qui m'ont été "
    "communiqués."
)

MOIS_FR = ["", "janvier", "février", "mars", "avril", "mai", "juin", "juillet",
           "août", "septembre", "octobre", "novembre", "décembre"]


# ---------------------------------------------------------------------------
# Utilitaires
# ---------------------------------------------------------------------------
def esc(s):
    return html.escape("" if s is None else str(s))


def typo_fr(s):
    """Espaces fines insécables avant ; : ! ? et regroupement des milliers déjà fait en amont."""
    if not s:
        return ""
    s = re.sub(r"\s+([;:!?])", "\u202f\\1", str(s))
    return s


def fmt_date_fr(value):
    """ISO 'AAAA-MM-JJ' → '26 juin 2025'. Laisse tel quel si déjà littéral."""
    if not value:
        return ""
    if isinstance(value, (datetime, date)):
        d = value
    else:
        try:
            d = datetime.strptime(str(value)[:10], "%Y-%m-%d")
        except ValueError:
            return str(value)
    return f"{d.day} {MOIS_FR[d.month]} {d.year}"


def file_url(p: Path) -> str:
    return p.resolve().as_uri()


# ---------------------------------------------------------------------------
# Rendu des sections optionnelles
# ---------------------------------------------------------------------------
def render_section(sec):
    titre = esc(sec.get("titre", ""))
    typ = sec.get("type", "text")
    label = (
        f'<div class="section-label"><span class="dot"></span>'
        f'<span class="txt">{titre}</span></div>'
    ) if titre else ""

    if typ == "text":
        contenu = typo_fr(esc(sec.get("contenu", "")))
        return label + f'<div class="body-text">{contenu}</div>'

    if typ == "rows":
        items = ""
        for ln in sec.get("lignes", []):
            k = typo_fr(esc(ln.get("libelle", "")))
            v = esc(ln.get("valeur", ""))
            items += f'<div class="row"><span class="k">{k}</span><span class="v">{v}</span></div>'
        return label + f'<div class="rows">{items}</div>'

    if typ == "table":
        entetes = sec.get("entetes", [])
        thead = "".join(f"<th>{esc(h)}</th>" for h in entetes)
        body = ""
        for row in sec.get("lignes", []):
            tds = ""
            for i, cell in enumerate(row):
                # dernière colonne = valeur numérique mise en avant
                cls = ' class="num"' if i == len(row) - 1 and len(row) > 1 else ""
                tds += f"<td{cls}>{esc(cell)}</td>"
            body += f"<tr>{tds}</tr>"
        return label + (
            f'<table class="data"><thead><tr>{thead}</tr></thead>'
            f"<tbody>{body}</tbody></table>"
        )

    return label


# ---------------------------------------------------------------------------
# Construction du document
# ---------------------------------------------------------------------------
def build_html(cfg):
    accent = cfg.get("accent", ACCENT_DEFAULT)
    signataire = cfg.get("soussigne_nom", SIGNATAIRE_DEFAUT)
    num_ordre = cfg.get("numero_ordre", NUMERO_ORDRE_DEFAUT)

    benef = cfg.get("beneficiaire", {})
    benef_nom = esc(benef.get("nom", ""))
    benef_siren = esc(benef.get("siren", ""))
    benef_adresse = esc(benef.get("adresse", ""))

    objet = typo_fr(esc(cfg.get("objet", "")))
    mention = typo_fr(esc(cfg.get("mention_finale", MENTION_FINALE_DEFAUT)))

    fait_a = esc(cfg.get("fait_a", "Votre Ville"))
    fait_le = esc(fmt_date_fr(cfg.get("fait_le", date.today().isoformat())))

    sections_html = "".join(render_section(s) for s in cfg.get("sections", []))

    css = STYLE_CSS.read_text(encoding="utf-8").replace("FONT_DIR", file_url(FONTS).rstrip("/"))

    # Logo et signature optionnels : le modèle fonctionne sans (chacun ajoute
    # les siens dans assets/). Voir assets/LISEZMOI.md.
    logo_path = ASSETS / "logo.png"
    if logo_path.exists():
        logo_html = f'<img class="logo" src="{file_url(logo_path)}" alt="{esc(CABINET["nom"])}">'
    else:
        logo_html = f'<div class="logo-placeholder">{esc(CABINET["nom"])}</div>'

    sig_path = ASSETS / "signature.png"
    if sig_path.exists():
        sig_html = f'<div class="sign-img-wrap"><img src="{file_url(sig_path)}" alt="Signature"></div>'
    else:
        sig_html = '<div class="sign-img-wrap"></div>'

    # carte bénéficiaire (affichée seulement si renseignée)
    benef_block = ""
    if benef_nom or benef_siren or benef_adresse:
        cells = (
            f'<div class="full"><span class="lbl">Dénomination / Nom</span>'
            f'<div class="val">{benef_nom or "—"}</div></div>'
        )
        if benef_siren:
            cells += (
                f'<div class="half"><span class="lbl">SIREN / SIRET</span>'
                f'<div class="val">{benef_siren}</div></div>'
            )
        if benef_adresse:
            cells += (
                f'<div class="half"><span class="lbl">Adresse</span>'
                f'<div class="val">{benef_adresse}</div></div>'
            )
        benef_block = f"""
        <div class="card">
          <div class="section-label"><span class="dot"></span>
            <span class="txt">Bénéficiaire / Client</span></div>
          <div class="grid">{cells}</div>
        </div>"""

    objet_block = ""
    if objet:
        objet_block = (
            '<div class="section-label"><span class="dot"></span>'
            "<span class=\"txt\">Objet de l'attestation</span></div>"
            f'<div class="body-text">{objet}</div>'
        )

    legal = (
        esc(LEGAL_LINE1.format(
            nom=CABINET["nom"], qualite=CABINET["qualite"], siret=CABINET["siret"]
        ))
        + "<br>"
        + esc(LEGAL_LINE2)
    )

    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8">
<style>{css}
:root {{ --accent: {accent}; }}</style></head>
<body>
<div class="page">

  <header>
    {logo_html}
    <div class="contact">
      <div>{esc(CABINET['adresse'])}</div>
      <div>{esc(CABINET['cp'])}</div>
      <div>{esc(CABINET['tel'])}</div>
      <div>{esc(CABINET['email'])}</div>
      <div class="siret">SIRET {esc(CABINET['siret'])}</div>
    </div>
  </header>

  <div class="title-row">
    <div>
      <div class="eyebrow">Expertise comptable</div>
      <h1 class="doc-title">Attestation</h1>
    </div>
  </div>
  <div class="accent-bar"></div>

  <main>
    <p class="intro">
      Je soussigné(e), <strong>{esc(signataire)}</strong>, agissant en qualité
      d'expert-comptable inscrit(e) au Tableau de l'Ordre des Experts-Comptables
      sous le n°&nbsp;<strong>{esc(num_ordre)}</strong>, atteste que&nbsp;:
    </p>

    {benef_block}
    {objet_block}
    {sections_html}

    <p class="disclaimer">{mention}</p>
  </main>

  <section class="signature">
    <div class="fields">
      <div><span class="lbl">Fait à</span><div class="val">{fait_a}</div></div>
      <div><span class="lbl">Le</span><div class="val">{fait_le}</div></div>
    </div>
    <div class="sign-block">
      <span class="lbl">Signature et cachet</span>
      {sig_html}
      <div class="signer">{esc(signataire)}<small>{QUALITE_SIGNATAIRE} — {esc(CABINET['nom'])}</small></div>
    </div>
  </section>

  <footer>
    <div class="legal-box"><p>{legal}</p></div>
  </footer>

</div>
</body></html>"""


def main():
    if len(sys.argv) != 3:
        print("Usage: python generate_attestation.py <config.json> <sortie.pdf>")
        sys.exit(1)
    cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = Path(sys.argv[2])
    doc = build_html(cfg)
    HTML(string=doc, base_url=str(SCRIPT_DIR)).write_pdf(str(out))
    print(f"PDF généré : {out}")


if __name__ == "__main__":
    main()
