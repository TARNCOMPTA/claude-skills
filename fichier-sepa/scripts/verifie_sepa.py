#!/usr/bin/env python3
"""Relit un fichier SEPA (virements pain.001 ou prélèvements pain.008), quel que soit le logiciel qui l'a produit.

Usage : python verifie_sepa.py FICHIER.xml [--liste] [--date JJ/MM/AAAA]
Recompte les opérations et les totaux, contrôle IBAN, ICS, références, caractères, dates, mandats et doublons.
Code de sortie : 0 rien à corriger, 1 au moins une erreur, 2 ce n'est pas un fichier SEPA lisible.
"""
import argparse
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import regles_sepa as regles

CONNUES = {"pain.001.001.03", "pain.001.001.09", "pain.008.001.02", "pain.008.001.08"}


class Invalide(Exception):
    """Fichier illisible ou qui n'est pas un fichier SEPA."""


def lire_xml(chemin):
    """Rend le contenu du fichier : genre, version, en-tête, lots et opérations."""
    try:
        octets = Path(chemin).read_bytes()
    except OSError:
        raise Invalide(f"fichier introuvable : {chemin}") from None
    if b"<!DOCTYPE" in octets or b"<!ENTITY" in octets:
        raise Invalide("fichier XML avec une déclaration DOCTYPE, interdite dans un fichier bancaire")
    try:
        racine = ET.fromstring(octets)
    except (ET.ParseError, ValueError, LookupError):
        raise Invalide(f"{Path(chemin).name} n'est pas un fichier XML") from None
    m = re.fullmatch(r"\{urn:iso:std:iso:20022:tech:xsd:(pain\.00[18]\.001\.\d\d)\}Document", racine.tag)
    if not m:
        raise Invalide(f"{Path(chemin).name} n'est pas un fichier SEPA de virements (pain.001) ou de prélèvements (pain.008)")
    for n in racine.iter():
        n.tag = n.tag.split("}")[-1]
    virement = m[1].startswith("pain.001")

    def t(n, chemin_xml):
        return (n.findtext(chemin_xml) or "").strip() if n is not None else ""

    def dec(v):
        try:
            return Decimal(v)
        except InvalidOperation:
            return None
    corps = racine[0] if len(racine) else racine
    e = corps.find("GrpHdr")
    moi, lui, tx = ("Dbtr", "Cdtr", "CdtTrfTxInf") if virement else ("Cdtr", "Dbtr", "DrctDbtTxInf")
    d = {"genre": "virement" if virement else "prelevement", "version": m[1], "fichier": Path(chemin).name, "id": t(e, "MsgId"), "creation": t(e, "CreDtTm"),
         "nombre": t(e, "NbOfTxs"), "total": dec(t(e, "CtrlSum")) if t(e, "CtrlSum") else None, "lots": [], "ordres": []}
    for p in corps.findall("PmtInf"):
        jour = t(p, "ReqdExctnDt/Dt") or t(p, "ReqdExctnDt") or t(p, "ReqdColltnDt")
        lot = {"id": t(p, "PmtInfId"), "date": jour, "nom": t(p, f"{moi}/Nm"), "iban": t(p, f"{moi}Acct/Id/IBAN"), "nombre": t(p, "NbOfTxs"), "total": dec(t(p, "CtrlSum")) if t(p, "CtrlSum") else None,
               "ics": t(p, "CdtrSchmeId/Id/PrvtId/Othr/Id"), "sequence": t(p, "PmtTpInf/SeqTp"), "mandat": t(p, "PmtTpInf/LclInstrm/Cd"),
               "bic": t(p, f"{moi}Agt/FinInstnId/BICFI") or t(p, f"{moi}Agt/FinInstnId/BIC"), "nature": t(p, "PmtTpInf/CtgyPurp/Cd")}
        d["lots"].append(lot)
        lot["ordres"] = []
        for x in p.findall(tx):
            montant = x.find("Amt/InstdAmt" if virement else "InstdAmt")
            mdt = x.find("DrctDbtTx/MndtRltdInf")
            o = {"reference": t(x, "PmtId/EndToEndId"), "montant": dec(montant.text or "") if montant is not None else None, "devise": montant.get("Ccy") if montant is not None else None,
                 "nom": t(x, f"{lui}/Nm"), "iban": t(x, f"{lui}Acct/Id/IBAN"), "libelle": " ".join((u.text or "").strip() for u in x.findall("RmtInf/Ustrd")),
                 "bic": t(x, f"{lui}Agt/FinInstnId/BICFI") or t(x, f"{lui}Agt/FinInstnId/BIC"), "ville": t(x, f"{lui}/PstlAdr/TwnNm"), "pays": t(x, f"{lui}/PstlAdr/Ctry"),
                 "adresse_libre": bool(x.findall(f"{lui}/PstlAdr/AdrLine")), "date": jour, "sequence": lot["sequence"] or t(x, "PmtTpInf/SeqTp"),
                 "rum": t(mdt, "MndtId") if mdt is not None else None, "signature": t(mdt, "DtOfSgntr"),
                 "change": t(mdt, "AmdmntInfDtls/OrgnlDbtrAcct/Id/Othr/Id") == "SMNDA" or bool(t(mdt, "AmdmntInfDtls/OrgnlDbtrAcct/Id/IBAN"))}
            lot["ordres"].append(o)
            d["ordres"].append(o)
    return d


def _jour(v):
    try:
        return date.fromisoformat(v[:10])
    except ValueError:
        return None


def verifier(d, aujourdhui):
    """Rend (erreurs, remarques) sur un fichier lu par lire_xml."""
    err, rem = [], []
    if d["version"] not in CONNUES:
        rem.append(f"Version {d['version']} peu courante en France : vérifier que la banque l'accepte.")
    if not d["ordres"]:
        err.append("aucune opération dans le fichier")
    somme = sum(o["montant"] or 0 for o in d["ordres"])
    for qui, x, n, s in [("fichier", d, len(d["ordres"]), somme)] + [(f"lot {l['id']}", l, len(l["ordres"]), sum(o["montant"] or 0 for o in l["ordres"])) for l in d["lots"]]:
        if x["nombre"] != str(n):
            (err if x["nombre"] else rem).append(f"{qui} : {x['nombre'] or 'nombre non'} annoncé(es), {n} opération(s) trouvée(s)")
        if x["total"] != s:
            (err if x["total"] is not None else rem).append(f"{qui} : total annoncé {x['total'] if x['total'] is not None else 'absent'}, total réel {s}")
    e = regles.erreur_reference(d["id"], "identifiant du message") if d["id"] else "identifiant du message absent"
    if e:
        err.append(e)
    for l in d["lots"]:
        nom = f"lot {l['id']}"
        e = regles.erreur_iban(l["iban"])
        if e:
            err.append(f"{nom}, émetteur : {e}")
        if not l["nom"]:
            err.append(f"{nom} : nom de l'émetteur absent")
        jour = _jour(l["date"])
        if not jour:
            err.append(f"{nom} : date absente ou illisible ({l['date']})")
        elif jour < aujourdhui:
            rem.append(f"{nom} : date passée ({jour:%d/%m/%Y})")
        elif not regles.ouvre(jour):
            rem.append(f"{nom} : le {jour:%d/%m/%Y} n'est pas un jour bancaire")
        if d["genre"] == "prelevement":
            e = regles.erreur_ics(l["ics"])
            if e:
                err.append(f"{nom} : {e}")
            if l["mandat"] not in ("CORE", "B2B"):
                err.append(f"{nom} : type de prélèvement absent ou inconnu ({l['mandat']})")
    for n, o in enumerate(d["ordres"], 1):
        nom = f"opération {n} ({o['nom'] or 'sans nom'})"
        controles = [regles.erreur_iban(o["iban"]), None if o["nom"] else "nom absent", regles.erreur_reference(o["reference"]) if o["reference"] else "référence de bout en bout absente",
                     None if o["devise"] == "EUR" else f"devise {o['devise']} au lieu de EUR",
                     None if o["montant"] is not None and 0 < o["montant"] <= Decimal(str(regles.MONTANT_MAX)) and o["montant"] == round(o["montant"], 2) else f"montant invalide ({o['montant']})",
                     "nom de plus de 70 caractères" if len(o["nom"]) > 70 else None, "libellé de plus de 140 caractères" if len(o["libelle"]) > 140 else None]
        if o["iban"][:2] in regles.HORS_EEE and not (o["bic"] and o["pays"]):
            controles.append("banque hors Espace économique européen : BIC et adresse obligatoires")
        if d["genre"] == "prelevement":
            controles += [regles.erreur_reference(o["rum"], "RUM") if o["rum"] else "RUM absente", None if _jour(o["signature"]) else "date de signature du mandat absente",
                          None if o["sequence"] in ("RCUR", "FRST", "OOFF", "FNAL") else f"séquence absente ou inconnue ({o['sequence']})"]
        err += [f"{nom} : {c}" for c in controles if c]
        speciaux = sorted({c for c in o["nom"] + o["libelle"] if not regles.ADMIS.fullmatch(c)})
        if speciaux:
            rem.append(f"{nom} : caractères que la banque peut refuser ou remplacer ({' '.join(speciaux)})")
        if o["adresse_libre"] and not o["ville"]:
            rem.append(f"{nom} : adresse sans ville séparée, format appelé à disparaître")
    for (iban, montant, libelle), n in Counter((o["iban"], o["montant"], o["libelle"]) for o in d["ordres"]).items():
        if n > 1:
            rem.append(f"doublon probable : {n} fois {regles.euros(montant or 0)} vers {regles.groupe(iban)}, « {libelle} »")
    return err, rem


def main():
    p = argparse.ArgumentParser(description="Contrôle un fichier SEPA de virements ou de prélèvements.")
    p.add_argument("fichier")
    p.add_argument("--liste", action="store_true", help="affiche toutes les opérations")
    p.add_argument("--date", help="date du jour à retenir, JJ/MM/AAAA")
    a = p.parse_args()
    try:
        jour = datetime.strptime(a.date, "%d/%m/%Y").date() if a.date else date.today()
        d = lire_xml(a.fichier)
    except (ValueError, Invalide) as e:
        print(f"Contrôle impossible : {e}." if isinstance(e, Invalide) else "Contrôle impossible : date attendue au format JJ/MM/AAAA.")
        sys.exit(2)
    err, rem = verifier(d, jour)
    print(f"{d['fichier']} : {len(d['ordres'])} {'virement' if d['genre'] == 'virement' else 'prélèvement'}{'s' if len(d['ordres']) > 1 else ''}, total {regles.euros(sum(o['montant'] or 0 for o in d['ordres']))}, format {d['version']}")
    for l in d["lots"]:
        print(f"  Lot du {l['date']} : {len(l['ordres'])} opération{'s' if len(l['ordres']) > 1 else ''}, compte {regles.groupe(l['iban'])}, {l['nom']}" + (f", {l['mandat']} {l['sequence']}" if l["ics"] else ""))
    if a.liste:
        for o in d["ordres"]:
            print(f"    {regles.euros(o['montant'] or 0):>16}  {regles.groupe(o['iban']):<34}  {o['nom']}  {o['libelle']}")
    for titre, l in (("À corriger", err), ("À vérifier", rem)):
        if l:
            print(f"{titre} : {len(l)}")
            print("\n".join("  - " + x for x in l))
    if not err:
        print("Aucune erreur trouvée." + ("" if rem else " Rien à vérifier."))
    sys.exit(1 if err else 0)


if __name__ == "__main__":
    main()
