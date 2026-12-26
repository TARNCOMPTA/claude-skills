#!/usr/bin/env python3
"""Prépare la reprise d'un dossier d'expertise comptable : courriers Word et liste des documents à récupérer.

Usage : python reprise.py reprise.json [-o dossier]     crée les courriers utiles et la liste Excel
        python reprise.py --modele                      affiche un modèle de fichier à remplir
Code de sortie : 0 fichiers créés, 2 refusé (rien n'est écrit).
"""
import argparse
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

from documents import liste
from lettres import ecrire

MODELE = {
    "cabinet": {"nom": "CABINET EXEMPLE", "adresse": "1 rue des Exemples", "code_postal": "81000", "ville": "Albi", "signataire": "Camille Exemple", "qualite": "Expert-comptable",
                "email": "contact@exemple.fr", "telephone": "", "conseil_regional": "Occitanie"},
    "confrere": {"nom": "CABINET PRÉCÉDENT", "contact": "", "adresse": "2 rue des Exemples", "code_postal": "81000", "ville": "Albi"},
    "client": {"nom": "SARL EXEMPLE", "siren": "123456782", "adresse": "3 rue des Exemples", "code_postal": "81000", "ville": "Albi", "representant": "Alix Modèle", "qualite": "Gérance"},
    "date": "14/11/2025", "reponse_avant": "05/12/2025", "premier_exercice": "01/01/2026", "mission": "la présentation des comptes annuels",
    "honoraires": "inconnu", "profil": ["is", "tva", "salaries"],
    "resiliation": {"date_effet": "31/12/2025", "preavis_verifie": False, "date_lettre_mission": ""},
    "relance_du": "",
}
HONORAIRES = ("inconnu", "regles", "impayes", "contestes")
PROFILS = {"is": "impôt sur les sociétés", "ir": "impôt sur le revenu", "bnc": "profession libérale", "tva": "TVA", "salaries": "salariés", "immobilisations": "immobilisations", "emprunts": "emprunts ou crédit-bail",
           "stock": "stock", "sci": "société civile immobilière", "association": "association", "agricole": "exploitation agricole", "groupe": "groupe ou holding"}
OBLIGATOIRES = {"cabinet": ["nom", "adresse", "code_postal", "ville", "signataire", "qualite"], "confrere": ["nom", "adresse", "code_postal", "ville"], "client": ["nom", "adresse", "code_postal", "ville", "representant"]}


class Refus(Exception):
    pass


def lire(chemin):
    try:
        d = json.loads(Path(chemin).read_text(encoding="utf-8"))
        if not isinstance(d, dict):
            raise ValueError("un objet JSON est attendu")
    except FileNotFoundError:
        raise Refus(f"fichier introuvable : {chemin}. Modèle à remplir : --modele") from None
    except (ValueError, UnicodeDecodeError) as e:
        raise Refus(f"fichier JSON illisible : {e}") from None
    err = []
    for bloc, champs in OBLIGATOIRES.items():
        b = d.get(bloc)
        if not isinstance(b, dict):
            err.append(f"bloc « {bloc} » absent")
            continue
        err += [f"{bloc}.{c} absent" for c in champs if not str(b.get(c) or "").strip()]
    siren = re.sub(r"\D", "", str((d.get("client") or {}).get("siren") or ""))
    if siren and (len(siren) != 9 or sum(sum(divmod(int(c) * (1 + i % 2), 10)) for i, c in enumerate(reversed(siren))) % 10):
        err.append(f"client.siren faux ({siren}) : la clé de contrôle ne correspond pas")
    dates = {}
    for c in ("date", "reponse_avant", "premier_exercice", "relance_du"):
        v = str(d.get(c) or "").strip()
        if not v:
            if c != "relance_du":
                err.append(f"{c} absent (JJ/MM/AAAA)")
            continue
        try:
            dates[c] = datetime.strptime(v, "%d/%m/%Y").date()
        except ValueError:
            err.append(f"{c} : écrire JJ/MM/AAAA ({v})")
    if "date" in dates and "reponse_avant" in dates and dates["reponse_avant"] <= dates["date"]:
        err.append("reponse_avant doit être après la date du courrier")
    if "date" in dates and "relance_du" in dates and dates["relance_du"] >= dates["date"]:
        err.append("relance_du est la date du premier courrier : elle doit précéder la date du jour")
    if d.get("honoraires") not in HONORAIRES:
        err.append(f"honoraires : {', '.join(HONORAIRES)}")
    if not str(d.get("mission") or "").strip():
        err.append("mission absente, par exemple « la présentation des comptes annuels »")
    inconnus = [p for p in d.get("profil") or [] if p not in PROFILS]
    if inconnus or not d.get("profil"):
        err.append(f"profil : choisir parmi {', '.join(PROFILS)}" + (f" ; inconnu : {', '.join(map(str, inconnus))}" if inconnus else ""))
    r = d.get("resiliation")
    if r:
        try:
            r["effet"] = datetime.strptime(str(r.get("date_effet")), "%d/%m/%Y").date()
            if "date" in dates and r["effet"] < dates["date"]:
                err.append("resiliation.date_effet : elle précède la date du courrier")
        except ValueError:
            err.append("resiliation.date_effet : écrire JJ/MM/AAAA")
    if err:
        raise Refus(f"{len(err)} information(s) à corriger\n  - " + "\n  - ".join(err))
    d["dates"] = dates
    d["client"]["siren"] = f"{siren[:3]} {siren[3:6]} {siren[6:]}" if siren else ""
    return d


def court(nom):
    t = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-")[:40] or "client"


def main():
    p = argparse.ArgumentParser(description="Courriers et liste de documents pour reprendre un dossier à un confrère.")
    p.add_argument("json", nargs="?")
    p.add_argument("--modele", action="store_true", help="affiche un fichier modèle à remplir")
    p.add_argument("-o", "--sortie", default="reprise")
    a = p.parse_args()
    if a.modele:
        print(json.dumps(MODELE, ensure_ascii=False, indent=1))
        return 0
    if not a.json:
        p.error("indiquer le fichier JSON, ou --modele")
    try:
        d = lire(a.json)
    except Refus as e:
        print(f"Aucun fichier créé : {e}.")
        return 2
    sortie = Path(a.sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    nom = court(d["client"]["nom"])
    crees = ecrire(d, sortie, nom)
    n = liste(d, sortie / f"documents-{nom}.xlsx", PROFILS)
    print(f"Reprise du dossier {d['client']['nom']} : {len(crees)} courrier(s) et une liste de {n} documents.")
    for f, quoi in crees:
        print(f"  {f.name} : {quoi}")
    print(f"  documents-{nom}.xlsx : documents à récupérer et contrôles à la réception")
    points = []
    if d["honoraires"] == "inconnu":
        points.append("Honoraires du confrère : situation inconnue. Attendre sa réponse avant de commencer la mission.")
    if d["honoraires"] == "impayes":
        points.append("Honoraires impayés : saisir le conseil régional et faire les réserves au client avant de commencer.")
    if d["honoraires"] == "contestes":
        points.append("Honoraires contestés : proposer par écrit la conciliation au client.")
    r = d.get("resiliation")
    if r and not d["dates"].get("relance_du") and not r.get("preavis_verifie"):
        points.append("Lettre de résiliation : le préavis de l'ancienne lettre de mission n'est pas vérifié. La lire avant l'envoi.")
    if not r and not d["dates"].get("relance_du"):
        points.append("Pas de lettre de résiliation demandée : vérifier que le client a bien mis fin à la mission précédente.")
    points.append("Courriers à relire et à signer. Rien n'est envoyé.")
    print("\nÀ vérifier\n" + "\n".join(f"  - {x}" for x in points))
    return 0


if __name__ == "__main__":
    sys.exit(main())
