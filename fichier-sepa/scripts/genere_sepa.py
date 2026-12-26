#!/usr/bin/env python3
"""Fabrique un fichier SEPA de virements ou de prélèvements à partir d'un tableau, avec un récapitulatif PDF.

Usage :
  python genere_sepa.py virement TABLEAU --nom "Société X" --iban FR76… --date 05/01/2026 -o sortie
  python genere_sepa.py prelevement TABLEAU --nom "Société X" --iban FR76… --ics FR72ZZZ123456 --date 05/01/2026 -o sortie
Format : pain.001.001.09 et pain.008.001.08, ou les versions 2009 avec --version 2009.
Code de sortie : 0 fichier créé (lire les points à vérifier), 2 refusé, aucun fichier créé.
"""
import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import regles_sepa as regles
from lecture_tableau import Refus, lire, lit_date, lit_montant, norme
from verifie_sepa import Invalide, lire_xml, verifier

VERSIONS = {("virement", "2019"): "pain.001.001.09", ("virement", "2009"): "pain.001.001.03",
            ("prelevement", "2019"): "pain.008.001.08", ("prelevement", "2009"): "pain.008.001.02"}
PAYS = {"FRANCE": "FR", "BELGIQUE": "BE", "SUISSE": "CH", "LUXEMBOURG": "LU", "ALLEMAGNE": "DE", "ESPAGNE": "ES", "ITALIE": "IT", "PORTUGAL": "PT", "PAYS BAS": "NL",
        "ROYAUME UNI": "GB", "IRLANDE": "IE", "MONACO": "MC", "AUTRICHE": "AT", "POLOGNE": "PL", "ANDORRE": "AD"}
OUI, NON = {"oui", "o", "x", "1", "vrai", "true", "yes"}, {"non", "n", "0", "faux", "false", "no"}


def texte(v):
    """Contenu d'une cellule en texte : 81000.0 devient 81000."""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v if v is not None else "").strip()


def prepare(brut, genre, date_defaut, aujourdhui):
    """Transforme une ligne du tableau en ordre contrôlé. Rend (ordre, erreurs, remarques)."""
    err, rem = [], []
    o = {"ligne": brut["ligne"], "nom_source": texte(brut.get("nom"))}
    o["nom"] = regles.nettoie(o["nom_source"])
    if not o["nom"]:
        err.append("nom absent")
    if len(o["nom"]) > 70:
        o["nom"] = o["nom"][:70].strip()
        rem.append("nom coupé à 70 caractères")
    o["iban"] = regles.serre(brut.get("iban"))
    e = regles.erreur_iban(o["iban"])
    if e:
        err.append(e)
    elif regles.cle_rib_fausse(o["iban"]):
        rem.append("la clé RIB de cet IBAN est fausse : le redemander")
    o["bic"] = regles.serre(brut.get("bic"))
    if o["bic"] and not regles.bic_valide(o["bic"]):
        err.append(f"BIC invalide ({o['bic']})")
    try:
        o["montant"] = lit_montant(brut.get("montant"))
        if not Decimal("0.01") <= o["montant"] <= Decimal(str(regles.MONTANT_MAX)):
            err.append(f"montant hors limites ({o['montant']})")
    except ValueError as ex:
        o["montant"] = Decimal(0)
        err.append(str(ex))
    o["libelle"] = regles.nettoie(texte(brut.get("libelle")))
    if len(o["libelle"]) > 140:
        o["libelle"] = o["libelle"][:140].strip()
        rem.append("libellé coupé à 140 caractères")
    o["reference"] = re.sub("/{2,}", "/", regles.nettoie(texte(brut.get("reference")))).strip("/ ")
    e = regles.erreur_reference(o["reference"])
    if e:
        err.append(e)
    try:
        o["date"] = lit_date(brut["date"]) if brut.get("date") else date_defaut
        if not o["date"]:
            err.append("date absente : remplir la colonne Date ou donner --date")
        elif o["date"] < aujourdhui:
            err.append(f"date passée ({o['date']:%d/%m/%Y})")
        elif genre == "prelevement" and o["date"] <= aujourdhui:
            err.append("un prélèvement se remet au plus tard la veille de l'échéance")
    except ValueError as ex:
        o["date"] = None
        err.append(str(ex))
    # Adresse
    pays = norme(texte(brut.get("pays"))).upper()
    o["pays"] = PAYS.get(pays, pays)
    o["rue"], o["cp"], o["ville"] = (regles.nettoie(texte(brut.get(c)))[:n] for c, n in (("rue", 70), ("code_postal", 16), ("ville", 35)))
    if o["ville"] and not o["pays"] and re.fullmatch(r"\d{4,5}", o["cp"]) and o["iban"][:2] == "FR":
        o["pays"] = "FR"
    if o["pays"] == "FR" and re.fullmatch(r"\d{4}", o["cp"]):
        o["cp"] = "0" + o["cp"]  # zéro de tête perdu par Excel
    if o["pays"] and not re.fullmatch("[A-Z]{2}", o["pays"]):
        err.append(f"pays à donner en deux lettres ({texte(brut.get('pays'))})")
    if o["iban"][:2] in regles.HORS_EEE:
        manque = [n for n, v in (("BIC", o["bic"]), ("ville", o["ville"]), ("pays", o["pays"])) if not v]
        if manque:
            err.append(f"banque hors Espace économique européen ({o['iban'][:2]}) : il manque {', '.join(manque)}")
    if (o["rue"] or o["cp"] or o["ville"]) and not (o["ville"] and o["pays"]):
        rem.append("adresse non transmise : il faut au moins la ville et le pays")
        o["rue"] = o["cp"] = o["ville"] = o["pays"] = ""
    if not o["ville"]:
        o["pays"] = ""
    if genre == "prelevement":
        o["rum"] = texte(brut.get("rum"))
        e = regles.erreur_reference(o["rum"], "RUM") if o["rum"] else "référence du mandat (RUM) absente"
        if e:
            err.append(e)
        try:
            o["signature"] = lit_date(brut["date_signature"]) if brut.get("date_signature") else None
            if not o["signature"]:
                err.append("date de signature du mandat absente")
            elif o["signature"] > aujourdhui:
                err.append(f"mandat signé dans le futur ({o['signature']:%d/%m/%Y})")
        except ValueError as ex:
            o["signature"] = None
            err.append(f"date de signature : {ex}")
        o["sequence"] = (texte(brut.get("sequence")) or "RCUR").upper()
        if o["sequence"] not in ("RCUR", "FRST", "OOFF", "FNAL"):
            err.append(f"séquence inconnue ({o['sequence']}) : RCUR, FRST, OOFF ou FNAL")
        change = norme(texte(brut.get("nouvel_iban")))
        if change and change not in OUI | NON:
            err.append("colonne Nouvel IBAN : répondre oui ou non (l'IBAN à débiter va dans la colonne IBAN)")
        o["change"] = change in OUI
        o["ancienne_rum"] = texte(brut.get("ancienne_rum"))
        e = regles.erreur_reference(o["ancienne_rum"], "ancienne RUM")
        if e:
            err.append(e)
    return o, err, rem


def croise(ordres, genre, emetteur, aujourdhui, precedents):
    """Contrôles qui comparent les lignes entre elles et aux fichiers déjà envoyés. Rend (erreurs, remarques)."""
    err, rem = [], []
    qui = "bénéficiaire" if genre == "virement" else "débiteur"

    def lignes(l):
        return ("lignes " if len(l) > 1 else "ligne ") + ", ".join(str(o["ligne"]) for o in l)
    par = defaultdict(list)
    for o in ordres:
        par["double", o["iban"], o["montant"], o["libelle"], o["reference"], o["date"]].append(o)
        par["memes", o["iban"], o["montant"]].append(o)
        par["iban", o["iban"]].append(o)
        par["nom", norme(o["nom"])].append(o)
        if o["iban"] == emetteur["iban"]:
            err.append(f"ligne {o['ligne']} : l'IBAN du {qui} est celui de l'émetteur")
        if genre == "prelevement":
            par["rum", o["rum"].upper()].append(o)
    vus = set()
    for cle, l in par.items():
        if len(l) < 2:
            continue
        noms, ibans = {norme(o["nom"]) for o in l}, {o["iban"] for o in l}
        if cle[0] == "double":
            vus.add(cle[1:3])
            rem.append(f"Doublon probable : {lignes(l)}, {l[0]['nom']}, {regles.euros(l[0]['montant'])}, même IBAN et même libellé.")
        elif cle[0] == "memes" and cle[1:] not in vus:
            rem.append(f"Même IBAN et même montant : {lignes(l)}, {l[0]['nom']}, {regles.euros(l[0]['montant'])}. Payé deux fois ?")
        elif cle[0] == "iban" and len(noms) > 1:
            rem.append(f"Un même IBAN pour plusieurs noms : {lignes(l)} ({', '.join(sorted({o['nom'] for o in l}))}).")
        elif cle[0] == "nom" and len(ibans) > 1:
            rem.append(f"Un même nom avec plusieurs IBAN : {lignes(l)} ({l[0]['nom']}).")
        elif cle[0] == "rum":
            if len(ibans) > 1:
                err.append(f"{lignes(l)} : la même RUM ({l[0]['rum']}) sert à deux comptes différents")
            elif any(o["sequence"] == "OOFF" for o in l):
                err.append(f"{lignes(l)} : la RUM {l[0]['rum']} est ponctuelle (OOFF), elle ne peut servir qu'une fois")
    montants = sorted(o["montant"] for o in ordres)
    mediane = montants[len(montants) // 2]
    for o in ordres:
        if len(ordres) >= 5 and o["montant"] >= 1000 and o["montant"] > 10 * mediane:
            rem.append(f"Montant inhabituel : ligne {o['ligne']}, {o['nom']}, {regles.euros(o['montant'])}, plus de dix fois le montant médian ({regles.euros(mediane)}).")
    for d in sorted({o["date"] for o in ordres}):
        if not regles.ouvre(d):
            rem.append(f"Le {d:%d/%m/%Y} n'est pas un jour bancaire : l'opération passera sans doute le {regles.ouvre_suivant(d):%d/%m/%Y}.")
        if d > aujourdhui + timedelta(days=90):
            rem.append(f"Date lointaine ({d:%d/%m/%Y}) : vérifier l'année, et le délai admis par la banque.")
        if genre == "prelevement":
            if d < aujourdhui + timedelta(days=14):
                rem.append(f"Échéance du {d:%d/%m/%Y} dans moins de 14 jours : les clients doivent avoir été prévenus à temps (14 jours avant, sauf autre délai convenu avec eux).")
            if d <= regles.ouvre_suivant(aujourdhui + timedelta(days=1)):
                rem.append(f"Échéance du {d:%d/%m/%Y} très proche : remettre le fichier aujourd'hui, avant l'heure limite de la banque.")
    if genre == "prelevement":
        vieux = [o for o in ordres if (aujourdhui - o["signature"]).days > 1096]
        if vieux:
            rem.append(f"Mandat signé il y a plus de 36 mois ({lignes(vieux[:8])}{'…' if len(vieux) > 8 else ''}) : un mandat resté 36 mois sans prélèvement n'est plus valable.")
    anciens = [t for p in precedents for t in p["ordres"]]
    if anciens:
        ibans, ident = {t["iban"] for t in anciens}, defaultdict(set)
        for t in anciens:
            ident[norme(t["nom"])].add(t["iban"])
            if t.get("rum"):
                ident["rum " + t["rum"].upper()].add(t["iban"])
        deja = {(t["iban"], t["montant"], t["libelle"]) for t in anciens if t["libelle"]}
        for o in ordres:
            connus = ident.get("rum " + o["rum"].upper() if genre == "prelevement" else norme(o["nom"]), set())
            if connus and o["iban"] not in connus:
                if genre == "virement":
                    rem.append(f"IBAN CHANGÉ depuis le dernier fichier : ligne {o['ligne']}, {o['nom']}. Risque de fraude : appeler le bénéficiaire à un numéro déjà connu avant de payer.")
                elif not o["change"]:
                    err.append(f"ligne {o['ligne']} : le compte de {o['nom']} a changé depuis le dernier fichier, mettre « oui » dans la colonne Nouvel IBAN")
            elif not connus and o["iban"] not in ibans:
                rem.append(f"Nouveau {qui} : ligne {o['ligne']}, {o['nom']}.")
            if (o["iban"], o["montant"], o["libelle"]) in deja:
                rem.append(f"Déjà présent dans un fichier précédent : ligne {o['ligne']}, {o['nom']}, {regles.euros(o['montant'])}, « {o['libelle']} ».")
    return err, rem


def noeud(parent, chemin, valeur=None, **attributs):
    """Ajoute « A/B/C » sous parent et rend le dernier nœud."""
    for nom in chemin.split("/"):
        parent = ET.SubElement(parent, nom)
    if valeur is not None:
        parent.text = str(valeur)
    parent.attrib.update(attributs)
    return parent


def adresse(parent, o):
    if not o.get("ville"):
        return
    a = noeud(parent, "PstlAdr")
    m = re.match(r"(\d+ ?(?:bis|ter|quater|[A-Da-d])?)[ ,]+(.+)", o["rue"])
    numero, rue = (m[1], m[2]) if m else ("", o["rue"])
    for balise, v in (("StrtNm", rue), ("BldgNb", numero), ("PstCd", o["cp"]), ("TwnNm", o["ville"]), ("Ctry", o["pays"])):
        if v:
            noeud(a, balise, v)


def construit(ordres, genre, em, version, instant, identifiant):
    """Rend l'arbre XML. Un lot par date, et par séquence pour les prélèvements."""
    message = VERSIONS[genre, version]
    virement, recent = genre == "virement", version == "2019"
    bic = "BICFI" if recent else "BIC"

    def banque(parent, balise, code, obligatoire=True):
        if code:
            noeud(parent, f"{balise}/FinInstnId/{bic}", code)
        elif obligatoire:
            noeud(parent, f"{balise}/FinInstnId/Othr/Id", "NOTPROVIDED")
    racine = ET.Element("Document", xmlns=f"urn:iso:std:iso:20022:tech:xsd:{message}")
    corps = noeud(racine, "CstmrCdtTrfInitn" if virement else "CstmrDrctDbtInitn")
    entete = noeud(corps, "GrpHdr")
    noeud(entete, "MsgId", identifiant)
    noeud(entete, "CreDtTm", instant.strftime("%Y-%m-%dT%H:%M:%S"))
    noeud(entete, "NbOfTxs", len(ordres))
    noeud(entete, "CtrlSum", sum(o["montant"] for o in ordres))
    qui = noeud(entete, "InitgPty")
    noeud(qui, "Nm", em["nom"])
    if em.get("siret"):
        autre = noeud(qui, "Id/OrgId/Othr")
        noeud(autre, "Id", em["siret"])
        noeud(autre, "SchmeNm/Prtry", "SIRET")
    lots = defaultdict(list)
    for o in ordres:
        lots[o["date"], o.get("sequence", "")].append(o)
    rang = 0
    for n, ((jour, sequence), lot) in enumerate(sorted(lots.items()), 1):
        p = noeud(corps, "PmtInf")
        noeud(p, "PmtInfId", f"{identifiant}-L{n}")
        noeud(p, "PmtMtd", "TRF" if virement else "DD")
        if em.get("comptabilisation"):
            noeud(p, "BtchBookg", "true" if em["comptabilisation"] == "global" else "false")
        noeud(p, "NbOfTxs", len(lot))
        noeud(p, "CtrlSum", sum(o["montant"] for o in lot))
        t = noeud(p, "PmtTpInf")
        noeud(t, "SvcLvl/Cd", "SEPA")
        if virement:
            if em.get("salaires"):
                noeud(t, "CtgyPurp/Cd", "SALA")
            noeud(p, "ReqdExctnDt/Dt" if recent else "ReqdExctnDt", jour.isoformat())
        else:
            noeud(t, "LclInstrm/Cd", em["mandat"])
            noeud(t, "SeqTp", sequence)
            noeud(p, "ReqdColltnDt", jour.isoformat())
        moi = "Dbtr" if virement else "Cdtr"
        titulaire = noeud(p, moi)
        noeud(titulaire, "Nm", em["nom"])
        adresse(titulaire, em)
        noeud(p, f"{moi}Acct/Id/IBAN", em["iban"])
        banque(p, f"{moi}Agt", em.get("bic"))
        noeud(p, "ChrgBr", "SLEV")
        if not virement:
            autre = noeud(p, "CdtrSchmeId/Id/PrvtId/Othr")
            noeud(autre, "Id", em["ics"])
            noeud(autre, "SchmeNm/Prtry", "SEPA")
        for o in lot:
            rang += 1
            x = noeud(p, "CdtTrfTxInf" if virement else "DrctDbtTxInf")
            noeud(x, "PmtId/EndToEndId", o["reference"] or f"{identifiant}-{rang:05d}")
            noeud(x, "Amt/InstdAmt" if virement else "InstdAmt", o["montant"], Ccy="EUR")
            if virement:
                banque(x, "CdtrAgt", o["bic"], obligatoire=False)
            else:
                m = noeud(x, "DrctDbtTx/MndtRltdInf")
                noeud(m, "MndtId", o["rum"])
                noeud(m, "DtOfSgntr", o["signature"].isoformat())
                if o["change"] or o["ancienne_rum"]:
                    noeud(m, "AmdmntInd", "true")
                    detail = noeud(m, "AmdmntInfDtls")
                    if o["ancienne_rum"]:
                        noeud(detail, "OrgnlMndtId", o["ancienne_rum"])
                    if o["change"]:
                        noeud(detail, "OrgnlDbtrAcct/Id/Othr/Id", "SMNDA")
                banque(x, "DbtrAgt", o["bic"])
            autre = "Cdtr" if virement else "Dbtr"
            tiers = noeud(x, autre)
            noeud(tiers, "Nm", o["nom"])
            adresse(tiers, o)
            noeud(x, f"{autre}Acct/Id/IBAN", o["iban"])
            if o["libelle"]:
                noeud(x, "RmtInf/Ustrd", o["libelle"])
    ET.indent(racine)
    return ET.tostring(racine, encoding="UTF-8", xml_declaration=True)


def emetteur(a):
    """Réunit et contrôle les coordonnées de l'émetteur : fichier JSON, puis options."""
    e = {}
    if a.emetteur:
        try:
            e = {k: str(v) for k, v in json.loads(Path(a.emetteur).read_text(encoding="utf-8-sig")).items() if v}
        except (OSError, ValueError, AttributeError):
            raise Refus(f"fichier émetteur illisible : {a.emetteur} (JSON attendu, avec nom, iban, ics…)") from None
        inconnus = set(e) - {"nom", "iban", "bic", "ics", "siret", "rue", "code_postal", "ville", "pays"}
        if inconnus:
            raise Refus("fichier émetteur : champ inconnu (" + ", ".join(sorted(inconnus)) + ")")
    e.update({k: v for k in ("nom", "iban", "bic", "ics", "siret") if (v := getattr(a, k))})
    e["nom"] = regles.nettoie(e.get("nom"))[:70]
    e["iban"], e["bic"], e["ics"], e["siret"] = (regles.serre(e.get(k)) for k in ("iban", "bic", "ics", "siret"))
    e["rue"], e["cp"], e["ville"], e["pays"] = (regles.nettoie(e.get(k)) for k in ("rue", "code_postal", "ville", "pays"))
    e["pays"] = PAYS.get(e["pays"].upper(), e["pays"].upper()) or "FR"
    soucis = []
    if not e["nom"]:
        soucis.append("nom de l'émetteur absent")
    s = regles.erreur_iban(e["iban"])
    if s:
        soucis.append("émetteur : " + s)
    if e["bic"] and not regles.bic_valide(e["bic"]):
        soucis.append(f"émetteur : BIC invalide ({e['bic']})")
    if e["siret"] and not re.fullmatch(r"\d{14}", e["siret"]):
        soucis.append("émetteur : le SIRET compte 14 chiffres")
    if not re.fullmatch("[A-Z]{2}", e["pays"]):
        soucis.append("émetteur : pays à donner en deux lettres")
    if a.genre == "prelevement":
        s = regles.erreur_ics(e["ics"])
        if s:
            soucis.append("émetteur : " + s)
    if soucis:
        raise Refus(" ; ".join(soucis))
    e["mandat"] = "B2B" if a.b2b else "CORE"
    e["salaires"] = a.salaires
    e["comptabilisation"] = a.comptabilisation or ("global" if a.salaires else None)
    return e


def main():
    p = argparse.ArgumentParser(description="Crée un fichier SEPA de virements ou de prélèvements à partir d'un tableau Excel ou CSV.")
    p.add_argument("genre", choices=["virement", "prelevement"])
    p.add_argument("tableau")
    p.add_argument("--emetteur", help="fichier JSON : nom, iban, bic, ics, siret, rue, code_postal, ville, pays")
    p.add_argument("--nom", help="titulaire du compte émetteur")
    p.add_argument("--iban", help="IBAN du compte à débiter (virement) ou à créditer (prélèvement)")
    p.add_argument("--bic")
    p.add_argument("--ics", help="identifiant créancier SEPA, pour les prélèvements")
    p.add_argument("--siret", help="à donner seulement si la banque le demande")
    p.add_argument("--date", help="date d'exécution ou d'échéance JJ/MM/AAAA, si le tableau n'en donne pas")
    p.add_argument("--version", choices=["2019", "2009"], default="2019", help="version du format (2019 par défaut)")
    p.add_argument("--salaires", action="store_true", help="virements de salaires : code SALA et débit global")
    p.add_argument("--b2b", action="store_true", help="prélèvements interentreprises (mandat B2B)")
    p.add_argument("--comptabilisation", choices=["global", "detail"], help="une seule ligne sur le relevé, ou une par opération")
    p.add_argument("--total", help="total attendu : refuse si le tableau ne donne pas ce montant")
    p.add_argument("--precedent", action="append", default=[], metavar="XML", help="fichier SEPA déjà envoyé, pour repérer les IBAN changés et les doublons (répétable)")
    p.add_argument("--feuille", help="feuille du classeur à lire")
    p.add_argument("--maintenant", help="date et heure de création AAAA-MM-JJTHH:MM:SS (pour les tests)")
    p.add_argument("-o", "--sortie", default="sortie")
    a = p.parse_args()
    try:
        if a.genre == "virement" and a.b2b or a.genre == "prelevement" and a.salaires:
            raise Refus("--b2b ne vaut que pour les prélèvements, --salaires que pour les virements")
        try:
            instant = datetime.fromisoformat(a.maintenant) if a.maintenant else datetime.now()
            defaut = lit_date(a.date) if a.date else None
            attendu = lit_montant(a.total) if a.total else None
        except ValueError as ex:
            raise Refus(str(ex)) from None
        em = emetteur(a)
        bruts, infos = lire(a.tableau, a.feuille)
        precedents = []
        for f in a.precedent:
            precedents.append(lire_xml(f))
            if precedents[-1]["genre"] != a.genre:
                raise Refus(f"{f} ne contient pas des {a.genre.replace('prelev', 'prélèv')}s")
        ordres, erreurs, remarques = [], [], []
        for b in bruts:
            o, e, r = prepare(b, a.genre, defaut, instant.date())
            ordres.append(o)
            erreurs += [f"ligne {o['ligne']}{' (' + o['nom'] + ')' if o['nom'] else ''} : {x}" for x in e]
            remarques += [f"Ligne {o['ligne']} ({o['nom']}) : {x}." for x in r]
        total = sum(o["montant"] for o in ordres)
        if not erreurs:
            e, r = croise(ordres, a.genre, em, instant.date(), precedents)
            erreurs, remarques = e, r + remarques
        if attendu is not None and attendu != total and not erreurs:
            erreurs.append(f"le total du tableau est de {regles.euros(total)}, et non de {regles.euros(attendu)}")
        if erreurs:
            print(f"Aucun fichier créé. À corriger dans le tableau : {len(erreurs)}")
            for e in erreurs:
                print("  - " + e)
            sys.exit(2)
        # Identifiant unique : genre, date et heure, empreinte du contenu
        empreinte = hashlib.sha256(repr(sorted((o["iban"], str(o["montant"]), o["ligne"]) for o in ordres)).encode()).hexdigest()[:4].upper()
        identifiant = f"{'VIR' if a.genre == 'virement' else 'PRLV'}{instant:%Y%m%d%H%M%S}{empreinte}"
        contenu = construit(ordres, a.genre, em, a.version, instant, identifiant)
        sortie = Path(a.sortie)
        sortie.mkdir(parents=True, exist_ok=True)
        fichier = sortie / f"{a.genre}s-{instant:%Y%m%d-%H%M%S}.xml"
        fichier.write_bytes(contenu)
        # Relecture du fichier écrit, par un code distinct de celui qui l'a produit
        relu = lire_xml(fichier)
        fautes, _ = verifier(relu, instant.date())
        voulu = sorted((o["iban"], o["montant"], o["nom"], o.get("rum")) for o in ordres)
        if fautes or voulu != sorted((o["iban"], o["montant"], o["nom"], o["rum"]) for o in relu["ordres"]):
            fichier.unlink()
            raise Refus("la relecture du fichier ne redonne pas le tableau : " + " ; ".join(fautes or ["contenu différent"]))
    except (Refus, Invalide) as e:
        print(f"Aucun fichier créé : {e}.")
        sys.exit(2)
    if infos["ignorees"]:
        remarques.append("Colonnes du tableau non utilisées : " + ", ".join(infos["ignorees"]) + ".")
    print(f"Fichier SEPA : {fichier} ({VERSIONS[a.genre, a.version]})")
    print(f"{len(ordres)} {'virement' if a.genre == 'virement' else 'prélèvement'}{'s' if len(ordres) > 1 else ''}, total {regles.euros(total)}, " + ", ".join(f"le {d:%d/%m/%Y}" for d in sorted({o["date"] for o in ordres})))
    print(f"À vérifier avant l'envoi : {len(remarques)}" if remarques else "Aucun point à vérifier.")
    for r in remarques:
        print("  - " + r)
    try:
        from recapitulatif import ecrire
    except ImportError:
        print("Récapitulatif PDF non créé : il demande reportlab (pip install reportlab).")
        return
    pdf = fichier.with_suffix(".pdf")
    ecrire(relu, pdf, remarques)
    print(f"Récapitulatif : {pdf}")


if __name__ == "__main__":
    main()
