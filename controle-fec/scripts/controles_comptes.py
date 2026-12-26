#!/usr/bin/env python3
"""Contrôles des comptes d'un FEC : tiers, TVA, charges et produits, bilan, social, capitaux, clôture.

    python controles_comptes.py 123456789FEC20251231.txt [--precedent 123456789FEC20241231.txt]

Mêmes conventions que controles_ecritures.py : débit positif, montants en centimes, un constat
indique toujours ce qui a été vu, pourquoi c'est gênant et quoi faire.
Sortie : 0 = rien à corriger, 1 = au moins un point à corriger, 2 = fichier illisible.
Bibliothèque standard uniquement.
"""
import re
import sys
from collections import Counter, defaultdict
from datetime import date

from controles_ecritures import NEGLIGEABLE, compte, constat, controle, lancer, par_jour, periodes, ref, tiers
from lecture_fec import A_CORRIGER, A_VERIFIER, INFO, euros, jour, nombre, part, piece_conventionnelle, pluriel

SEUIL_IMMO = 50_000        # 500 € HT : tolérance pour le petit matériel
SEUIL_REPARATION = 200_000  # 2 000 € : au-delà, une réparation peut être une amélioration
SEUIL_CADEAUX, SEUIL_RECEPTIONS = 300_000, 610_000   # relevé des frais généraux (CGI ann. IV, 4 J)
TAUX_TVA = (20, 10, 8.5, 5.5, 2.1, 13, 1.75, 1.05, 0.9)   # métropole, Corse et outre-mer
FOURNISSEURS, CLIENTS = ("401", "403", "404", "405"), ("411", "413", "416")


def soldes_tiers(x, racines):
    """[(tiers, solde, ouverture, débits, crédits)] des comptes demandés."""
    return [(k, t[0] + t[1] - t[2], *t) for k, t in x.tiers.items() if k[0].startswith(racines)]


def liste(x, l):
    return [(tiers(x, k), v) for k, v in sorted(l, key=lambda y: -abs(y[1]))]


# -- Clients et fournisseurs -----------------------------------------------------------------
@controle("R01", "tiers", "Fournisseurs débiteurs", "C. com. L123-19 (pas de compensation au bilan)")
def fournisseurs_debiteurs(x):
    s = soldes_tiers(x, FOURNISSEURS)
    if not s:
        return "pas de compte fournisseur"
    faux = [(k, v) for k, v, *_ in s if v >= NEGLIGEABLE]
    if not faux:
        return []
    return [constat(A_VERIFIER, pluriel(len(faux), "fournisseur débiteur", "fournisseurs débiteurs"), "Ils ont été payés plus que ce qu'ils ont facturé : facture manquante, paiement en double, avoir ou acompte.",
                    "Demander la facture ou le remboursement. À la clôture, présenter le montant à l'actif (409).",
                    montant=sum(v for _, v in faux), exemples=liste(x, faux), nb=len(faux))]


@controle("R02", "tiers", "Clients créditeurs", "C. com. L123-19 (pas de compensation au bilan)")
def clients_crediteurs(x):
    s = soldes_tiers(x, CLIENTS)
    if not s:
        return "pas de compte client"
    faux = [(k, v) for k, v, *_ in s if v <= -NEGLIGEABLE]
    if not faux:
        return []
    return [constat(A_VERIFIER, pluriel(len(faux), "client créditeur", "clients créditeurs"), "Ils ont payé plus que ce qui leur a été facturé : vente non facturée, règlement mal affecté, avoir ou acompte.",
                    "Retrouver la facture ou l'erreur d'affectation. À la clôture, présenter le montant au passif (419).",
                    montant=-sum(v for _, v in faux), exemples=liste(x, faux), nb=len(faux))]


def anciens(x, racines, sens):
    """Part de l'ouverture encore due à la clôture, les règlements soldant d'abord le plus ancien."""
    r = []
    for k, v, an, d, c in soldes_tiers(x, racines):
        reste = sens * an - (c if sens > 0 else d)
        if reste >= NEGLIGEABLE and sens * v >= NEGLIGEABLE:
            r.append((k, min(reste, sens * v)))
    return r


@controle("R03", "tiers", "Créances et dettes de plus d'un exercice", "C. com. L110-4 (prescription de cinq ans entre commerçants)")
def soldes_anciens(x):
    if not x.an:
        return "pas d'à-nouveaux dans le fichier"
    r = []
    for racines, sens, titre, detail, action in (
            (CLIENTS, 1, "Créances clients déjà présentes à l'ouverture", "Même en imputant tous les règlements de l'exercice sur le plus ancien, ces montants restent dus depuis plus d'un exercice.",
             "Relancer, puis déprécier (491) ou passer en perte (654) ce qui ne sera pas payé."),
            (FOURNISSEURS, -1, "Dettes fournisseurs déjà présentes à l'ouverture", "Même en imputant tous les paiements de l'exercice sur le plus ancien, ces montants restent dus depuis plus d'un exercice.",
             "Rapprocher du relevé du fournisseur : facture en double, paiement affecté ailleurs, litige, ou dette éteinte à reprendre en produit.")):
        l = anciens(x, racines, sens)
        if l:
            r.append(constat(A_VERIFIER, titre, f"{pluriel(len(l), 'compte')}. {detail}", action, montant=sum(v for _, v in l), exemples=liste(x, l), nb=len(l)))
    return r


@controle("R04", "tiers", "Lettrages équilibrés")
def lettrage(x):
    groupes = defaultdict(list)
    for c in x.cherche(*FOURNISSEURS, *CLIENTS):
        for o in x.par_compte[c]:
            if o.let:
                groupes[(o.tiers, o.let)].append(o)
    if not groupes:
        return "aucun compte de tiers lettré"
    faux = []
    for (t, code), l in groupes.items():
        s = sum(o.solde for o in l)
        # Un groupe d'un seul côté a sa contrepartie dans un autre exercice : ce n'est pas une erreur
        if abs(s) >= NEGLIGEABLE and any(o.solde > 0 for o in l) and any(o.solde < 0 for o in l):
            faux.append((t, code, s, l))
    if not faux:
        return []
    faux.sort(key=lambda y: -abs(y[2]))
    return [constat(A_VERIFIER, pluriel(len(faux), "lettrage déséquilibré", "lettrages déséquilibrés"), "Des factures et des règlements lettrés ensemble n'ont pas le même total : règlement partiel, escompte ou erreur de rapprochement.",
                    "Délettrer, puis rapprocher les bons montants ou passer l'écart en charge ou en produit.", [o for f in faux for o in f[3]], sum(abs(f[2]) for f in faux),
                    [(f"{tiers(x, t)}, lettrage {c}", s) for t, c, s, _ in faux], len(faux))]


DATE_PIECE = re.compile(r"\d{1,2}[-./ ]\d{1,2}([-./ ]\d{2,4})?|(19|20)\d\d[-./ ]?\d\d?([-./ ]?\d\d)?|\d{1,2}[-./ ](19|20)\d\d")


def cle_piece(ref_piece):
    """Numéro de pièce normalisé, ou vide s'il ne désigne pas une facture (date, mode de paiement, mot)."""
    t = ref_piece.strip()
    if piece_conventionnelle(t) or DATE_PIECE.fullmatch(t) or len(re.findall(r"\d", t)) < 3:
        return ""
    return re.sub(r"[^A-Z0-9]", "", t.upper()).lstrip("0")


def mots(t):
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


@controle("R05", "tiers", "Factures comptabilisées en double")
def doublons(x):
    if not x.cherche(*FOURNISSEURS, *CLIENTS):
        return "pas de compte de tiers"
    r = []
    for racines, sens, nom in ((FOURNISSEURS, -1, "d'achat"), (CLIENTS, 1, "de vente")):
        lots, retenues = defaultdict(set), []
        for o in x.lignes_de(*racines):
            m = sens * o.solde
            if o.nature or not m or any(y.compte[:1] == "5" for y in x.ecritures[o.cle]):
                continue
            piece = cle_piece(o.piece)
            retenues.append((o, m, piece))
            lots[(o.tiers, piece)].add(abs(m))
        fermes, faibles, inverses = defaultdict(dict), defaultdict(dict), Counter()
        for o, m, piece in retenues:
            if m < 0:
                inverses[(o.tiers, -m)] += 1
            elif piece and len(lots[(o.tiers, piece)]) == 1:   # une référence partagée par plusieurs montants est un numéro de lot
                fermes[(o.tiers, m, piece)].setdefault(o.cle, o)
            else:
                faibles[(o.tiers, m, o.pdate or o.date, mots(o.lib))].setdefault(o.cle, o)
        for groupes, sur in ((fermes, True), (faibles, False)):
            faux = []
            for k, l in groupes.items():
                surplus = len(l) - 1 - inverses[(k[0], k[1])]
                if surplus > 0 and k[1] >= 1000:
                    faux.append((k, list(l.values()), surplus))
            if not sur:   # deux factures identiques chaque mois : deux contrats, pas une erreur
                frequence = Counter(f[0][0] for f in faux)
                faux = [f for f in faux if frequence[f[0][0]] <= 2]
            if not faux:
                continue
            faux.sort(key=lambda y: -y[0][1] * y[2])
            n = len(faux)
            r.append(constat(A_VERIFIER, f"{pluriel(n, 'facture')} {nom} " + ("sans doute en double" if sur else "peut-être en double"),
                             "Même tiers, même montant, même numéro de pièce." if sur else "Même tiers, même montant, même date et même libellé, mais sans numéro de pièce pour trancher.",
                             "Comparer les pièces. En cas de doublon, annuler l'écriture : " + ("la charge et la TVA sont comptées deux fois." if sens < 0 else "la vente et la TVA sont comptées deux fois."),
                             [o for f in faux for o in f[1]], sum(f[0][1] * f[2] for f in faux),
                             [(f"{tiers(x, k[0])}, " + (f"pièce {l[0].piece}, " if sur else "") + "écritures " + ", ".join(f"n° {o.num or '—'} du {jour(o.date)}" for o in l[:3]) + ("…" if len(l) > 3 else ""), k[1]) for k, l, _ in faux], n))
    return r


@controle("R06", "tiers", "Fournisseurs payés deux fois")
def paiements_doubles(x):
    faux = []
    for k, v, *_ in soldes_tiers(x, FOURNISSEURS):
        if v < 1000:
            continue
        payes, factures = defaultdict(list), Counter()
        for o in x.par_compte[k[0]]:
            if o.tiers != k:
                continue
            if o.solde > 0 and o.nature != "an" and any(y.compte[:2] in ("51", "53") for y in x.ecritures[o.cle]):
                payes[o.solde].append(o)
            elif o.solde < 0:
                factures[-o.solde] += 1
        for m, l in payes.items():
            if len(l) >= 2 and len(l) > factures[m] >= 1 and v >= m:
                faux.append((k, m, l))
    if not faux:
        return [] if x.cherche(*FOURNISSEURS) else "pas de compte fournisseur"
    return [constat(A_VERIFIER, pluriel(len(faux), "paiement fournisseur peut-être en double", "paiements fournisseurs peut-être en double"), "Le même montant a été payé plus de fois qu'il n'a été facturé, et le compte est débiteur.",
                    "Vérifier auprès du fournisseur et demander le remboursement.", [o for f in faux for o in f[2]], sum(f[1] for f in faux),
                    [(f"{tiers(x, k)}, payé {len(l)} fois : " + ", ".join(jour(o.date) for o in l[:4]), m) for k, m, l in faux], len(faux))]


@controle("R07", "tiers", "Débiteurs et créditeurs divers mouvementés (45 et 46)")
def divers_dormants(x):
    cs = x.cherche("451", "458", "46")
    if not x.an:
        return "pas d'à-nouveaux dans le fichier"
    if not cs:
        return "pas de compte 45 ou 46"
    faux = [(c, x.solde(c)) for c in cs if abs(x.comptes[c][0]) >= 10_000 and not x.comptes[c][1] and not x.comptes[c][2]]
    if not faux:
        return []
    return [constat(A_VERIFIER, "Débiteurs ou créditeurs divers sans mouvement", "Ces soldes sont les mêmes qu'à l'ouverture.", "Retrouver leur origine et solder ce qui n'a plus lieu d'être.",
                    montant=sum(abs(v) for _, v in faux), exemples=[(compte(x, c), v) for c, v in sorted(faux, key=lambda y: -abs(y[1]))], nb=len(faux))]


@controle("R08", "tiers", "Clients douteux dépréciés (416 et 491)")
def douteux(x):
    d = x.solde("416")
    if d < 5000:
        return "pas de client douteux (416)"
    if x.solde("491") <= -NEGLIGEABLE:
        return []
    return [constat(A_VERIFIER, "Clients douteux sans dépréciation", f"{euros(d)} de créances douteuses et aucune dépréciation (491).", "Estimer le risque hors taxes et passer la dépréciation, ou justifier l'absence de risque.", montant=d, nb=1)]


def association(x):
    """Vrai si le FEC est celui d'une association (fonds associatifs, pas de capital)."""
    return x.forme == "ASSOCIATION" or (not x.forme and bool(x.cherche("102")) and not x.cherche("101", "108"))


# -- TVA -------------------------------------------------------------------------------------
def taux(tva, ht):
    """Taux de TVA reconnu à l'arrondi près, ou None."""
    for t in TAUX_TVA:
        if abs(tva - ht * t / 100) <= max(6, abs(tva) * 0.01):
            return t
    return None


@controle("V01", "tva", "Taux de TVA collectée possibles", "CGI 278 et suivants")
def tva_collectee(x):
    if not x.cherche("4457"):
        return "pas de TVA collectée"
    hauts, bizarres, sans, avec_tva, total = [], [], [], 0, 0
    for l in x.ecritures.values():
        if l[0].nature:
            continue
        ventes = [o for o in l if o.compte[:2] == "70"]
        if not ventes:
            continue
        ht = -sum(o.solde for o in l if o.compte[:1] == "7" or o.compte.startswith(("487", "4191", "165")))
        tva = -sum(o.solde for o in l if o.compte.startswith(("4457", "44587", "4458")) and not o.compte.startswith("44586"))
        v70 = -sum(o.solde for o in ventes)
        total += v70
        if not tva:
            sans.append((l[0], v70))
            continue
        avec_tva += v70
        if ht * tva <= 0:   # TVA extraite d'un compte de ventes TTC, ou régularisation : pas un taux
            continue
        if abs(tva) > abs(ht) * 0.2 + max(100, abs(tva) * 0.01):
            hauts.append((l[0], ht, tva))
        elif len(ventes) == 1 and len({o.compte for o in l if o.compte.startswith("4457")}) == 1 and taux(tva, ht) is None and abs(tva) > 100:
            bizarres.append((l[0], ht, tva))
    r = []
    for faux, titre, detail in ((hauts, "TVA collectée supérieure à 20 % du montant hors taxes", "Aucun taux français ne permet ce rapport entre la vente et la TVA."),
                                (bizarres, "Taux de TVA collectée inhabituel", "Le rapport entre la TVA et la vente ne correspond à aucun taux en vigueur. La vente mélange peut-être plusieurs taux sur un même compte.")):
        if faux:
            faux.sort(key=lambda y: -abs(y[2]))
            r.append(constat(A_VERIFIER, titre, f"{pluriel(len(faux), 'écriture')}. {detail}", "Contrôler la ventilation de la vente par taux.", [f[0] for f in faux], sum(abs(f[2]) for f in faux),
                             [(f"{ref(o)} : HT {euros(h)}, TVA {euros(t)}" + (f", soit {100 * t / h:.1f} %".replace(".", ",") if h else ""), t) for o, h, t in faux]))
    s = sum(v for _, v in sans)
    if avec_tva > 0 and s > 0.02 * total and s >= 50_000:
        r.append(constat(INFO, "Ventes enregistrées sans TVA", f"{euros(s)} de chiffre d'affaires, soit {part(s, total)} des ventes, alors que l'entreprise collecte de la TVA par ailleurs.",
                         "Vérifier le motif : exonération, export, autoliquidation, ou taxe oubliée.", [o for o, _ in sans], s, [(ref(o), v) for o, v in sorted(sans, key=lambda y: -abs(y[1]))]))
    return r


@controle("V02", "tva", "Taux de TVA déductible possibles", "CGI 271")
def tva_deductible(x):
    if not x.cherche("4456"):
        return "pas de TVA déductible"
    faux = []
    for l in x.ecritures.values():
        if l[0].nature or any(o.compte.startswith(("445", )) and not o.compte.startswith(("4456", "44586")) for o in l):
            continue
        tva = sum(o.solde for o in l if o.compte.startswith(("44562", "44566")))
        if tva <= 100:
            continue
        ht = sum(o.solde for o in l if o.compte[:1] in "26" or o.compte.startswith(("486", "471", "467", "455", "108", "409", "3")))
        if ht > 0 and tva > ht * 0.2 + max(100, tva * 0.01):
            faux.append((l[0], ht, tva))
    if not faux:
        return []
    faux.sort(key=lambda y: -(y[2] - y[1] * 0.2))
    trop = sum(t - round(h * 0.2) for _, h, t in faux)
    return [constat(A_VERIFIER, "TVA déduite supérieure à 20 % de l'achat", f"{pluriel(len(faux), 'écriture')}, avec {euros(trop)} de TVA au-delà du maximum possible.", "Reprendre la facture : montant de TVA mal lu, ou charge mal ventilée.",
                    [f[0] for f in faux], trop, [(f"{ref(o)} : HT {euros(h)}, TVA {euros(t)}", t) for o, h, t in faux])]


@controle("V03", "tva", "Comptes de TVA du bon côté et soldés")
def sens_tva(x):
    if not x.cherche("4456", "4457"):
        return "pas de compte de TVA"
    r = []
    faux = [(c, x.solde(c)) for c in x.cherche("4457") if x.solde(c) >= 1000] + [(c, x.solde(c)) for c in x.cherche("44562", "44566") if x.solde(c) <= -1000]
    if faux:
        compense = x.solde("4457") < 1000 and x.solde("44562", "44566") > -1000
        r.append(constat(A_VERIFIER, "Comptes de TVA à l'envers", "La TVA collectée doit être créditrice et la TVA déductible débitrice. "
                         + ("Le total reste du bon côté : c'est sans doute une erreur entre deux comptes de TVA." if compense else "Il a donc été déclaré plus de TVA qu'il n'en est comptabilisé, ou un compte est faux."),
                         "Refaire le cadrage de TVA et solder ces comptes avec les déclarations.", montant=sum(abs(v) for _, v in faux), exemples=[(compte(x, c), v) for c, v in sorted(faux, key=lambda y: -abs(y[1]))], nb=len(faux)))
    n = len(x.mois)
    collectee = sum(o.credit - o.debit for o in x.lignes_de("4457") if any(y.compte[:1] == "7" for y in x.ecritures[o.cle]))
    reste = -x.solde("4457")
    if n >= 9 and collectee > 0 and reste > 4 * collectee / n and reste >= 100_000:
        r.append(constat(A_VERIFIER, "TVA collectée en attente depuis plusieurs mois", f"Il reste {euros(reste)} de TVA collectée au bilan, soit {reste * n / collectee:.0f} mois de ventes.",
                         "Vérifier qu'elle a été déclarée, sinon la régulariser. Normal en déclaration annuelle si l'écriture de TVA n'est pas encore passée.", montant=reste, exemples=[(compte(x, c), x.solde(c)) for c in x.cherche("4457") if x.solde(c)], nb=1))
    return r


NON_DEDUCTIBLE = re.compile(r"(?i)\b(sncf|trainline|ouigo|tgv|billets? (de )?train|air france|easyjet|ryanair|transavia|volotea|billets? d'avion|taxis?|uber(?!\s*eats)|blablacar|"
                            r"h[oôó]tels?|ibis|novotel|mercure|campanile|kyriad|b ?& ?b hotels?|airbnb|booking|premi[èe]re classe)\b")


@controle("V04", "tva", "TVA déduite sur transport de personnes et hôtel", "CGI annexe II, 206, IV")
def tva_transport(x):
    if not x.cherche("44566"):
        return "pas de TVA déductible"
    faux = []
    for l in x.ecritures.values():
        if l[0].nature:
            continue
        tva = [o for o in l if o.compte.startswith("44566") and o.solde > 0]
        if tva and any(o.compte[:2] in ("61", "62") for o in l) and any(NON_DEDUCTIBLE.search(o.lib) for o in l):
            if len({(o.piece, o.lib) for o in l}) > 6:   # écriture centralisée : ne garder que les lignes visées
                tva = [o for o in tva if NON_DEDUCTIBLE.search(o.lib)]
            faux += tva
    if not faux:
        return []
    return [constat(A_VERIFIER, "TVA déduite sur des billets, taxis ou hôtels", f"{pluriel(len(faux), 'ligne')} dont le libellé évoque un transport de personnes ou un hôtel. La TVA n'y est pas déductible, sauf hébergement de clients.",
                    "Reprendre les pièces et réintégrer la TVA dans la charge si besoin.", faux, sum(o.solde for o in faux), [(ref(o), o.solde) for o in sorted(faux, key=lambda o: -o.solde)])]


@controle("V05", "tva", "Autoliquidation de la TVA dans les deux sens", "CGI 283")
def autoliquidation(x):
    if not x.cherche("4452"):
        return "pas de TVA due intracommunautaire ou autoliquidée (4452)"
    faux = []
    for l in x.ecritures.values():
        due = -sum(o.solde for o in l if o.compte.startswith("4452"))
        if l[0].nature or due <= 100 or any(o.compte.startswith("4455") for o in l):
            continue
        ded = sum(o.solde for o in l if o.compte.startswith(("4456", "44586")))
        if abs(due - ded) > 100 and due > ded:
            faux.append((l[0], due - ded))
    if not faux:
        return []
    return [constat(A_VERIFIER, "TVA autoliquidée sans déduction en face", "La TVA due par l'acheteur est enregistrée sans TVA déductible du même montant.", "Compléter l'écriture, sauf si l'entreprise ne récupère pas toute la TVA.",
                    [o for o, _ in faux], sum(v for _, v in faux), [(ref(o), v) for o, v in faux])]


# -- Charges et produits ---------------------------------------------------------------------
@controle("P01", "resultat", "Charges et produits du bon côté", "")
def sens_gestion(x):
    normal = re.compile(r"(?i)rembours|\baides?\b|avoir|rabais|remise|ristourne|transfert|indemnit|subvention|avantages? en nature|cong[ée]s|\bCP\b|variation")
    faux = [(c, x.solde(c)) for c in x.cherche("6", sauf=("603", "609", "619", "629", "6412", "6419", "6459", "649", "699", "6989"))
            if x.solde(c) <= -1000 and not normal.search(x.libelles[c])]
    faux += [(c, x.solde(c)) for c in x.cherche("7", sauf=("709", "713")) if x.solde(c) >= 1000]
    if not faux:
        return [] if x.cherche("6", "7") else "pas de compte de gestion"
    faux.sort(key=lambda y: -abs(y[1]))
    return [constat(A_VERIFIER, "Charges créditrices ou produits débiteurs", "Le solde est à l'envers : avoir isolé, extourne sans facture, ou erreur de compte.", "Reprendre le détail du compte.",
                    montant=sum(abs(v) for _, v in faux), exemples=[(compte(x, c), v) for c, v in faux], nb=len(faux))]


@controle("P02", "resultat", "Achats à immobiliser passés en charges", "BOI-BIC-CHG-20-30-10 § 20 à 40")
def a_immobiliser(x):
    courant = re.compile(r"(?i)\b(edf|engie|enedis|total|gaz|[ée]lectricit[ée]|eau|carburants?|gasoil|gazole|fioul|entretien|hygi[èe]ne|v[êe]tements?|masques?|emballages?|papiers?|cartouches?)\b")
    petits = [o for o in x.lignes_de("6063", "6064", "6068") if not o.nature and o.solde > SEUIL_IMMO and not courant.search(o.lib + " " + x.libelles[o.compte])]
    repar = [o for o in x.lignes_de("615", sauf=("6156",)) if not o.nature and o.solde > SEUIL_REPARATION]
    r = []
    for l, titre, detail, action in (
            (petits, "Achats de matériel de plus de 500 € en charges", "La tolérance fiscale s'arrête à 500 € hors taxes par bien.", "Reprendre la facture : immobiliser le matériel durable, laisser en charges les consommables et les lots de petits articles."),
            (repar, "Réparations de plus de 2 000 € en charges", "Une dépense qui prolonge la durée d'un bien ou augmente sa valeur s'immobilise.", "Lire la facture : entretien courant en charges, remplacement ou amélioration en immobilisation.")):
        if l:
            l.sort(key=lambda o: -o.solde)
            r.append(constat(A_VERIFIER, titre, f"{pluriel(len(l), 'ligne')}. {detail}", action, l, sum(o.solde for o in l), [(f"{ref(o)} ({o.compte})", o.solde) for o in l]))
    return r


AMENDE = re.compile(r"(?i)\b(amendes?|contraventions?|antai|forfait post[- ]?stationnement|p[ée]nalit[ée]s? (de retard|fiscales?|urssaf|imp[ôo]ts?|dgfip|tva)|majorations? (de retard|urssaf|imp[ôo]ts?|dgfip|\d+ ?%))\b")
DON = re.compile(r"(?i)\b(dons?|m[ée]c[ée]nat)\b")


@controle("P03", "resultat", "Charges à réintégrer au résultat fiscal", "CGI 39, 2 et 238 bis")
def reintegrations(x):
    if association(x):
        return "association"
    groupes = defaultdict(list)
    for o in x.lignes_de("6"):
        if o.nature or o.solde <= 0:
            continue
        if o.compte.startswith(("6712", "6582")) or AMENDE.search(o.lib):
            groupes["Amendes, pénalités et majorations"].append(o)
        elif o.compte.startswith("6713") or DON.search(o.lib) or (o.compte.startswith("6238") and re.search(r"\bdons?\b", x.libelles[o.compte], re.I)):
            groupes["Dons et mécénat (réduction d'impôt possible)"].append(o)
    if not groupes:
        return []
    l = [o for g in groupes.values() for o in g]
    return [constat(A_VERIFIER, "Charges à examiner pour le résultat fiscal", " ; ".join(f"{k} : {euros(sum(o.solde for o in g))}" for k, g in groupes.items()) + ".",
                    "Vérifier leur réintégration dans la liasse (tableau 2058-A ou 2033-B).", l, sum(o.solde for o in l), [(f"{ref(o)} ({o.compte})", o.solde) for o in sorted(l, key=lambda o: -o.solde)])]


@controle("P04", "resultat", "Cadeaux et réceptions : relevé des frais généraux", "CGI 39, 5 et 54 quater ; annexe IV, 4 J")
def frais_generaux(x):
    if association(x):
        return "association"
    r = []
    for c, seuil, nom, plafond in (("6234", SEUIL_CADEAUX, "Cadeaux", "3 000 €"), ("6257", SEUIL_RECEPTIONS, "Réceptions", "6 100 €")):
        s = x.solde(c)
        if s > seuil:
            r.append(constat(A_VERIFIER, f"{nom} : relevé des frais généraux à remplir", f"{euros(s)} au compte {c}, au-dessus de {plafond}.", "Remplir le relevé n° 2067 et garder la preuve de l'intérêt pour l'entreprise.", montant=s, nb=1))
    return r


REGULIERS = {"6061": "énergie", "612": "crédit-bail", "613": "loyers", "616": "assurances", "626": "télécom", "641": "salaires", "645": "cotisations", "6611": "intérêts d'emprunt"}


@controle("P05", "resultat", "Charges mensuelles présentes chaque mois")
def mois_manquants(x):
    n = len(x.mois)
    if n < 10:
        return "période de moins de dix mois"
    faux = []
    for racine, nom in REGULIERS.items():
        for c in x.cherche(racine):
            l = [o for o in x.lignes_de(c) if o.date and not o.nature and o.solde > 0]
            actifs = {(o.date.year, o.date.month) for o in l}
            trous = [m for m in x.mois if actifs and m not in actifs and m > min(actifs)]
            if 0 < len(trous) <= 2 and len(l) < n and len(actifs) >= 9 and min(actifs) <= x.mois[1]:
                montants = sorted(o.solde for o in l)
                faux.append((c, trous, montants[len(montants) // 2]))
    if not faux:
        return []
    return [constat(A_VERIFIER, "Un mois manque dans une charge mensuelle", "Ces charges reviennent tous les mois, sauf une ou deux fois. Une facture ou une charge à payer a pu être oubliée.",
                    "Demander la pièce du mois manquant ou passer la charge à payer.", montant=sum(m * len(t) for _, t, m in faux),
                    exemples=[(f"{compte(x, c)} : il manque " + ", ".join(f"{b:02d}/{a}" for a, b in t), m) for c, t, m in faux], nb=len(faux))]


@controle("P06", "resultat", "Pièces rattachées au bon exercice", "C. com. L123-12 et L123-21")
def cesure(x):
    apres = [o for o in x.lignes_de("6", "7") if not o.nature and o.pdate and o.pdate > x.cloture and o.date and o.date <= x.cloture and abs(o.solde) >= 5000]
    avant = [o for o in x.lignes_de("6", "7") if not o.nature and o.pdate and x.debut and 5 < (x.debut - o.pdate).days < 1830 and abs(o.solde) >= 5000]
    r = []
    folles = [o for o in x.lignes if o.pdate and o.nature != "an" and x.debut and ((x.debut - o.pdate).days >= 3650 or (o.pdate - x.cloture).days > 400)]
    if folles:
        r.append(constat(A_VERIFIER, "Dates de pièce invraisemblables", f"{pluriel(len(folles), 'ligne')} avec une PieceDate très éloignée de l'exercice (exemple : {jour(folles[0].pdate)}).", "Corriger la date, ou expliquer cette valeur conventionnelle dans le descriptif.", folles, exemples=[(f"{ref(o)}, pièce du {jour(o.pdate)}", None) for o in folles]))
    for l, titre, detail, action in ((apres, "Pièces datées après la clôture", "Des charges ou des produits de l'exercice reposent sur des pièces de l'exercice suivant.", "Admis pour une prestation faite avant la clôture (facture à recevoir ou à établir). Sinon, reporter sur l'exercice suivant."),
                                     (avant, "Pièces datées de l'exercice précédent", "Des charges ou des produits de l'exercice reposent sur des pièces plus anciennes.", "Vérifier qu'une facture à recevoir ou à établir n'avait pas déjà été passée.")):
        if l:
            r.append(constat(A_VERIFIER, titre, f"{pluriel(len(l), 'ligne')}. {detail}", action, l, sum(abs(o.solde) for o in l), [(f"{ref(o)}, pièce du {jour(o.pdate)}", o.solde) for o in sorted(l, key=lambda o: -abs(o.solde))]))
    return r


@controle("P07", "resultat", "Suite des factures de vente sans trou ni doublon", "CGI annexe II, 242 nonies A, I, 7°")
def suite_factures(x):
    series = defaultdict(dict)
    for l in x.ecritures.values():
        if l[0].nature or not any(o.compte[:2] == "70" for o in l) or any(o.compte[:1] == "5" for o in l):
            continue
        for o in l:
            if o.compte[:2] == "41" and o.solde and not piece_conventionnelle(o.piece):
                m = re.fullmatch(r"(.*?)(\d{1,9})", o.piece.strip())
                if m:
                    series[(m[1], len(m[2]) if m[2][0] == "0" else 0)].setdefault(int(m[2]), o)
    bonnes, faux, manque = 0, [], 0
    for (p, taille), nums in series.items():
        s = sorted(nums)
        if len(s) < 10 or (s[-1] - s[0] + 1) > 1.25 * len(s):   # trop lacunaire pour être une vraie suite
            continue
        bonnes += 1
        for a, b in zip(s, s[1:]):
            if b - a > 1:
                manque += b - a - 1
                faux.append((f"{p}{a + 1:0{taille}d}" + (f" à {p}{b - 1:0{taille}d}" if b - a > 2 else "") + f", après la facture du {jour(nums[a].date)}", nums[a]))
    if not bonnes:
        return "les références de pièce ne forment pas une suite de factures"
    if not faux:
        return []
    return [constat(A_VERIFIER, pluriel(manque, "numéro de facture de vente manquant", "numéros de factures de vente manquants"), "Les factures doivent suivre une numérotation continue. Un numéro absent peut être une vente non comptabilisée.",
                    "Retrouver la facture ou la preuve de son annulation.", [o for _, o in faux], exemples=[(t, None) for t, _ in faux], nb=manque)]


@controle("P08", "resultat", "Comptes supprimés par le nouveau plan comptable", "Règlement ANC 2022-06, exercices ouverts à compter du 1er janvier 2025")
def comptes_supprimes(x):
    if not x.debut or x.debut < date(2025, 1, 1):
        return "exercice ouvert avant le 1er janvier 2025"
    faux = [(c, x.solde(c)) for c in x.cherche("79") if x.solde(c)]
    if not faux:
        return []
    return [constat(A_VERIFIER, "Transferts de charges (79) encore utilisés", "Les comptes 79 n'existent plus pour les exercices ouverts depuis le 1er janvier 2025.",
                    "Reclasser selon la nature : 649 (remboursements de personnel), 7587 (assurance), 708 (refacturation) ou moins de la charge.", montant=sum(abs(v) for _, v in faux), exemples=[(compte(x, c), v) for c, v in faux], nb=len(faux))]


@controle("P09", "resultat", "Variations d'une année sur l'autre")
def variations(x):
    p = x.precedent
    if p is None:
        return "FEC de l'exercice précédent non fourni"
    def groupes(y):
        s = defaultdict(int)
        for c in y.cherche("6", "7"):
            s[c[:3]] += (1 if c[0] == "6" else -1) * y.solde(c)
        return s
    k = len(x.mois) / max(1, len(p.mois))
    a, b = groupes(p), groupes(x)
    base = max(abs(x.solde("7")), abs(p.solde("7")), 1)
    seuil = max(50_000, base * 0.01)
    faux = []
    for c in {*a, *b}:
        avant, apres = round(a[c] * k), b[c]
        if abs(apres - avant) > seuil and abs(apres - avant) > 0.2 * abs(avant):
            detail = sorted({*x.cherche(c), *p.cherche(c)}, key=lambda d: -abs(x.solde(d) - p.solde(d)))
            nom = ", ".join(dict.fromkeys(x.libelles.get(d) or p.libelles.get(d, "") for d in detail[:2])) + ("…" if len(detail) > 2 else "")
            faux.append((f"{c} {nom} : {euros(avant, False)} puis {euros(apres, False)}", apres - avant))
    if not faux:
        return []
    faux.sort(key=lambda y: (-abs(y[1]), y[0]))
    return [constat(INFO, "Principales variations sur un an", f"{pluriel(len(faux), 'poste varie', 'postes varient')} de plus de 20 % et de plus de {euros(int(seuil), False)}"
                    + (", après mise à la même durée." if abs(k - 1) > 0.05 else "."), "S'assurer que chaque variation a une explication.", exemples=faux, nb=len(faux))]


def marge(x):
    """Taux de marge brute en %, ou None si l'entreprise n'achète presque rien pour revendre ou produire."""
    ca, achats = -x.solde("70"), x.solde("601", "602", "603", "607", "6091", "6092", "6097")
    return 100 * (ca - achats) / ca if ca > 0 and achats > ca * 0.1 else None


@controle("P10", "resultat", "Taux de marge brute stable")
def marge_stable(x):
    if x.precedent is None:
        return "FEC de l'exercice précédent non fourni"
    marges = [marge(x.precedent), marge(x)]
    if None in marges:
        return "peu d'achats destinés à la vente"
    if x.en_cours:
        return "exercice en cours, stock de clôture non connu"
    if abs(marges[1] - marges[0]) < 3:
        return []
    return [constat(A_VERIFIER, "Le taux de marge brute change nettement", "Il passe de {:.1f} % à {:.1f} % des ventes. ".format(*marges).replace(".", ",", 2)
                    + "Un tel écart vient d'une erreur de stock, d'un achat ou d'une vente oubliés, ou d'un vrai changement d'activité.",
                    "Contrôler les stocks et la césure des achats et des ventes, puis demander l'explication au client.", nb=1)]


# -- Immobilisations et emprunts -------------------------------------------------------------
@controle("I01", "bilan", "Immobilisations amorties", "CGI 39 B")
def amortissements(x):
    bruts = defaultdict(int)
    for c in x.cherche("20", "21", sauf=("206", "207", "208", "211", "218")) + x.cherche("205", "208", "218"):
        bruts[c[:3]] += x.solde(c)
    if not any(v >= SEUIL_IMMO for v in bruts.values()):
        return "pas d'immobilisation amortissable"
    r = []
    trop, sans = [], []
    for g, brut in bruts.items():
        amort = -x.solde("28" + g[1:])
        dote = x.credits("28" + g[1:])
        nom = x.libelles.get(next(iter(x.cherche(g)), ""), "")
        if amort > brut + NEGLIGEABLE:
            trop.append((f"{g} {nom} : valeur {euros(brut)}, amortissements {euros(amort)}", amort - brut))
        elif brut >= SEUIL_IMMO and brut - amort > 0.01 * brut and not dote and not x.en_cours:
            sans.append((f"{g} {nom} : valeur {euros(brut)}, amortissements {euros(amort)}", brut - amort))
    if trop:
        r.append(constat(A_CORRIGER, "Amortissements supérieurs à la valeur du bien", "Un bien ne peut pas être amorti au-delà de son prix.", "Rapprocher du tableau des immobilisations : bien sorti d'un seul côté, ou compte d'amortissement erroné.", montant=sum(v for _, v in trop), exemples=trop, nb=len(trop)))
    if sans:
        r.append(constat(A_VERIFIER, "Immobilisations sans amortissement dans l'exercice", "Il reste de la valeur à amortir et aucune dotation n'a été passée.", "Vérifier la mise en service et passer la dotation. À l'impôt sur les sociétés ou en BIC, un amortissement non comptabilisé n'est plus déductible. Sans objet pour une société civile à l'impôt sur le revenu.", montant=sum(v for _, v in sans), exemples=sorted(sans, key=lambda y: -y[1]), nb=len(sans)))
    return r


@controle("I02", "bilan", "Dotations égales aux amortissements passés")
def dotations(x):
    dote = x.solde("6811", "6871")
    # Une sortie de bien reprend l'amortissement contre le compte 20 ou 21 : ce n'est pas une dotation
    passe = -sum(o.solde for o in x.lignes_de("28") if not any(y.compte[:2] in ("20", "21") or y.compte[:3] in ("675", "657", "781") for y in x.ecritures[o.cle]))
    if not dote and not passe:
        return "aucun amortissement dans l'exercice"
    ecart = dote - passe
    if abs(ecart) < NEGLIGEABLE:
        return []
    return [constat(A_VERIFIER, "Dotations différentes des amortissements", f"Dotations en charges {euros(dote)}, amortissements passés au bilan {euros(passe)}.", "Comparer au tableau des amortissements.", montant=abs(ecart), nb=1)]


@controle("I03", "bilan", "Sorties d'immobilisations complètes", "")
def sorties(x):
    l = []
    for o in x.lignes_de("20", "21", "26", "27", sauf=("275", "2761")):
        e = x.ecritures[o.cle]
        if o.nature or o.credit - o.debit < SEUIL_IMMO:
            continue
        if any(y.solde > 0 and y.compte[:1] == "2" for y in e) or any(y.compte.startswith(("675", "657", "667", "28", "40", "10", "7")) for y in e):
            continue
        l.append(o)
    if not l:
        return [] if x.cherche("2") else "pas d'immobilisation"
    return [constat(A_VERIFIER, "Immobilisations sorties sans plus ou moins-value", "Le bien quitte le bilan sans que la valeur comptable (657 ou 675) ni l'amortissement soient repris.", "Passer l'écriture complète de cession et facturer la TVA si elle est due.", l, sum(-o.solde for o in l), [(ref(o), -o.solde) for o in l])]


@controle("I04", "bilan", "Immobilisations en cours mises en service")
def en_cours(x):
    if not x.cherche("23"):
        return "pas d'immobilisation en cours (23)"
    faux = [(c, x.solde(c)) for c in x.cherche("23") if x.solde(c) >= SEUIL_IMMO and x.comptes[c][0] >= NEGLIGEABLE and not x.comptes[c][1] and not x.comptes[c][2]]
    if not faux:
        return []
    return [constat(A_VERIFIER, "Immobilisations en cours sans mouvement", "Elles n'ont pas bougé de l'exercice : le bien est peut-être en service, et devrait être amorti.", "Vérifier la date de mise en service et virer au compte 21.", montant=sum(v for _, v in faux), exemples=[(compte(x, c), v) for c, v in faux], nb=len(faux))]


@controle("I05", "bilan", "Emprunts remboursés, avec leurs intérêts")
def emprunts(x):
    cs = x.cherche("164", "163", "1675")
    if not cs:
        return "pas d'emprunt"
    r = []
    neg = [(c, x.solde(c)) for c in cs if x.solde(c) >= NEGLIGEABLE]
    if neg:
        r.append(constat(A_CORRIGER, "Emprunts débiteurs", "Il a été remboursé plus que le capital emprunté : des intérêts ou l'assurance ont sans doute été passés en capital.", "Reprendre le tableau d'amortissement.", montant=sum(v for _, v in neg), exemples=[(compte(x, c), v) for c, v in neg], nb=len(neg)))
    fixes = [(c, x.solde(c)) for c in cs if x.comptes[c][0] <= -NEGLIGEABLE and not x.comptes[c][1]]
    if fixes and len(x.mois) >= 6:
        r.append(constat(A_VERIFIER, "Emprunts sans remboursement de l'exercice", "Aucune échéance n'est passée sur ces emprunts : différé, prêt in fine, ou échéances imputées ailleurs.", "Comparer au tableau d'amortissement et à la banque.", montant=-sum(v for _, v in fixes), exemples=[(compte(x, c), v) for c, v in fixes], nb=len(fixes)))
    if x.debits(*("164", "163")) and not x.debits("661"):
        r.append(constat(A_VERIFIER, "Remboursements d'emprunt sans intérêts", "Du capital est remboursé mais aucun intérêt n'est en charges (661).", "Vérifier la ventilation des échéances. Normal pour un prêt à taux zéro.", nb=1))
    return r


# -- Personnel et organismes -----------------------------------------------------------------
@controle("S01", "social", "Cotisations cohérentes avec les salaires")
def cotisations(x):
    brut, cot = x.solde("641"), x.solde("645")
    if brut < 100_000:
        return "pas de salaires"
    t = 100 * cot / brut
    if cot <= 0:
        return [constat(A_VERIFIER, "Salaires sans cotisations", f"{euros(brut)} de salaires (641) et aucune cotisation (645).", "Vérifier les écritures de paie. Normal si le 641 ne contient que la rémunération d'un gérant majoritaire.", montant=brut, nb=1)]
    if t < 5 or t > 60:
        return [constat(A_VERIFIER, "Taux de cotisations inhabituel", f"{euros(cot)} de cotisations pour {euros(brut)} de salaires, soit {t:.0f} %.", "Vérifier les écritures de paie : mois oublié, part salariale en charges, ou allègements.", montant=cot, nb=1)]
    return []


@controle("S02", "social", "Dettes de l'ouverture payées (personnel, organismes, État)")
def dettes_anciennes(x):
    if not x.an:
        return "pas d'à-nouveaux dans le fichier"
    if not x.cherche("421", "43", "44"):
        return "pas de dette sociale ou fiscale"
    l = anciens(x, ("421", "431", "437", "442", "444", "44551", "447"), -1)
    if not l:
        return []
    return [constat(A_VERIFIER, "Dettes sociales ou fiscales de l'ouverture non payées", f"{pluriel(len(l), 'compte')} dont le solde d'ouverture n'a pas été réglé, ou l'a été sur un autre compte.", "Rapprocher du compte en ligne de l'organisme. Solder si la dette n'existe plus.",
                    montant=sum(v for _, v in l), exemples=liste(x, l), nb=len(l))]


@controle("S03", "social", "Salariés et organismes sociaux créditeurs")
def social_debiteur(x):
    s = soldes_tiers(x, ("421", "431", "437"))
    if not s:
        return "pas de compte de personnel ou d'organisme social"
    faux = [(k, v) for k, v, *_ in s if v >= NEGLIGEABLE]
    if not faux:
        return []
    return [constat(A_VERIFIER, "Personnel ou organismes sociaux débiteurs", "Il a été payé plus que ce qui était dû : charge non comptabilisée, trop-versé ou acompte.", "Rapprocher des bordereaux et des bulletins de paie.", montant=sum(v for _, v in faux), exemples=liste(x, faux), nb=len(faux))]


# -- Associés, capitaux et impôt -------------------------------------------------------------
def societe(x):
    """Vrai si le FEC a un capital et pas de compte de l'exploitant."""
    return x.solde("101") < 0 and not x.cherche("108")


@controle("K01", "capitaux", "Comptes courants d'associés jamais débiteurs", "C. com. L223-21, L225-43 et L227-12 ; CGI 111, a")
def comptes_courants(x):
    ts = [k for k in x.tiers if k[0].startswith("455")]
    if not ts:
        return "pas de compte courant d'associé (455)"
    r, fin, cours = [], [], []
    for k in ts:
        s = x.tiers[k][0]
        jours = defaultdict(int)
        for o in x.par_compte[k[0]]:
            if o.tiers == k and o.nature != "an" and o.date:
                jours[o.date] += o.solde
        pire = (s, x.debut)
        for d in sorted(jours):
            s += jours[d]
            pire = max(pire, (s, d), key=lambda y: y[0])
        if s >= NEGLIGEABLE:
            fin.append((k, s))
        elif pire[0] >= 10_000:
            cours.append((f"{tiers(x, k)}, au {jour(pire[1])}", pire[0]))
    interdit = "L'interdiction vise les personnes physiques : associés et gérants de SARL, dirigeants de SAS et de SA. À l'impôt sur les sociétés, la somme est présumée distribuée."
    if fin:
        r.append(constat(A_CORRIGER, "Compte courant d'associé débiteur à la clôture", interdit, "Faire rembourser, ou voter une distribution ou une rémunération. Dans une société civile, passer une convention.", montant=sum(v for _, v in fin), exemples=liste(x, fin), nb=len(fin)))
    if cours:
        r.append(constat(A_VERIFIER, "Compte courant d'associé débiteur en cours d'exercice", "Revenu créditeur à la clôture, mais débiteur entre-temps. " + interdit, "Vérifier les dates (rémunération, apport) et prévenir l'associé.", montant=max(v for _, v in cours), exemples=cours, nb=len(cours)))
    return r


@controle("K02", "capitaux", "Résultat précédent affecté", "C. com. L223-26")
def affectation(x):
    ouv = x.ouverture("12")
    if not x.an:
        return "pas d'à-nouveaux dans le fichier"
    if abs(ouv) < NEGLIGEABLE:
        return "pas de résultat à affecter à l'ouverture"
    reste = x.solde("12")
    if abs(reste) < NEGLIGEABLE:
        return []
    if x.en_cours or len(x.mois) < 7:
        return "exercice en cours : l'affectation peut encore intervenir"
    return [constat(A_VERIFIER, "Résultat de l'exercice précédent non affecté", f"Il reste {euros(abs(reste))} au compte 12 à la clôture. L'assemblée doit se tenir dans les six mois de la clôture.", "Retrouver le procès-verbal et passer l'affectation. S'il n'y a pas eu d'assemblée, la tenir.", montant=abs(reste), nb=1)]


@controle("K03", "capitaux", "Réserve légale dotée", "C. com. L232-10")
def reserve_legale(x):
    if not societe(x) or x.forme in ("SCI", "SNC", "ASSOCIATION", "EI"):
        return "pas une société soumise à la réserve légale"
    benefice, capital, reserve = -x.ouverture("12"), -x.solde("101"), -x.solde("1061")
    pertes = max(0, x.ouverture("119", "129") if x.cherche("119") else 0)
    if benefice - pertes <= 0:
        return "pas de bénéfice à affecter"
    if reserve >= capital / 10 - NEGLIGEABLE or x.credits("1061") or abs(x.solde("12")) >= NEGLIGEABLE:
        return []
    du = min(round((benefice - pertes) * 0.05), round(capital / 10 - reserve))
    return [constat(A_VERIFIER, "Réserve légale non dotée", f"La réserve ({euros(reserve)}) n'atteint pas 10 % du capital ({euros(capital)}) et rien n'a été prélevé sur le bénéfice affecté. Règle propre aux SARL, SAS et SA.", f"Doter {euros(du)}. Une affectation sans cette dotation est nulle.", montant=du, nb=1)]


@controle("K04", "capitaux", "Capitaux propres d'au moins la moitié du capital", "C. com. L223-42 et L225-248")
def capitaux_propres(x):
    if not societe(x) or x.forme in ("SCI", "SNC", "ASSOCIATION", "EI"):
        return "pas de capital social, ou société non concernée"
    if x.en_cours:
        return "exercice en cours"
    cp, capital = -x.solde("10", "11", "12", "13", "14") + x.resultat, -x.solde("101")
    if cp >= capital / 2:
        return []
    return [constat(A_VERIFIER, "Capitaux propres inférieurs à la moitié du capital", f"Capitaux propres {euros(cp)}, capital {euros(capital)}. Règle propre aux SARL, SAS et SA.",
                    "Faire voter les associés dans les quatre mois de l'approbation des comptes, puis reconstituer les capitaux propres dans les deux ans.", montant=round(capital / 2 - cp), nb=1)]


@controle("K05", "capitaux", "Impôt sur les sociétés comptabilisé", "CGI 219, I")
def impot(x):
    if not societe(x) or x.en_cours:
        return "exercice en cours" if x.en_cours else "pas une société avec capital"
    imp = x.solde("695")
    avant = x.resultat + imp
    if avant < 100_000 and imp <= 0:
        return "pas de bénéfice"
    n = max(1, len(x.mois)) / 12
    plafond = round(4_250_000 * n)
    theorique = round(min(max(avant, 0), plafond) * 0.15 + max(0, avant - plafond) * 0.25)
    if imp <= 0:
        return [constat(A_VERIFIER, "Bénéfice sans impôt sur les sociétés", f"Bénéfice de {euros(avant)} et aucun impôt au compte 695. Normal avec des déficits antérieurs, ou si la société relève de l'impôt sur le revenu.",
                        "Vérifier le régime fiscal et le report des déficits.", montant=theorique, nb=1)]
    if abs(imp - theorique) > max(50_000, 0.2 * theorique):
        return [constat(INFO, "Impôt différent du calcul simplifié", f"Impôt comptabilisé {euros(imp)}. Le bénéfice comptable de {euros(avant)}, au taux réduit de 15 % puis à 25 %, donnerait {euros(theorique)}.",
                        "Justifier l'écart : réintégrations, déficits, crédits d'impôt, ou taux réduit non applicable.", montant=abs(imp - theorique), nb=1)]
    return []


@controle("K06", "capitaux", "Intérêts des comptes courants d'associés", "CGI 39, 1, 3° et 212")
def interets_courants(x):
    i = x.solde("6615")
    if not x.cherche("455"):
        return "pas de compte courant d'associé (455)"
    if i < NEGLIGEABLE:
        return "pas d'intérêts servis (6615)"
    suite = par_jour(x, x.cherche("455"))
    total, fin = 0, x.cloture
    for (d, s, _), suivant in zip(suite, [y[0] for y in suite[1:]] + [fin]):
        total += max(0, -s) * max(0, (suivant - d).days)
    duree = max(1, (fin - x.debut).days)
    moyen = total / duree
    if moyen < 100_000:
        return "solde moyen trop faible pour calculer un taux"
    t = 100 * i / moyen * 365 / duree
    return [constat(INFO, "Taux des intérêts de comptes courants à comparer au plafond", f"{euros(i)} d'intérêts sur un solde moyen de {euros(int(moyen))}, soit {t:.2f}".replace(".", ",") + " % par an.",
                    "Comparer au taux maximal déductible de la période (publié chaque trimestre) et vérifier que le capital est libéré.", montant=i, nb=1)]


# -- Clôture ---------------------------------------------------------------------------------
@controle("C01", "cloture", "Comptes d'attente soldés (47)", "")
def attente(x):
    faux = [(c, x.solde(c)) for c in x.cherche("471", "472", "473", "474", "475") if abs(x.solde(c)) >= NEGLIGEABLE]
    if not faux:
        return []
    niveau = A_VERIFIER if x.en_cours else A_CORRIGER
    return [constat(niveau, "Comptes d'attente non soldés", "Un compte d'attente doit être à zéro à la clôture : chaque opération doit être à son vrai compte.", "Identifier chaque ligne et la reclasser.",
                    [o for c, _ in faux for o in x.par_compte[c] if not o.let], sum(abs(v) for _, v in faux), [(compte(x, c), v) for c, v in faux], len(faux))]


REGUL = ("408", "418", "4081", "4181", "486", "487", "4286", "4386", "4486", "4198", "1688", "5186", "5187")


@controle("C02", "cloture", "Régularisations de l'ouverture extournées", "")
def regularisations(x):
    if not x.an:
        return "pas d'à-nouveaux dans le fichier"
    cs = x.cherche(*REGUL)
    if not any(x.comptes[c][0] for c in cs):
        return "pas de régularisation à l'ouverture"
    faux = []
    for c in cs:
        an, d, cr = x.comptes[c]
        reste = abs(an) - (cr if an > 0 else d)
        if abs(an) >= NEGLIGEABLE and reste >= NEGLIGEABLE:
            faux.append((c, reste if an > 0 else -reste))
    if not faux:
        return []
    return [constat(A_VERIFIER, "Régularisations de l'exercice précédent non reprises", "Charges à payer, charges constatées d'avance ou produits de l'ouverture encore là, en tout ou partie : la charge ou le produit risque d'être compté deux fois.",
                    "Passer l'extourne, ou justifier ce qui reste dû.", montant=sum(abs(v) for _, v in faux), exemples=[(compte(x, c), v) for c, v in sorted(faux, key=lambda y: -abs(y[1]))], nb=len(faux))]


@controle("C03", "cloture", "Écritures de fin d'exercice présentes")
def inventaire(x):
    if x.en_cours or len(x.mois) < 10:
        return "exercice en cours ou de moins de dix mois"
    if not x.solde("7") or x.cherche("408", "418", "486", "487", "4286", "4386", "4486", "428", "438", "448"):
        return []
    return [constat(INFO, "Aucune écriture de rattachement à la clôture", "Ni facture à recevoir, ni charge à payer, ni charge constatée d'avance.", "Normal pour une comptabilité de trésorerie. Sinon, vérifier que la clôture est terminée.", nb=1)]


@controle("C04", "cloture", "Stock de clôture enregistré", "C. com. L123-12 (inventaire annuel)")
def stocks(x):
    if x.en_cours:
        return "exercice en cours"
    achats = x.solde("607", "601")
    cs = x.cherche("31", "32", "33", "34", "35", "36", "37")
    if cs:
        faux = [(c, x.solde(c)) for c in cs if x.comptes[c][0] >= NEGLIGEABLE and x.solde(c) == x.comptes[c][0]]
        if faux:
            return [constat(A_VERIFIER, "Stock identique à celui de l'ouverture", "Le stock n'a pas changé au centime près : l'inventaire de clôture n'a sans doute pas été passé.", "Obtenir l'inventaire et passer la variation de stock.", montant=sum(v for _, v in faux), exemples=[(compte(x, c), v) for c, v in faux], nb=len(faux))]
        return []
    if achats > 1_000_000 and achats > 0.1 * abs(x.solde("70")):
        return [constat(A_VERIFIER, "Achats de marchandises sans aucun stock", f"{euros(achats)} d'achats (601, 607) et aucun compte de stock.", "Demander l'inventaire de clôture, ou une attestation de stock nul.", montant=achats, nb=1)]
    return "pas d'activité de négoce"


@controle("C05", "cloture", "Provisions et dépréciations revues", "")
def provisions(x):
    if not x.an:
        return "pas d'à-nouveaux dans le fichier"
    cs = [c for c in x.cherche("15", "29", "39", "49", "59") if x.comptes[c][0] <= -NEGLIGEABLE]
    if not cs:
        return "pas de provision à l'ouverture"
    faux = [(c, x.solde(c)) for c in cs if not x.comptes[c][1] and not x.comptes[c][2]]
    if not faux:
        return []
    return [constat(A_VERIFIER, "Provisions inchangées depuis l'ouverture", "Une provision se justifie à chaque clôture. Une provision devenue sans objet doit être reprise en produit.", "Réunir le justificatif à jour, ou reprendre la provision.", montant=-sum(v for _, v in faux), exemples=[(compte(x, c), v) for c, v in faux], nb=len(faux))]


@controle("C06", "cloture", "Charges et produits tous deux présents")
def complete(x):
    produits, charges = -x.solde("7"), x.solde("6")
    if max(produits, charges) < 100_000:
        return "presque pas d'activité"
    if charges < produits * 0.01:
        quoi, reste = "Presque aucune charge", charges
    elif produits < charges * 0.01:
        quoi, reste = "Presque aucun produit", produits
    else:
        return []
    return [constat(A_VERIFIER, f"{quoi} dans la comptabilité", f"Produits {euros(produits)}, charges {euros(charges)}. Les journaux d'achats, de banque ou de ventes manquent peut-être dans l'export.",
                    "Vérifier que le fichier contient tous les journaux. Possible pour une société qui démarre ou qui n'a pas d'exploitation.", nb=1)]


if __name__ == "__main__":
    from controles_ecritures import REGISTRE
    REGISTRE[:] = [c for c in REGISTRE if c[1] in ("tiers", "tva", "resultat", "bilan", "social", "capitaux", "cloture")]
    sys.exit(lancer("Contrôle les comptes d'un FEC : tiers, TVA, résultat, bilan, social, capitaux, clôture."))
