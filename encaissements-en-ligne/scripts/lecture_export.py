#!/usr/bin/env python3
"""Lit l'export d'une plateforme d'encaissement (Stripe, SumUp, GoCardless ou autre) et classe chaque opération.

Usage : python lecture_export.py EXPORT.csv [--colonnes "date=Jour,brut=Montant,frais=Frais"] [--types "topup=ignorer"]
Montre la plateforme reconnue, les colonnes lues, le nombre et le total de chaque type d'opération.
Code de sortie : 0 lu, 2 refusé. Un fichier Excel demande openpyxl.
"""
import argparse
import csv
import io
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

ZERO = Decimal("0.00")
GENRES = ("vente", "remboursement", "litige", "commission", "virement", "ignorer")
# Titres de colonnes par plateforme. Le premier titre présent est retenu.
PLATEFORMES = [
    ("GoCardless", {"signature": ["gocardless fees", "resources type"], "id": "payments id|refunds id", "date": "resources charge date|resources created at",
                    "type": "resources type", "brut": "gross amount", "frais": "gocardless fees", "frais2": "app fees", "net": "net amount", "devise": "currency",
                    "libelle": "resources description|resources reference", "client": "customers company name", "client2": "customers family name",
                    "virement": "payouts id", "date_virement": "payouts arrival date", "piece": "resources reference"}),
    ("Stripe", {"signature": ["reporting category", "gross"], "id": "balance transaction id", "date": "created utc|created|effective at utc|effective at", "type": "reporting category",
                "brut": "gross", "frais": "fee", "net": "net", "devise": "currency", "libelle": "description", "client": "customer name",
                "virement": "payout id|automatic payout id", "date_virement": "payout expected arrival date|payout effective at utc|automatic payout effective at utc|automatic payout effective at", "piece": "invoice number"}),
    ("Stripe", {"signature": ["type", "amount", "fee", "net"], "id": "id", "date": "created utc|created", "type": "type", "brut": "amount", "frais": "fee", "net": "net",
                "devise": "currency", "libelle": "description"}),
    ("SumUp", {"signature": ["payout id", "transaction id", "total"], "id": "transaction id", "date": "date", "type": "transaction type", "brut": "total", "frais": "fee",
               "verse": "payout", "libelle": "description", "statut": "status", "devise": "currency", "virement": "payout id", "date_virement": "payout date"}),
]
AUTRE = {"id": "id|identifiant|reference|numero|transaction", "date": "date", "type": "type", "brut": "montant|brut|montant brut|amount|total", "frais": "frais|commission|commissions|fee",
         "net": "net|montant net", "devise": "devise|currency", "libelle": "libelle|description", "statut": "statut|status", "virement": "virement|versement id", "date_virement": "date du virement|date de versement",
         "client": "client|nom", "piece": "facture|piece"}
TYPES = {
    "vente": "charge payment sale vente paiement encaissement",
    "remboursement": "refund payment_refund refund_failure payment_failure_refund remboursement partial_capture_reversal",
    "litige": "retenue dispute dispute_reversal chargeback chargeback_reversal chargeback_cancelled adjustment litige other_adjustment failure late_failure",
    "commission": "fee stripe_fee network_cost commission frais",
    "virement": "payout payout_cancel payout_failure payout_reversal virement versement",
}
GENRE = {t: g for g, ts in TYPES.items() for t in ts.split()}
# Débuts de mot, pour couvrir « échoué », « échouée » et « échouées »
ECHECS = ("fail", "cancel", "declin", "expir", "echou", "echec", "annul", "refus", "rejet", "customer approval denied", "error", "erreur", "abandon", "incomplet", "en attente", "pending", "processing", "en cours")
REUSSIS = ("success", "succeed", "paid", "pay", "reussi", "effectu", "termin", "complet", "approuv", "approved", "accept", "valid", "regle", "captur", "encaiss", "vers", "adjusted", "refund", "partially refunded", "rembours", "ok")
ANNULATION = "failure|reversal|cancel|annul|rejet|gagne|won"


class Refus(Exception):
    """Le fichier ne peut pas être traité : le message s'adresse à l'utilisateur."""


def norme(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def euros(d):
    s = f"{abs(d):,.2f}".replace(",", " ").replace(".", ",")
    return ("-" if d < 0 else "") + s + " €"


def lit_montant(v):
    """Decimal au centime ; ValueError si la valeur est illisible ou ambiguë. Une cellule vide vaut zéro."""
    if v is None or str(v).strip() in ("", "-"):
        return ZERO
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        d = Decimal(repr(v))
    else:
        t = re.sub(r"(?i)[\s\u00a0\u202f']|€|eur", "", str(v)).replace("\u2212", "-")
        if not re.fullmatch(r"[+-]?[\d.,]*\d", t):
            raise ValueError(f"montant illisible ({v})")
        seps = [c for c in t if c in ".,"]
        if len(set(seps)) == 2:
            if seps.count(seps[-1]) > 1:
                raise ValueError(f"montant illisible ({v})")
            t = t.replace("," if seps[-1] == "." else ".", "")
        elif len(seps) > 1:
            t = t.replace(seps[0], "")
        elif seps and len(t) - max(t.rfind("."), t.rfind(",")) - 1 == 3 and not re.match(r"[+-]?0[.,]", t):
            raise ValueError(f"montant ambigu : milliers ou décimales ? ({v})")
        try:
            d = Decimal(t.replace(",", "."))
        except InvalidOperation:
            raise ValueError(f"montant illisible ({v})") from None
    if abs(d - d.quantize(Decimal("0.01"))) > Decimal("0.000001"):
        raise ValueError(f"plus de deux décimales ({v})")
    return d.quantize(Decimal("0.01"))


def paris(d):
    """Heure de Paris d'un instant UTC, sans dépendre d'une base de fuseaux."""
    def dernier_dimanche(mois):
        j = datetime(d.year, mois, 31, 1, tzinfo=timezone.utc)
        return j - timedelta(days=(j.weekday() + 1) % 7)
    d = d.replace(tzinfo=timezone.utc)
    return d + timedelta(hours=2 if dernier_dimanche(3) <= d < dernier_dimanche(10) else 1)


def lit_date(v, utc=False):
    if isinstance(v, datetime):
        return paris(v).date() if utc else v.date()
    if isinstance(v, date):
        return v
    t = str(v or "").strip().replace("T", " ")
    t = re.sub(r"(\.\d+)?\s*(Z|UTC|\+00:?00)$", "", t)
    for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            d = datetime.strptime(t, f)
        except ValueError:
            continue
        return paris(d).date() if utc and "%H" in f else d.date()
    raise ValueError(f"date illisible ({v or 'vide'})")


def tableau(chemin):
    """Lignes d'un CSV ou de la première feuille d'un classeur Excel."""
    p = Path(chemin)
    if not p.is_file():
        raise Refus(f"fichier introuvable : {p}")
    if p.suffix.lower() in (".xlsx", ".xlsm"):
        try:
            import openpyxl
            f = openpyxl.load_workbook(p, data_only=True).worksheets[0]
        except ImportError:
            raise Refus("la lecture d'un fichier Excel demande openpyxl, ou enregistrez-le en CSV") from None
        except Exception as e:
            raise Refus(f"classeur Excel illisible ({type(e).__name__})") from None
        return [list(r) for r in f.iter_rows(values_only=True)]
    octets = p.read_bytes()
    if b"\0" in octets[:4096]:
        raise Refus(f"{p.name} n'est ni un CSV ni un classeur .xlsx : refaire l'export en CSV")
    try:
        texte = octets.decode("utf-8-sig")
    except UnicodeDecodeError:
        texte = octets.decode("cp1252", "replace")
    lignes = texte.splitlines()
    sep = max(",;\t", key=(lignes[0] if lignes else "").count)
    return list(csv.reader(io.StringIO(texte), delimiter=sep))


def paires(texte, quoi):
    out = {}
    for m in filter(None, (x.strip() for x in (texte or "").split(","))):
        if "=" not in m:
            raise Refus(f"{quoi} : écrire « nom=valeur », pas « {m} »")
        k, v = m.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def colonnes(titres, forcees):
    """(plateforme, {champ: position})."""
    noms = [norme(t) for t in titres]
    plate, carte = "Autre", AUTRE
    for nom, c in PLATEFORMES:
        if all(s in noms for s in c["signature"]):
            plate, carte = nom, c
            break
    pos, secours = {}, [noms.index(t) for t in carte["date"].split("|") if t in noms]
    for champ, titres_ in carte.items():
        if champ != "signature":
            for t in titres_.split("|"):
                if t in noms:
                    pos[champ] = noms.index(t)
                    break
    for champ, titre in forcees.items():
        if champ not in AUTRE:
            raise Refus(f"champ inconnu « {champ} » : choisir parmi {', '.join(AUTRE)}")
        if norme(titre) not in noms:
            raise Refus(f"colonne « {titre} » absente de l'export")
        pos[champ] = noms.index(norme(titre))
    manque = [c for c in ("date", "brut", "frais") if c not in pos]
    if manque:
        raise Refus("colonnes non reconnues : " + ", ".join(manque) + f". Colonnes du fichier : {', '.join(str(t) for t in titres if t)}. Les indiquer avec --colonnes")
    return plate, pos, [i for i in secours if "date" not in forcees and i != pos["date"]]


def lire(chemin, forcees=None, types=None):
    """Rend (operations, infos). brut et net sont signés, frais est ce que la plateforme a retenu."""
    lignes = [r for r in tableau(chemin) if any(str(c or "").strip() for c in r)]
    if len(lignes) < 2:
        raise Refus("l'export ne contient aucune opération")
    plate, pos, secours = colonnes(lignes[0], forcees or {})

    def en_utc(i):
        return "utc" in norme(lignes[0][i]).split()
    correspond = dict(GENRE)
    for t, g in (types or {}).items():
        if g not in GENRES:
            raise Refus(f"type « {g} » inconnu : choisir parmi {', '.join(GENRES)}")
        correspond[norme(t).replace(" ", "_")] = g
    correspond_statut = {norme(t): g for t, g in (types or {}).items()}
    ops, erreurs, inconnus, ecartees, vus, sens, etats = [], [], {}, 0, {}, set(), {}
    for n, r in enumerate(lignes[1:], 2):
        v = {c: (r[i] if i < len(r) else None) for c, i in pos.items()}
        statut = norme(v.get("statut"))
        dit = correspond_statut.get(statut)
        if dit == "ignorer" or (not dit and statut.startswith(ECHECS)):
            ecartees += 1
            continue
        if statut and not dit and not statut.startswith(REUSSIS):
            etats[statut] = etats.get(statut, 0) + 1
            continue
        try:
            brut, frais = lit_montant(v["brut"]), lit_montant(v["frais"]) + lit_montant(v.get("frais2"))
            # Un remboursement GoCardless n'a pas de date de prélèvement : la date de création sert alors
            i = next((i for i in [pos["date"], *secours] if i < len(r) and str(r[i] or "").strip()), pos["date"])
            jour = lit_date(r[i] if i < len(r) else None, en_utc(i))
            jv = lit_date(v["date_virement"], False) if str(v.get("date_virement") or "").strip() else None
            net = lit_montant(v["net"]) if "net" in pos and str(v.get("net") or "").strip() else None
        except ValueError as e:
            erreurs.append(f"ligne {n} : {e}")
            continue
        devise = str(v.get("devise") or "EUR").strip().upper()
        if devise != "EUR":
            erreurs.append(f"ligne {n} : opération en {devise}, ce skill ne traite que l'euro")
            continue
        t = norme(v.get("type")).replace(" ", "_")
        if plate == "SumUp" and t == "payout":
            # Une ligne de versement par vente : « adjusted » est une somme retenue (avance, remboursement)
            try:
                brut, frais, net = -lit_montant(v.get("verse")), ZERO, None
            except ValueError as e:
                erreurs.append(f"ligne {n} : {e}")
                continue
            t = "retenue" if norme(v.get("statut")) == "adjusted" else t
        genre = correspond.get(t) if t else ("vente" if brut >= 0 else "remboursement")
        if genre is None:
            inconnus[t] = inconnus.get(t, 0) + 1
            continue
        if genre in ("remboursement", "virement") and brut > 0 and not re.search(ANNULATION, t) and (net is None or net > 0):
            brut, net = -brut, (net if net is None else -net)  # montants toujours positifs dans certains exports
        # Selon l'export, les frais sont écrits en positif ou en négatif
        if net is not None and frais:
            if net == brut - frais:
                sens.add(1)
            elif net == brut + frais:
                sens.add(-1)
                frais = -frais
            else:
                erreurs.append(f"ligne {n} : {euros(brut)} moins {euros(frais)} de frais ne donne pas le net affiché, {euros(net)}")
                continue
        elif net is not None and net != brut:
            erreurs.append(f"ligne {n} : le net ({euros(net)}) diffère du brut ({euros(brut)}) sans frais")
            continue
        ident = str(v.get("id") or "").strip()
        if ident:
            cle = (ident, t, str(v.get("virement") or "") if plate == "SumUp" else "")
            if cle in vus:
                erreurs.append(f"ligne {n} : l'opération {ident} figure déjà ligne {vus[cle]}")
                continue
            vus[cle] = n
        ops.append({"sans_net": net is None, "statut": statut, "ligne": n, "id": ident, "date": jour, "genre": genre, "type": t, "brut": brut, "frais": frais, "net": brut - frais,
                    "libelle": " ".join(str(v.get("libelle") or "").split()), "client": " ".join(str(v.get("client") or v.get("client2") or "").split()),
                    "piece": str(v.get("piece") or "").strip(), "virement": str(v.get("virement") or "").strip(), "date_virement": jv})
    if len(sens) > 1:
        erreurs.append("les frais sont tantôt ajoutés, tantôt retirés du brut : export incohérent")
    if etats:
        raise Refus("statuts inconnus : " + ", ".join(f"« {t} » ({n})" for t, n in etats.items()) + ". Dire quoi en faire avec --types, par exemple --types \"" + next(iter(etats)) + "=ignorer\", ou « =vente » pour les garder")
    if inconnus:
        raise Refus("types d'opération inconnus : " + ", ".join(f"« {t} » ({n})" for t, n in inconnus.items()) + ". Dire ce qu'ils sont avec --types, par exemple --types \"" + next(iter(inconnus)) + "=litige\"")
    if erreurs:
        raise Refus(f"{len(erreurs)} ligne(s) à corriger\n  - " + "\n  - ".join(erreurs[:15]))
    # Sans colonne de net, le signe des frais se lit sur les ventes
    signes = {o["frais"] > 0 for o in ops if o["genre"] == "vente" and o["sans_net"] and o["frais"] and o["brut"] > 0}
    if len(signes) > 1:
        raise Refus("les frais sont tantôt positifs, tantôt négatifs, et l'export n'a pas de colonne de net pour trancher : ajouter le net")
    if signes == {False}:
        for o in ops:
            if o["sans_net"]:
                o["frais"] = -o["frais"]
                o["net"] = o["brut"] - o["frais"]
    # Commissions et litiges toujours écrits en positif : ce sont pourtant des sorties d'argent
    retournes = 0
    for g in ("commission", "litige") if plate in ("Autre", "SumUp") else ():
        l = [o for o in ops if o["genre"] == g and o["type"] != "retenue"]
        if l and all(o["brut"] >= 0 for o in l):
            for o in l:
                if o["brut"] and not re.search(ANNULATION, o["type"]):
                    o["brut"], o["net"], retournes = -o["brut"], -o["brut"] - o["frais"], retournes + 1
    ignorees = [o for o in ops if o["genre"] == "ignorer"]
    if sum((o["net"] for o in ignorees), ZERO):
        raise Refus(f"les opérations ignorées pèsent {euros(sum(o['net'] for o in ignorees))} sur le solde : leur donner un autre type")
    ops = [o for o in ops if o["genre"] != "ignorer"]
    if not ops:
        raise Refus("aucune opération à comptabiliser dans cet export")
    ops.sort(key=lambda o: (o["date"], o["ligne"]))
    return ops, {"plateforme": plate, "ecartees": ecartees, "retournes": retournes, "rembourses": sum(o["genre"] == "vente" and o["statut"].startswith(("refund", "partially refunded", "rembours")) for o in ops), "colonnes": {c: str(lignes[0][i]) for c, i in pos.items()}}


def soldes(argv):
    """Un montant négatif (--solde-depart -500,00) serait pris pour une option : on le colle à la sienne."""
    out = []
    for x in argv:
        if out and re.fullmatch(r"--(solde|credit)[a-z-]*", out[-1]) and re.match(r"-\s?[\d.,]", x):
            out[-1] += "=" + x
        else:
            out.append(x)
    return out


def main():
    p = argparse.ArgumentParser(description="Lit l'export d'une plateforme d'encaissement et montre ce qui est compris.")
    p.add_argument("export")
    p.add_argument("--colonnes", help="champ=titre, séparés par des virgules")
    p.add_argument("--types", help="type de l'export=" + "|".join(GENRES))
    a = p.parse_args()
    try:
        ops, infos = lire(a.export, paires(a.colonnes, "--colonnes"), paires(a.types, "--types"))
    except Refus as e:
        print(f"Lecture impossible : {e}.")
        sys.exit(2)
    print(f"Plateforme : {infos['plateforme']}. {len(ops)} opérations du {ops[0]['date']:%d/%m/%Y} au {ops[-1]['date']:%d/%m/%Y}.")
    if infos["ecartees"]:
        print(f"{infos['ecartees']} paiement(s) échoué(s) ou annulé(s), écarté(s).")
    print("Colonnes : " + ", ".join(f"{c} = « {t} »" for c, t in infos["colonnes"].items()))
    for g in GENRES:
        s = [o for o in ops if o["genre"] == g]
        if s:
            print(f"{g:14}{len(s):6}  brut {euros(sum(o['brut'] for o in s)):>16}  frais {euros(sum(o['frais'] for o in s)):>12}")


if __name__ == "__main__":
    main()
