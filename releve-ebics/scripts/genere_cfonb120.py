#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
genere_cfonb120.py — Génère un relevé de compte au format CFONB 120 caractères
(« fichier EBICS ») à partir d'un JSON d'opérations extraites d'un relevé bancaire.

Usage :
    python3 genere_cfonb120.py operations.json [-o sortie.txt]
                               [--fin-ligne crlf|lf|aucun]
                               [--qualifiant LIB|aucun]
                               [--sans-controle-dates]

Le script REFUSE de générer le fichier si l'équation de la norme n'est pas
vérifiée : ancien solde + somme algébrique des mouvements = nouveau solde.
C'est voulu : un fichier déséquilibré signale une erreur d'extraction et
fausserait le rapprochement bancaire. Corriger le JSON plutôt que forcer.

Schéma JSON accepté (un relevé, ou {"releves": [ ... ]} pour plusieurs) :
{
  "compte": {
    "iban": "FR76 9999 9000 0100 0000 1234 537",
    "banque": "99999", "guichet": "00001", "numero": "00000012345",
    "devise": "EUR"
  },
  "solde_initial": {"date": "31/12/2023", "montant": 1000.00},
  "solde_final":   {"date": "31/01/2024", "montant": 934.00},
  "operations": [
    {
      "date": "05/01/2024",
      "date_valeur": "05/01/2024",
      "libelle": "PRLV FOURNISSEUR EXEMPLE",
      "libelles_complementaires": ["MANDAT-EXEMPLE-001 FR00ZZZ000000 CORE"],
      "montant": -66.00,
      "cib": "B1",
      "reference": "",
      "numero_ecriture": "1234567"
    }
  ]
}
Convention de signe = point de vue du relevé : crédit (entrée d'argent) positif,
débit (sortie) négatif. Montants des soldes signés de la même façon
(solde débiteur = négatif). "montant" positif + "sens": "D" est aussi accepté.
"""
import argparse
import json
import re
import sys
import unicodedata
from datetime import datetime, date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

LG = 120  # longueur fixe des enregistrements (norme CFONB juillet 2004)

# Codage du signe : superposé au dernier chiffre du montant (fichiers ASCII).
# Crédit : +0..+9 -> { A B C D E F G H I   |   Débit : -0..-9 -> } J K L M N O P Q R
CODE_CREDIT = "{ABCDEFGHI"
CODE_DEBIT = "}JKLMNOPQR"

# Caractères admis (circulaire FBF 88/327) : chiffres, majuscules, * - . / ( ) espace
CHARS_OK = re.compile(r"[^A-Z0-9 *\-./()]")

# Code opération interbancaire par défaut : 91 = « Opérations diverses »
# (brochure CFONB « Codes opérations interbancaires », V5.0 nov. 2018).
CIB_DEFAUT = "91"


def detecte_cib(libelle, credit):
    """Choisit un code opération interbancaire plausible d'après le libellé.
    Zone informative pour l'import comptable : un code plausible suffit."""
    l = libelle.upper()
    def a(*mots):
        # Mots entiers : sinon ENVIRONNEMENT passe pour un VIR et BORDEAUX pour un BOR
        return any(re.search(r"(?<![A-Z0-9])%sS?(?![A-Z0-9])" % re.escape(m.strip()), l) for m in mots)
    if a("VIR INST", "VIREMENT INST"):
        return "C2" if credit else "C1"
    if a("VIR", "VIRT", "VRT", "VIRSEPA", "VIREMENT"):
        return "05" if credit else "06"
    if a("PRLV", "PRLVT", "PRELEVEMENT", "PRELEV", "PRELEVT"):
        return "09" if credit else "B1"   # B1 = prélèvement SEPA domicilié (débité)
    if a("CHEQUE IMPAYE", "CHQ IMPAYE"):
        return "03"
    if a("REMISE CHQ", "REMISE CHEQUE", "REM CHQ", "REMISE DE CHEQUE"):
        return "02"
    if a("CHEQUE", "CHQ", " CHE "):
        return "02" if credit else "01"
    if a("RETRAIT", " DAB ", " GAB "):
        return "29"
    if a("VERSEMENT") and credit:
        return "04"
    if a("CARTE", " CB ", "FACT CB", "PAIEMENT CB"):
        return "11" if credit else "28"
    if a("AGIOS", "AGIO", "INTERETS DEBITEURS", "INTERET DEBITEUR"):
        return "61"
    if a("FRAIS", "COTISATION", "COMMISSION", "ABONNEMENT", "TENUE DE COMPTE"):
        return "62" if not credit else CIB_DEFAUT
    if a("LCR", "BOR", "EFFET"):
        return "07"
    return CIB_DEFAUT


def echoue(msg):
    sys.stderr.write("ERREUR : " + msg + "\n")
    sys.exit(2)


def nettoie(texte):
    """Translittère vers le jeu de caractères CFONB (majuscules non accentuées)."""
    if texte is None:
        return ""
    t = unicodedata.normalize("NFKD", str(texte))
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.upper().replace("'", " ").replace("&", " ET ")
    t = CHARS_OK.sub(" ", t)
    return re.sub(r"  +", " ", t).strip()


def zone_an(texte, longueur):
    """Zone alphanumérique : cadrée à gauche, complétée à blanc."""
    return nettoie(texte)[:longueur].ljust(longueur)


def zone_n(valeur, longueur):
    """Zone numérique : cadrée à droite, complétée par des zéros."""
    s = re.sub(r"\D", "", str(valeur)) or "0"
    if len(s) > longueur:
        echoue("valeur numerique trop longue (%s) pour une zone de %d" % (s, longueur))
    return s.rjust(longueur, "0")


def parse_date(s):
    s = str(s).strip()
    for fmt in ("%d/%m/%Y", "%d.%m.%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y", "%d.%m.%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    echoue("date illisible : « %s » (attendu JJ/MM/AAAA, JJ.MM.AAAA ou AAAA-MM-JJ)" % s)


def jjmmaa(d):
    return d.strftime("%d%m%y")


def en_centimes(m):
    """Montant signé -> centimes (int), sans erreur d'arrondi binaire.
    Accepte aussi l'écriture française : "1 234,56"."""
    s = "".join(str(m).split()).replace("\u202f", "").replace("€", "").replace("\u2212", "-").replace(",", ".")
    try:
        d = Decimal(s)
        if not d.is_finite():
            raise InvalidOperation
    except InvalidOperation:
        echoue("montant illisible : « %s »" % m)
    return int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def montant_cfonb(centimes_signes):
    """14 caractères : valeur absolue cadrée à droite sur des zéros,
    signe superposé au dernier caractère (table crédit/débit)."""
    table = CODE_CREDIT if centimes_signes >= 0 else CODE_DEBIT
    s = "%014d" % abs(centimes_signes)
    return s[:-1] + table[int(s[-1])]


def coupe_mots(texte, largeur):
    """Découpe un texte en morceaux <= largeur, de préférence entre les mots."""
    texte = texte.strip()
    morceaux = []
    while texte:
        if len(texte) <= largeur:
            morceaux.append(texte)
            break
        i = texte.rfind(" ", 1, largeur + 1)
        i = i if i > 0 else largeur
        morceaux.append(texte[:i].rstrip())
        texte = texte[i:].lstrip()
    return morceaux


def coordonnees(compte):
    """(banque 5N, guichet 5N, numero 11AN) depuis champs explicites ou IBAN FR."""
    iban = re.sub(r"\s", "", str(compte.get("iban", ""))).upper()
    banque, guichet, numero = compte.get("banque"), compte.get("guichet"), compte.get("numero")
    if iban:
        if not (iban.startswith("FR") and len(iban) == 27):
            echoue("IBAN français attendu (FR + 25 caractères), reçu : %s" % iban)
        chiffres = "".join(str(int(c, 36)) for c in iban[4:] + iban[:4]) if iban.isalnum() else "0"
        if int(chiffres) % 97 != 1:
            echoue("clé de l'IBAN fausse : %s. Un caractère a été mal lu, vérifier sur le relevé." % iban)
        banque = banque or iban[4:9]
        guichet = guichet or iban[9:14]
        numero = numero or iban[14:25]
    if not (banque and guichet and numero):
        echoue("coordonnées bancaires incomplètes : fournir soit l'IBAN, soit banque + guichet + numero")
    numero = re.sub(r"\s", "", str(numero)).upper()
    if len(numero) < 11 and numero.isdigit():
        numero = numero.rjust(11, "0")
    if len(numero) != 11:
        echoue("numéro de compte de 11 caractères attendu, reçu « %s »" % numero)
    return zone_n(banque, 5), zone_n(guichet, 5), numero.ljust(11)


def rec_solde(code, banque, guichet, devise, compte, d, centimes):
    r = (code + banque + " " * 4 + guichet + devise + "2" + " " + compte
         + " " * 2 + jjmmaa(d) + " " * 50 + montant_cfonb(centimes) + " " * 16)
    assert len(r) == LG
    return r


def rec_mouvement(banque, guichet, devise, compte, cib, d_compta, d_valeur,
                  libelle, num_ecriture, centimes, reference):
    r = ("04" + banque + " " * 4 + guichet + devise + "2" + " " + compte
         + zone_an(cib, 2) + jjmmaa(d_compta) + " " * 2 + jjmmaa(d_valeur)
         + zone_an(libelle, 31) + " " * 2 + zone_n(num_ecriture or 0, 7)
         + " " + " " + montant_cfonb(centimes) + zone_an(reference, 16))
    assert len(r) == LG
    return r


def rec_complement(banque, guichet, devise, compte, cib, d_compta, info, qualifiant):
    r = ("05" + banque + " " * 4 + guichet + devise + "2" + " " + compte
         + zone_an(cib, 2) + jjmmaa(d_compta) + " " * 5
         + zone_an(qualifiant, 3) + zone_an(info, 70) + " " * 2)
    assert len(r) == LG
    return r


def genere_releve(rel, qualifiant, controle_dates):
    for cle in ("compte", "solde_initial", "solde_final", "operations"):
        if cle not in rel:
            echoue("clé « %s » absente du JSON" % cle)
    for cle in ("solde_initial", "solde_final"):
        if "date" not in rel[cle] or "montant" not in rel[cle]:
            echoue("« %s » doit contenir une date et un montant" % cle)
    banque, guichet, numero = coordonnees(rel["compte"])
    devise = zone_an(rel["compte"].get("devise", "EUR"), 3)

    d_si = parse_date(rel["solde_initial"]["date"])
    d_sf = parse_date(rel["solde_final"]["date"])
    c_si = en_centimes(rel["solde_initial"]["montant"])
    c_sf = en_centimes(rel["solde_final"]["montant"])
    if d_sf < d_si:
        echoue("date du nouveau solde antérieure à celle de l'ancien solde")

    ops, avertissements = [], []
    for i, op in enumerate(rel["operations"], 1):
        if "libelle" not in op or "montant" not in op or "date" not in op:
            echoue("opération n°%d : « date », « libelle » et « montant » sont obligatoires" % i)
        c = en_centimes(op["montant"])
        sens = str(op.get("sens", "")).upper()[:1]
        if sens == "D":
            c = -abs(c)
        elif sens == "C":
            c = abs(c)
        if c == 0:
            avertissements.append("opération n°%d « %s » : montant nul" % (i, op["libelle"]))
        d_op = parse_date(op["date"])
        d_val = parse_date(op["date_valeur"]) if op.get("date_valeur") else d_op
        if controle_dates and not (d_si < d_op <= d_sf):
            echoue("opération n°%d « %s » datée du %s, hors période (%s exclu -> %s inclus). "
                   "Vérifier l'extraction (ou --sans-controle-dates si le relevé est réellement ainsi)."
                   % (i, op["libelle"], d_op.strftime("%d/%m/%Y"),
                      d_si.strftime("%d/%m/%Y"), d_sf.strftime("%d/%m/%Y")))
        libelle = nettoie(op["libelle"])
        complements = [nettoie(x) for x in op.get("libelles_complementaires", []) if nettoie(x)]
        if len(libelle) > 31:                       # le surplus glisse en ligne 05
            morceaux = coupe_mots(libelle, 31)
            libelle = morceaux[0]
            complements = [" ".join(morceaux[1:])] + complements
        cib = op.get("cib") or detecte_cib(libelle, c >= 0)
        ops.append(dict(c=c, d_op=d_op, d_val=d_val, libelle=libelle, cib=cib,
                        complements=complements, ref=op.get("reference", ""),
                        num=op.get("numero_ecriture", 0)))

    # Contrôle central de la norme : ancien solde + mouvements = nouveau solde.
    total = sum(o["c"] for o in ops)
    if c_si + total != c_sf:
        ecart = Decimal(c_sf - c_si - total) / 100
        echoue("équation du relevé non vérifiée : %.2f (ancien solde) %+.2f (mouvements) "
               "donne %.2f et non %.2f (nouveau solde attendu) — écart %+.2f EUR. "
               "Réexaminer le relevé : opération oubliée ou comptée deux fois, sens débit/crédit "
               "inversé, ou solde mal lu."
               % (Decimal(c_si) / 100, Decimal(total) / 100, Decimal(c_si + total) / 100,
                  Decimal(c_sf) / 100, ecart))

    ops.sort(key=lambda o: o["d_op"])   # tri stable : ordre du relevé conservé à date égale
    lignes = [rec_solde("01", banque, guichet, devise, numero, d_si, c_si)]
    for o in ops:
        lignes.append(rec_mouvement(banque, guichet, devise, numero, o["cib"],
                                    o["d_op"], o["d_val"], o["libelle"], o["num"], o["c"], o["ref"]))
        for comp in o["complements"]:
            # 42 caractères par ligne 05 : conforme (zone de 70) et lisible aussi
            # par les intégrateurs qui s'arrêtent à la position 90.
            for morceau in coupe_mots(comp, 42):
                lignes.append(rec_complement(banque, guichet, devise, numero,
                                             o["cib"], o["d_op"], morceau, qualifiant))
    lignes.append(rec_solde("07", banque, guichet, devise, numero, d_sf, c_sf))

    debits = -sum(o["c"] for o in ops if o["c"] < 0)
    credits = sum(o["c"] for o in ops if o["c"] > 0)
    resume = dict(banque=banque, guichet=guichet, numero=numero.strip(),
                  du=d_si, au=d_sf, nb=len(ops),
                  debits=Decimal(debits) / 100, credits=Decimal(credits) / 100,
                  si=Decimal(c_si) / 100, sf=Decimal(c_sf) / 100,
                  avertissements=avertissements)
    return lignes, resume


def main():
    p = argparse.ArgumentParser(description="Relevé bancaire JSON -> fichier CFONB 120 (EBICS)")
    p.add_argument("json_entree", help="fichier JSON des opérations")
    p.add_argument("-o", "--sortie", help="fichier à produire (défaut EBICS_<banque><guichet>_<compte>_<AAAAMMJJ>.txt)")
    p.add_argument("--fin-ligne", choices=["crlf", "lf", "aucun"], default="crlf",
                   help="séparateur d'enregistrements (défaut crlf ; « aucun » = flux continu)")
    p.add_argument("--qualifiant", default="LIB",
                   help="qualifiant des lignes 05 (défaut LIB, conforme norme ; « aucun » pour blanc)")
    p.add_argument("--sans-controle-dates", action="store_true",
                   help="ne pas exiger que chaque opération soit dans la période du relevé")
    args = p.parse_args()

    try:
        with open(args.json_entree, encoding="utf-8") as f:
            donnees = json.load(f, parse_float=Decimal)
    except (OSError, ValueError) as ex:
        echoue("fichier JSON illisible (%s)" % ex)
    if not isinstance(donnees, dict):
        echoue("le JSON doit décrire un relevé, ou {\"releves\": [...]}")

    qualifiant = "" if args.qualifiant.lower() == "aucun" else args.qualifiant
    releves = donnees["releves"] if "releves" in donnees else [donnees]

    if not releves:
        echoue("aucun relevé dans le JSON")
    lignes, resumes = [], []
    for rel in releves:
        l, r = genere_releve(rel, qualifiant, not args.sans_controle_dates)
        lignes += l
        # Mois qui se suivent sur un même compte : le nouveau solde devient l'ancien
        for p0 in resumes:
            if (p0["banque"], p0["guichet"], p0["numero"]) == (r["banque"], r["guichet"], r["numero"]) \
                    and p0["au"] == r["du"] and p0["sf"] != r["si"]:
                echoue("les relevés ne se suivent pas : nouveau solde %.2f au %s, puis ancien solde %.2f"
                       % (p0["sf"], p0["au"].strftime("%d/%m/%Y"), r["si"]))
        resumes.append(r)

    r0 = resumes[0]
    sortie = args.sortie or ("EBICS_%s%s_%s_%s.txt" % (r0["banque"], r0["guichet"],
                             r0["numero"], r0["au"].strftime("%Y%m%d")))
    sep = {"crlf": "\r\n", "lf": "\n", "aucun": ""}[args.fin_ligne]
    with open(sortie, "w", encoding="ascii", newline="") as f:
        f.write(sep.join(lignes) + (sep if sep else ""))

    print("Fichier CFONB 120 généré : %s  (%d enregistrements)" % (sortie, len(lignes)))
    for r in resumes:
        print("  Compte %s %s %s — période %s -> %s" % (r["banque"], r["guichet"], r["numero"],
              r["du"].strftime("%d/%m/%Y"), r["au"].strftime("%d/%m/%Y")))
        print("  Ancien solde %+.2f  |  %d mouvements (débits %.2f, crédits %.2f)  |  "
              "Nouveau solde %+.2f  — équation vérifiée" % (r["si"], r["nb"], r["debits"],
              r["credits"], r["sf"]))
        for a in r["avertissements"]:
            print("  AVERTISSEMENT :", a)


if __name__ == "__main__":
    main()
