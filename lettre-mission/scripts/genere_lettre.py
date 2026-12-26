#!/usr/bin/env python3
"""
Génère une lettre de mission d'expertise comptable (présentation des comptes, NP 2300) en PDF.

Usage :
    python3 genere_lettre.py modele IS mission.json [--paie]    fichier à compléter
    python3 genere_lettre.py generer mission.json lettre.pdf [--cabinet cabinet.json]

La liste des prestations s'affiche avec textes.py. Régimes : IS, BIC, BNC, SCI (à l'impôt sur le revenu).
Le contenu de mission.json est décrit dans references/structure_mission.md. Les coordonnées et
les choix du cabinet viennent de assets/cabinet.json, ou du fichier donné par --cabinet.

Code retour : 0 = PDF produit ; 2 = PDF produit, points à vérifier ; 1 = refus, aucun PDF.
"""
import argparse
import calendar
import difflib
import json
import re
import sys
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

import textes
from textes import CATALOGUE, REGIMES

ASSETS = Path(__file__).resolve().parent.parent / "assets"
MOIS = ["", "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
PERIODES = {"mensuelle": 12, "trimestrielle": 4, "semestrielle": 2, "annuelle": 1}
TROU = re.compile(r"\[[^\[\]]{2,60}\]|\bXX+\b|\bTODO\b|À COMPLÉTER", re.I)


class Refus(Exception):
    """Donnée à corriger : aucun PDF n'est produit."""


# ── Lecture des valeurs ─────────────────────────────────────────────────

def lire_json(chemin):
    try:
        d = json.loads(Path(chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex:
        raise Refus(f"{chemin} illisible ({ex}).")
    if not isinstance(d, dict):
        raise Refus(f"{chemin} doit contenir un objet JSON, entre accolades.")
    return d


def lire_date(v, nom, err):
    for f in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(str(v or "").strip(), f).date()
        except ValueError:
            continue
    err.append(f"{nom} : date « {v or 'absente'} » impossible (attendu JJ/MM/AAAA).")
    return None


def lire_montant(v, nom, err, mini=Decimal("0.01")):
    s = "".join(str("" if v is None else v).split()).replace("€", "").replace(",", ".")
    try:
        m = Decimal(s)
        if m.is_finite() and mini <= m <= 10_000_000:
            return m
    except InvalidOperation:
        pass
    err.append(f"{nom} : montant « {'' if v is None else v} » manquant ou invalide. Le demander, ne pas l'inventer.")
    return Decimal(0)


def cent(x):
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def eur(x):
    s = f"{cent(x):,.2f}".replace(",", " ").replace(".", ",")
    return s.removesuffix(",00") + " €"


def longue(d):
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month]} {d.year}"


def moins_mois(d, n):
    """Date n mois plus tôt ; une fin de mois reste une fin de mois."""
    a, m = divmod(d.year * 12 + d.month - 1 - n, 12)
    dernier = calendar.monthrange(a, m + 1)[1]
    fin = d.day == calendar.monthrange(d.year, d.month)[1]
    return date(a, m + 1, dernier if fin else min(d.day, dernier))


def siren_valide(s):
    s = re.sub(r"\D", "", str(s))
    if len(s) not in (9, 14):
        return False
    return sum(sum(divmod(int(c) * (1 + i % 2), 10)) for i, c in enumerate(reversed(s[:9]))) % 10 == 0


def aplatir(bloc, nom, err):
    """Valeurs simples d'un bloc : les nombres deviennent du texte, une liste ou un objet est une erreur."""
    propre = {}
    for k, v in (bloc if isinstance(bloc, dict) else {}).items():
        if isinstance(v, (list, dict)):
            err.append(f"{nom}.{k} : une valeur simple est attendue.")
        else:
            propre[k] = v if v is None or isinstance(v, bool) else str(v).strip()
    return propre


def textes_de(x):
    if isinstance(x, str):
        return [x]
    return [t for v in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else []) for t in textes_de(v)]


def proche(mot, choix):
    p = difflib.get_close_matches(str(mot), list(choix), 1, 0.5)
    return f" ; vouliez-vous dire « {p[0]} » ?" if p else f" (possibles : {', '.join(choix)})."


# ── Contrôles et contexte ───────────────────────────────────────────────

def lire_cadres(m, regime, mois, ctx, err):
    """[{id, titre, lignes: [(code, libellé, prise en charge)], annuel, detail}]"""
    cadres = []
    prestations = m.get("prestations") if isinstance(m.get("prestations"), dict) else {}
    for cid, sel in prestations.items():
        if not isinstance(sel, dict) or not isinstance(sel.get("lignes"), list) or not isinstance(sel.get("honoraires") or {}, dict):
            err.append(f"{cid} : ce cadre doit contenir « lignes » (liste) et « honoraires » (objet).")
            continue
        if cid not in CATALOGUE:
            err.append(f"prestations : cadre « {cid} » inconnu{proche(cid, CATALOGUE)}")
            continue
        titre, cat = CATALOGUE[cid]
        lignes = []
        for item in sel["lignes"]:
            o = item if isinstance(item, dict) else {"id": str(item)}
            code = o.get("id")
            if code is None:
                if not o.get("libelle"):
                    err.append(f"{cid} : une ligne libre doit avoir un « libelle ».")
                    continue
                lignes.append((None, o["libelle"], o.get("valeur") or textes.CAB))
                continue
            if code not in cat:
                err.append(f"{cid} : prestation « {code} » inconnue{proche(code, cat)}")
                continue
            lib, val, regimes, _ = cat[code]
            if regime not in regimes:
                err.append(f"{cid} : « {code} » ne concerne pas le régime {regime}.")
            if code in {l[0] for l in lignes}:
                err.append(f"{cid} : « {code} » figure deux fois.")
            lignes.append((code, o.get("libelle") or lib.format(**ctx), o.get("valeur") or val.format(**ctx)))
        if not lignes:
            err.append(f"{cid} : aucune prestation. Retirer ce cadre ou le compléter.")
            continue
        h, nom = (sel.get("honoraires") or {}), f"honoraires « {cid} »"
        genre, q = h.get("type"), Decimal(1)
        if genre == "inclus":
            annuel, detail = Decimal(0), "Compris"
        elif genre == "annuel":
            annuel = lire_montant(h.get("montant_ht"), nom, err)
            detail = f"{eur(annuel)} HT"
        elif genre == "mensuel":
            prix = lire_montant(h.get("montant_ht"), nom, err)
            annuel, detail = prix * mois, f"{eur(prix)} HT par mois"
        elif genre == "unitaire":
            prix = lire_montant(h.get("prix_ht"), nom, err)
            q = lire_montant(h.get("quantite"), f"{nom}, quantite", err, Decimal(1))
            unite = h.get("unite") or "unité"
            annuel, detail = prix * q, f"{eur(prix)} HT par {unite}, environ {q.normalize():f} " + ("par an" if mois == 12 else "sur l'exercice")
        else:
            err.append(f"{nom} : type « {genre or 'absent'} » inconnu (annuel, mensuel, unitaire ou inclus).")
            continue
        cadres.append({"id": cid, "titre": titre, "lignes": lignes, "annuel": cent(annuel), "detail": detail, "type": genre})
    if not cadres and not err:
        err.append("prestations : aucune prestation retenue.")
    return cadres


def preparer(m, cab):
    """Contrôle tout le fichier puis renvoie (contexte, points à vérifier). Refuse avec la liste complète des erreurs."""
    err, avis = [], []
    trous = sorted({x for t in textes_de(m) for x in TROU.findall(t)})
    if trous:
        err.append(f"texte à compléter resté dans le fichier : {', '.join(trous)}.")
    regime = str(m.get("regime") or "").upper()
    if regime not in REGIMES:
        raise Refus(f"regime : « {m.get('regime') or 'absent'} » inconnu (IS, BIC, BNC ou SCI).")
    cl, ent, pai = (aplatir(m.get(k), k, err) for k in ("client", "entite", "paiement"))
    cab.update({"nom": "", "signataire": "", "forme": ""} | aplatir(cab, "cabinet.json", err))

    for cle in ("nom", "adresse", "cp_ville"):
        if not str(cl.get(cle) or "").strip():
            err.append(f"client.{cle} est obligatoire.")
    forme = str(ent.get("forme_juridique") or "").strip()
    if not forme:
        err.append("entite.forme_juridique est obligatoire.")
    sigle = forme.upper().split()[0].replace(".", "") if forme else ""
    physique = not cl.get("societe")
    if regime in ("IS", "SCI") and physique:
        err.append("client.societe est obligatoire pour ce régime.")
    if not physique and not cl.get("qualite"):
        err.append("client.qualite est obligatoire : fonction du signataire (gérant, président…).")
    if not cl.get("siren"):
        avis.append("SIREN du client non renseigné.")
    elif not siren_valide(cl["siren"]):
        err.append(f"client.siren : « {cl['siren']} » est faux (chiffre de contrôle ou longueur).")

    statut = str(cl.get("statut") or "").lower().replace("_", "-")
    if statut == "consommateur":
        raise Refus("client.statut : un consommateur relève de règles propres (rétractation, médiateur…) que ce modèle ne couvre pas.")
    if statut not in ("professionnel", "non-professionnel"):
        err.append("client.statut : indiquer « professionnel » ou « non-professionnel » (exemple : SCI familiale). Voir references/sources.md.")
    protege = statut == "non-professionnel"
    if protege and physique:
        err.append("client.statut : un non-professionnel est une personne morale. Une personne physique est professionnelle, ou consommateur "
                   "(cas non couvert par ce modèle).")

    d0, d1 = lire_date(ent.get("debut_exercice"), "entite.debut_exercice", err), lire_date(ent.get("cloture"), "entite.cloture", err)
    dl = lire_date(m.get("date") or date.today().isoformat(), "date", err)
    mois = 12
    if d0 and d1:
        suivant = d1 + timedelta(days=1)
        mois = (suivant.year - d0.year) * 12 + suivant.month - d0.month + (1 if suivant.day > d0.day else 0)
        if d1 <= d0:
            err.append("entite.cloture : la clôture doit suivre le début de l'exercice.")
        elif mois > 24:
            err.append(f"exercice de {mois} mois : vérifier les dates.")
        elif regime != "IS" and (d0.year != d1.year or (d1.month, d1.day) != (12, 31)):
            avis.append("Hors impôt sur les sociétés, l'exercice se clôt en général au 31 décembre : vérifier les dates.")
        elif mois != 12:
            avis.append(f"Exercice de {mois} mois : vérifier que les montants et quantités couvrent toute sa durée.")

    regime_tva = str(ent.get("regime_tva") or "").strip()
    if not regime_tva:
        err.append("entite.regime_tva est obligatoire (réel normal, réel simplifié, franchise, exonéré…).")
    tva = not re.search(r"franchise|exon|non (assujetti|applicable)", regime_tva, re.I)

    personne = "du dirigeant" if regime == "IS" else "de chaque associé" if regime == "SCI" else "de l'exploitant"
    ctx = {"liasse": REGIMES[regime]["liasse"], "personne": personne,
           "rapport": "Avec compte rendu" if ent.get("commissaire_aux_comptes") else "Avec attestation",
           "situation": m.get("situation") or "Semestrielle", "tableau_bord": m.get("tableau_bord") or "Trimestriel"}
    cadres = lire_cadres(m, regime, mois, ctx, err)
    codes = {(c["id"], l[0]) for c in cadres for l in c["lignes"]}
    a = lambda cid, code=None: any(k == cid and (code is None or v == code) for k, v in codes)
    if not a("comptabilite", "comptes_annuels"):
        err.append("prestations : « comptes_annuels » manque. Cette lettre porte sur la présentation des comptes annuels.")
    if a("fiscalite", "tva") and not tva:
        err.append(f"Déclarations de TVA retenues, mais régime de TVA « {regime_tva} ».")
    if tva and not a("fiscalite", "tva"):
        avis.append("TVA : les déclarations restent à la charge du client.")
    if not a("fiscalite", "liasse"):
        avis.append("Déclaration de résultat : elle reste à la charge du client.")
    if a("juridique") and physique:
        err.append("Secrétariat juridique retenu pour un entrepreneur individuel : retirer ce cadre.")
    if a("social", "bulletins") and not a("social", "dsn"):
        avis.append("Bulletins de paie sans DSN : elle reste à la charge du client.")
    saisie = {"recettes_depenses"} if regime == "BNC" else {"ventes", "achats"}
    if a("comptabilite", "revision") and any(a("comptabilite", s) for s in saisie):
        avis.append("Tenue par le cabinet et révision d'une comptabilité tenue par le client sont toutes deux retenues.")

    total = sum((c["annuel"] for c in cadres), Decimal(0))
    fixe = sum((c["annuel"] for c in cadres if c["type"] in ("annuel", "mensuel")), Decimal(0))
    if not err and total == 0:
        err.append("honoraires : aucun montant. Ils se fixent par écrit avant la mission.")
    periode = str(pai.get("periodicite") or "mensuelle").lower()
    if periode not in PERIODES:
        err.append(f"paiement.periodicite : « {periode} » inconnue ({', '.join(PERIODES)}).")
    try:
        delai = int(pai.get("delai_jours", 30))
    except (TypeError, ValueError):
        delai = -1
    if not 0 <= delai <= 60:
        err.append("paiement.delai_jours : de 0 à 60 jours après la facture (article L. 441-10 du Code de commerce).")
    elif delai > 45:
        avis.append("Délai de paiement supérieur à 45 jours : impossible pour une facture périodique.")

    # Choix du cabinet
    if "VOTRE CABINET" in str(cab["nom"]) or "Prénom NOM" in str(cab["signataire"]):
        avis.append("Coordonnées d'exemple : compléter assets/cabinet.json avant de remettre la lettre.")
    for cle in ("nom", "forme", "adresse", "cp_ville", "ville", "tel", "email", "siret", "ordre", "signataire", "assureur"):
        if not str(cab.get(cle) or "").strip():
            err.append(f"cabinet.json : « {cle} » est obligatoire.")
    cab.setdefault("accent", "#8d1f4f")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(cab["accent"])):
        err.append(f"cabinet.json : couleur « {cab['accent']} » illisible (attendu #RRVVBB).")
    taux = lire_montant(cab.get("taux_tva", 20), "cabinet.json, taux_tva", err, Decimal(0))
    preavis = int(lire_montant(cab.get("preavis_mois", 3), "cabinet.json, preavis_mois", err, Decimal(1)))
    if preavis > 6:
        err.append("cabinet.json : preavis_mois doit être compris entre 1 et 6.")
    ecartees, plafond, prescription, rupture = [], "", "", ""
    if cab.get("plafond_responsabilite"):
        plafond = eur(lire_montant(cab["plafond_responsabilite"], "cabinet.json, plafond_responsabilite", err))
    if cab.get("prescription_ans"):
        n = lire_montant(cab["prescription_ans"], "cabinet.json, prescription_ans", err)
        if not 1 <= n <= 10:
            err.append("cabinet.json : prescription_ans doit être compris entre 1 et 10 (article 2254 du Code civil).")
        prescription = f"{n:f} an{'s' if n > 1 else ''}"
    if cab.get("indemnite_rupture_pourcent"):
        n = lire_montant(cab["indemnite_rupture_pourcent"], "cabinet.json, indemnite_rupture_pourcent", err)
        if n > 100:
            err.append("cabinet.json : indemnite_rupture_pourcent ne peut pas dépasser 100.")
        rupture = f"{n:f} %".replace(".", ",")
    tribunal = cab.get("tribunal") or ""
    if protege:
        ecartees += [n for n, v in (("plafond de responsabilité", plafond), ("durée de prescription réduite", prescription),
                                    ("indemnité de rupture", rupture)) if v]
        plafond = prescription = rupture = ""
    if tribunal and (protege or sigle not in textes.FORMES_COMMERCIALES
                     or not set(re.findall(r"[A-Z]+", str(cab.get("forme")).upper())) & textes.FORMES_COMMERCIALES):
        ecartees.append("choix du tribunal")
        tribunal = ""
    if plafond and lire_montant(cab["plafond_responsabilite"], "plafond", []) < total:
        avis.append("Plafond de responsabilité inférieur aux honoraires : un plafond dérisoire est réputé non écrit (article 1170 du Code civil).")
    for cle in ("repartition", "conditions_particulieres"):
        if not isinstance(m.get(cle) or [], list):
            err.append(f"{cle} : une liste est attendue, entre crochets.")
            m[cle] = []
    partage = []
    for l in m.get("repartition") or []:
        if not isinstance(l, dict) or not l.get("travail") or l.get("qui") not in ("cabinet", "client", "les deux"):
            err.append("repartition : chaque ligne indique « travail » et « qui » (cabinet, client ou les deux).")
        else:
            partage.append((l["travail"], l["qui"]))
    collaborateur = m.get("collaborateur") or ""
    if not collaborateur:
        avis.append("Interlocuteur habituel du client non indiqué.")
    if err:
        raise Refus("\n  - " + "\n  - ".join(err))

    limite = moins_mois(d1, preavis)
    if limite > dl:
        fin_possible = f"soit **au plus tard le {longue(limite)}** pour l'exercice en cours"
    else:
        limite = max(d1, dl + timedelta(days=30))
        fin_possible = f"et, par exception pour ce premier exercice, **au plus tard le {longue(limite)}**"
        avis.append(f"Le préavis de {preavis} mois avant la clôture est déjà entamé : la lettre laisse au client jusqu'au {longue(limite)}.")
    if dl > d1:
        avis.append("La lettre est datée après la clôture de l'exercice.")
    cadence = max(1, -(-PERIODES[periode] * mois // 12))
    echeances = ""
    if fixe:
        part = cent(fixe / cadence)
        dernier = fixe - part * (cadence - 1)
        echeances = f"{cadence} factures de {eur(part)} HT" if cadence > 1 else f"une facture de {eur(part)} HT"
        if dernier != part:
            echeances = f"{cadence - 1} factures de {eur(part)} HT et une dernière de {eur(dernier)} HT"
    mandat = []
    if a("fiscalite"):
        mandat.append("les déclarations fiscales à l'administration")
    if a("social", "dsn") or a("social", "mouvements"):
        mandat.append("les déclarations sociales aux organismes concernés")
    if a("juridique", "depot_comptes"):
        mandat.append("les comptes annuels au greffe")
    mandat = " et ".join(filter(None, [", ".join(mandat[:-1]), mandat[-1]])) if mandat else ""
    nom_client = " ".join(str(v) for v in (cl.get("civilite"), cl.get("prenom"), cl["nom"]) if v)
    return {
        "regime": regime, "a": a, "tva": tva, "regime_tva": regime_tva, "protege": protege, "personne_physique": physique,
        "personne": personne, "cadres": cadres, "total": total, "taux": taux, "client": cl, "nom_client": nom_client, "forme": forme,
        "entite": ent, "d0": d0, "d1": d1, "date": dl, "limite": limite, "preavis": preavis, "mois": mois,
        "mois_exercice": "" if mois == 12 else f" de {mois} mois", "cac": bool(ent.get("commissaire_aux_comptes")),
        "referentiel": ent.get("referentiel") or textes.REFERENTIEL[regime], "reprise": bool(ent.get("reprise")),
        "salaries": bool(ent.get("salaries")), "paie": a("social"),
        "duree": f"Cette lettre porte sur l'exercice du **{longue(d0)} au {longue(d1)}**. Notre travail s'achève avec la remise des comptes et "
                 "des déclarations de cet exercice. Le contrat est ensuite reconduit pour chaque exercice suivant, sauf si l'un de nous y met fin "
                 f"par lettre recommandée, papier ou électronique, {preavis} mois avant la clôture, {fin_possible}.",
        "periodicite": periode, "mode": pai.get("mode") or "par prélèvement", "delai": delai, "echeances": echeances,
        "conditions": pai.get("conditions") or "", "indice": cab.get("indice_revision") or "", "signataire": cab["signataire"],
        "collaborateur": collaborateur, "mandat": mandat, "particulieres": m.get("conditions_particulieres") or [],
        "repartition": partage, "assureur": cab["assureur"], "email": cab["email"], "plafond": plafond, "prescription": prescription, "rupture": rupture,
        "tribunal": tribunal, "ecartees": ecartees, "reference": m.get("reference") or "", "lieu": m.get("lieu") or cab["ville"],
    }, avis


# ── Assemblage du PDF ───────────────────────────────────────────────────

def tableau_honoraires(x, accent):
    import mise_en_page as mp
    blocs = []
    for c in x["cadres"]:
        lignes = [[lib, val] for _, lib, val in c["lignes"]]
        blocs += [mp.KeepTogether([mp.tableau([c["titre"], c["detail"]], lignes, [0.66, 0.34], accent), mp.Spacer(0, 2.6 * mp.mm)])]
    ht = x["total"]
    tva = cent(ht * x["taux"] / 100)
    taux = f"{x['taux'].normalize():f}".replace(".", ",")
    duree = "annuel" if x["mois"] == 12 else f"{x['mois']} mois"
    estime = any(c["type"] == "unitaire" for c in x["cadres"])
    recap = mp.cases([(f"Total {duree} HT" + (" estimé" if estime else ""), eur(ht)), (f"TVA {taux} %", eur(tva)), (f"Total {duree} TTC", eur(ht + tva))],
                     3, "Inter-SemiBold", 12)
    return blocs + [mp.KeepTogether([recap])]


def construire(x, cab, sortie):
    import mise_en_page as mp
    mp.polices()
    accent = mp.HexColor(cab["accent"])
    cl, ent = x["client"], x["entite"]

    def suite():
        s = [mp.Entete(cab), mp.Spacer(0, 5 * mp.mm), mp.Titre("Présentation des comptes annuels", "Lettre de mission", accent),
             mp.Spacer(0, 5 * mp.mm)]
        carte = [("Client", cl.get("societe") or x["nom_client"])]
        if cl.get("societe"):
            carte.append(("Représenté par", f"{x['nom_client']}, {cl['qualite']}"))
        carte.append(("Adresse", f"{cl['adresse']}\n{cl['cp_ville']}"))
        if cl.get("siren"):
            carte.append(("SIREN", cl["siren"]))
        carte += [("Forme juridique", x["forme"]), ("Activité", ent.get("activite") or "Non précisée"),
                  ("Régime d'imposition", REGIMES[x["regime"]]["nom"]), ("TVA", x["regime_tva"]),
                  ("Exercice", f"{x['d0']:%d/%m/%Y} au {x['d1']:%d/%m/%Y}"), ("Honoraires annuels" if x["mois"] == 12 else f"Honoraires sur {x['mois']} mois", f"{eur(x['total'])} HT")]
        s += [mp.cases(carte, 2), mp.Spacer(0, 5 * mp.mm)]
        date_ref = f"{x['lieu']}, le {longue(x['date'])}" + (f". Référence : {x['reference']}" if x["reference"] else "")
        appel = {"M.": "Monsieur", "Mme": "Madame"}.get(cl.get("civilite"), cl.get("civilite")) or "Madame, Monsieur"
        s += [mp.Paragraph(mp.riche(date_ref), mp.style(couleur=mp.GRIS)), mp.Spacer(0, 2.4 * mp.mm),
              mp.Paragraph(mp.riche(f"{appel},"), mp.style()), mp.Spacer(0, 1.6 * mp.mm),
              mp.Paragraph(mp.riche("Nous vous remercions de votre confiance. Cette lettre fixe la mission que vous nous confiez, nos engagements "
                                    "réciproques et nos honoraires. Elle constitue le contrat écrit prévu par l'article 151 du décret n° 2012-432 du 30 mars 2012."),
                           mp.style())]
        for n, (titre, blocs) in enumerate(textes.lettre({**x, "tableau_honoraires": None}), 1):
            if None in blocs:
                i = blocs.index(None)
                blocs = blocs[:i] + tableau_honoraires(x, accent) + blocs[i + 1:]
            s += mp.article(f"{n}. {titre}", blocs, accent)
        s += [mp.KeepTogether([mp.Spacer(0, 3 * mp.mm), mp.signatures(cab, x["nom_client"], cl.get("qualite") or "Exploitant",
                                                                     x["lieu"], longue(x["date"]))])]
        s += [mp.PageBreak(), mp.titre_article("Annexe 1. Répartition des travaux", accent), mp.Spacer(0, 2 * mp.mm),
              mp.Paragraph(mp.riche("Qui fait quoi, d'après les prestations retenues dans la lettre."), mp.style()), mp.Spacer(0, 3 * mp.mm),
              mp.tableau_repartition(textes.repartition(x), accent),
              mp.PageBreak(), mp.titre_article("Annexe 2. Conditions générales", accent)]
        for titre, blocs in textes.conditions_generales(x):
            s += mp.article(titre, blocs, accent, compact=True)
        return s

    return mp.ecrire(suite, cab, f"Lettre de mission - {cl.get('societe') or x['nom_client']}", sortie)


# ── Commandes ───────────────────────────────────────────────────────────

def modele(regime, paie, sortie):
    if Path(sortie).exists():
        raise Refus(f"{sortie} existe déjà.")
    societe = regime in ("IS", "SCI")
    cadres = {}
    for cid, (_, lignes) in CATALOGUE.items():
        codes = [k for k, v in lignes.items() if regime in v[2] and v[3]]
        if codes and not (cid == "social" and not paie) and not (cid == "juridique" and not societe):
            prix = ({"type": "unitaire", "prix_ht": None, "unite": "bulletin", "quantite": None} if cid == "social" else
                    {"type": "annuel", "montant_ht": None} if cid == "comptabilite" else {"type": "inclus"})
            cadres[cid] = {"lignes": codes, "honoraires": prix}
    client = {"civilite": "Madame", "prenom": "", "nom": "", "siren": "", "adresse": "", "cp_ville": "", "statut": ""}
    if societe:
        client = {"societe": "", "qualite": "Gérante", **client}
    d = {"regime": regime, "date": date.today().strftime("%d/%m/%Y"), "reference": "", "client": client,
         "entite": {"activite": "", "forme_juridique": "", "regime_tva": "", "debut_exercice": "", "cloture": "", "reprise": False,
                    "salaries": paie, "commissaire_aux_comptes": False},
         "collaborateur": "", "prestations": cadres,
         "paiement": {"periodicite": "mensuelle", "mode": "par prélèvement", "delai_jours": 30, "conditions": ""},
         "repartition": [], "conditions_particulieres": []}
    Path(sortie).write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{sortie} créé : compléter les valeurs vides, puis lancer « generer ».")


def generer(chemin, sortie, chemin_cabinet):
    cab = lire_json(chemin_cabinet or ASSETS / "cabinet.json")
    x, avis = preparer(lire_json(chemin), cab)
    if Path(sortie).suffix.lower() != ".pdf":
        raise Refus(f"{sortie} : le nom du fichier de sortie doit finir par .pdf.")
    pages = construire(x, cab, sortie)
    ttc = x["total"] + cent(x["total"] * x["taux"] / 100)
    print(f"PDF généré : {sortie} ({pages} pages)")
    print(f"Honoraires de l'exercice : {eur(x['total'])} HT, {eur(ttc)} TTC" + (f" ; {x['echeances']}" if x["echeances"] else ""))
    for c in x["cadres"]:
        print(f"  - {c['titre']} : {c['detail']} ({len(c['lignes'])} prestation(s))")
    print(f"Fin possible du contrat : au plus tard le {longue(x['limite'])}")
    if x["ecartees"]:
        print(f"Clauses du cabinet écartées pour ce client : {', '.join(x['ecartees'])}.")
    if not (ASSETS / "signature.png").exists():
        print("Sans image de signature : l'expert-comptable signe aussi la lettre.")
    if avis:
        print("À VÉRIFIER :\n  - " + "\n  - ".join(avis))
    return 2 if avis else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="commande", required=True)
    p = sp.add_parser("modele")
    p.add_argument("regime", type=str.upper, choices=list(REGIMES))
    p.add_argument("sortie")
    p.add_argument("--paie", action="store_true")
    p = sp.add_parser("generer")
    p.add_argument("mission")
    p.add_argument("sortie")
    p.add_argument("--cabinet")
    a = ap.parse_args()
    try:
        if a.commande == "modele":
            modele(a.regime, a.paie, a.sortie)
        else:
            sys.exit(generer(a.mission, a.sortie, a.cabinet))
    except (Refus, OSError) as ex:
        sys.exit(f"REFUS, aucun fichier produit : {ex}")


if __name__ == "__main__":
    main()
