#!/usr/bin/env python3
"""Contrôles des écritures, des à-nouveaux et de la trésorerie d'un FEC.

    python controles_ecritures.py 123456789FEC20251231.txt [--precedent 123456789FEC20241231.txt]

Chaque contrôle renvoie une liste de constats, ou une phrase s'il est sans objet pour ce fichier.
Sortie : 0 = rien à corriger, 1 = au moins un point à corriger, 2 = fichier illisible.
Bibliothèque standard uniquement.
"""
import argparse
import re
import sys
from collections import Counter, defaultdict
from datetime import timedelta

from analyse import Analyse, fin_de_mois
from lecture_fec import (A_CORRIGER, A_VERIFIER, INFO, FecIllisible, euros, jour, lire, nombre, part,
                         piece_conventionnelle, pluriel)

NEGLIGEABLE = 100          # 1 € : en dessous, un écart n'est pas relevé
ESPECES = 100_000          # 1 000 € : plafond de paiement en espèces (CMF, D112-3)
FAMILLES = {"forme": "Forme du fichier", "ecritures": "Écritures", "ouverture": "À-nouveaux", "tresorerie": "Trésorerie",
            "tiers": "Clients et fournisseurs", "tva": "TVA", "resultat": "Charges et produits", "bilan": "Immobilisations et emprunts",
            "social": "Personnel et organismes", "capitaux": "Associés, capitaux et impôt", "cloture": "Clôture"}
REGISTRE = []


def controle(code, famille, titre, source=""):
    """Inscrit une fonction de contrôle dans la liste exécutée par `executer`."""
    def deco(f):
        REGISTRE.append((code, famille, titre, source, f))
        return f
    return deco


def constat(niveau, titre, detail, action="", lignes=(), montant=None, exemples=(), nb=None):
    """lignes : objets Ligne concernés ; exemples : [(texte, centimes ou None)]."""
    lignes = list(lignes)
    return {"niveau": niveau, "titre": titre, "detail": detail, "action": action, "montant": montant,
            "nb": nb if nb is not None else len(lignes), "lignes": [o.n for o in lignes][:2000],
            "exemples": [[t, m] for t, m in list(exemples)[:200]]}


def compte(x, c):
    return f"{c} {x.libelles.get(c, '')}".strip()


def tiers(x, t):
    """Nom lisible d'un tiers : son libellé, puis son code."""
    code = t[1] or t[0]
    nom = x.noms.get(t, "")
    return f"{nom} ({code})" if nom and nom != code else code


def ref(o):
    """Repère court d'une ligne : date, journal, numéro d'écriture, libellé."""
    return f"{jour(o.date)}, {o.journal} n° {o.num or '—'}, {o.lib[:48].strip()}"


# -- Écritures -------------------------------------------------------------------------------
@controle("E01", "ecritures", "Total des débits égal au total des crédits", "PCG 921-1 (partie double)")
def equilibre(x):
    d, c = sum(o.debit for o in x.lignes), sum(o.credit for o in x.lignes)
    if d == c:
        return []
    return [constat(A_CORRIGER, "Le fichier n'est pas équilibré", f"Total des débits {euros(d)}, total des crédits {euros(c)}.",
                    "Réexporter le fichier : il manque des lignes, ou des montants sont mal lus.", montant=abs(d - c), nb=1)]


@controle("E02", "ecritures", "Chaque écriture est équilibrée", "PCG 921-1 ; BOI-CF-IOR-60-40-20 § 100")
def ecritures_equilibrees(x):
    if x.numerotation == "aucune":
        return "aucun numéro d'écriture dans le fichier"
    faux = [(sum(o.solde for o in l), l) for l in x.ecritures.values()]
    faux = sorted(((abs(s), l) for s, l in faux if s), key=lambda y: -y[0])
    if not faux:
        return []
    jours = defaultdict(int)
    for o in x.lignes:
        jours[(o.journal, o.date)] += o.solde
    if len(faux) > 0.2 * len(x.ecritures) and not any(jours.values()):
        return [constat(A_CORRIGER, "EcritureNum ne désigne pas une écriture complète",
                        f"{nombre(len(faux))} numéros sur {nombre(len(x.ecritures))} ne sont pas équilibrés, alors que chaque journée de journal l'est. Le numéro exporté est sans doute un numéro de ligne ou de pièce.",
                        "Revoir le paramétrage de l'export : toutes les lignes d'une écriture portent le même numéro.", nb=len(faux))]
    return [constat(A_CORRIGER, pluriel(len(faux), "écriture déséquilibrée", "écritures déséquilibrées"),
                    f"Le débit et le crédit diffèrent, au plus de {euros(faux[0][0])}.", "Corriger ces écritures dans le logiciel, puis réexporter.",
                    [o for _, l in faux[:300] for o in l], sum(s for s, _ in faux), [(ref(l[0]), s) for s, l in faux], len(faux))]


@controle("E03", "ecritures", "Numérotation continue des écritures", "BOI-CF-IOR-60-40-20 § 100")
def numerotation(x):
    if x.numerotation == "aucune":
        return "aucun numéro d'écriture dans le fichier"
    series = defaultdict(dict)
    for k, l in x.ecritures.items():
        m = re.fullmatch(r"(.*?)(\d{1,15})", k[0])
        if m:
            series[(l[0].journal if x.numerotation == "journal" else "", m[1])].setdefault(int(m[2]), l[0])
    trous, manquants, recul = [], 0, []
    for (j, prefixe), nums in series.items():
        s = sorted(nums)
        if len(s) < 3 or (s[-1] - s[0] + 1) > 20 * len(s):   # identifiants techniques, pas une suite
            continue
        for a, b in zip(s, s[1:]):
            if b - a > 1:
                manquants += b - a - 1
                quoi = f"n° {prefixe}{a + 1}" if b - a == 2 else f"n° {prefixe}{a + 1} à {prefixe}{b - 1}"
                trous.append((f"{'journal ' + j + ', ' if j else ''}{quoi}", nums[a]))
        dates = [(nums[n].vdate, nums[n]) for n in s if nums[n].vdate and nums[n].nature != "an"]
        recul += [b[1] for a, b in zip(dates, dates[1:]) if b[0] < a[0]]
    r = []
    mode = "propre à chaque journal" if x.numerotation == "journal" else "unique pour tout le fichier"
    if manquants:
        r.append(constat(A_CORRIGER, f"{pluriel(manquants, 'numéro manque', 'numéros manquent')} dans la suite des écritures",
                         f"La numérotation est {mode}. Elle doit être croissante et sans rupture : un trou laisse penser qu'une écriture a été supprimée.",
                         "Retrouver ces écritures, ou expliquer la rupture dans le descriptif (changement de logiciel, brouillard supprimé).",
                         [o for _, o in trous], exemples=[(t, None) for t, _ in trous], nb=manquants))
    if recul:
        r.append(constat(A_VERIFIER, "La numérotation ne suit pas l'ordre de validation",
                         f"{pluriel(len(recul), 'écriture porte', 'écritures portent')} un numéro supérieur à celui d'une écriture validée après.",
                         "Vérifier que l'export numérote les écritures à leur validation.", recul, exemples=[(ref(o), None) for o in recul]))
    if x.numerotation == "journal":
        r.append(constat(INFO, "La numérotation est propre à chaque journal", "C'est admis, à condition de l'indiquer.", "Le préciser dans le descriptif remis avec le fichier.", nb=1))
    return r


@controle("E04", "ecritures", "Une seule date et un seul journal par écriture", "BOI-CF-IOR-60-40-20 § 100")
def ecriture_homogene(x):
    if x.numerotation == "aucune":
        return "aucun numéro d'écriture dans le fichier"
    faux = [l for l in x.ecritures.values() if l[0].nature != "an" and len({o.date for o in l}) > 1]
    if not faux:
        return []
    return [constat(A_VERIFIER, pluriel(len(faux), "écriture porte", "écritures portent") + " plusieurs dates", "Un même numéro regroupe des lignes de dates différentes. Ce sont peut-être plusieurs opérations centralisées.",
                    "Vérifier que chaque opération a sa propre écriture.", [o for l in faux for o in l], exemples=[(ref(l[0]), None) for l in faux], nb=len(faux))]


@controle("E05", "ecritures", "Dates comprises dans l'exercice", "BOI-CF-IOR-60-40-20 § 50 et 120")
def dates_exercice(x):
    if x.cloture_annoncee:
        return [constat(A_CORRIGER, "La date du nom de fichier ne correspond pas au contenu", f"Le nom annonce une clôture au {jour(x.cloture_annoncee)}, mais les écritures vont jusqu'au {jour(max(o.date for o in x.lignes if o.date))}. "
                        f"Les contrôles retiennent un exercice clos le {jour(x.cloture)}.", "Renommer le fichier, ou exporter le bon exercice.", nb=1)]
    hors = [o for o in x.lignes if o.date and x.debut and (o.date > x.cloture or (o.date < x.debut and o.nature != "an"))]
    if not hors:
        return []
    n = len({o.cle for o in hors})
    d = sorted({o.date for o in hors})
    return [constat(A_CORRIGER, pluriel(n, "écriture datée", "écritures datées") + " hors de l'exercice",
                    f"L'exercice va du {jour(x.debut)} au {jour(x.cloture)}, mais des écritures sont datées du {jour(d[0])}" + (f" au {jour(d[-1])}" if len(d) > 1 else "") + ".",
                    "Corriger la date, ou exporter le bon exercice.", hors, sum(o.debit for o in hors), [(ref(o), o.solde) for o in hors], n)]


@controle("E06", "ecritures", "Validation des écritures à temps", "PCG 921-3 et 921-4 ; BOI-BIC-DECLA-30-10-20-40 § 80 à 140")
def validation(x):
    val = Counter(o.vdate for o in x.lignes if o.vdate)
    if not val:
        return "aucune date de validation dans le fichier"
    r = []
    futures = [o for o in x.lignes if o.vdate and o.vdate > x.aujourdhui]
    if futures:
        r.append(constat(A_CORRIGER, "Dates de validation dans le futur", f"{pluriel(len(futures), 'ligne')} validées après le {jour(x.aujourdhui)}.", "Vérifier l'horloge ou l'export du logiciel.", futures))
    avant = [o for o in x.lignes if o.vdate and o.date and o.vdate < o.date - timedelta(days=31) and o.nature != "an"]
    if avant:
        r.append(constat(A_VERIFIER, "Écritures validées bien avant leur date", f"{pluriel(len(avant), 'ligne')} validées plus d'un mois avant la date de l'écriture.",
                         "Vérifier la date de ces écritures : c'est souvent une erreur de mois ou d'année.", avant, exemples=[(ref(o), o.solde) for o in avant]))
    if x.en_cours:
        return r
    derniere = max(val)
    tard = [o for o in x.lignes if o.vdate and o.vdate > x.cloture + timedelta(days=366)]
    seule = f"Toutes les écritures ont été validées le même jour, le {jour(derniere)}" if len(val) == 1 else f"La dernière validation date du {jour(derniere)}"
    mois = round((derniere - x.cloture).days / 30.4)
    if tard:
        r.append(constat(A_VERIFIER, "Écritures validées plus d'un an après la clôture", f"{seule}, soit {mois} mois après la clôture. La clôture informatique doit intervenir avant la fin de l'exercice suivant.",
                         "Vérifier que ce fichier est bien identique aux comptes déposés, et clôturer les exercices plus tôt.", tard))
    elif (derniere - x.cloture).days > 150:
        r.append(constat(A_VERIFIER, "Validation postérieure au dépôt de la liasse", f"{seule}, soit {mois} mois après la clôture, donc sans doute après le dépôt de la liasse.",
                         "Vérifier que le résultat et le bilan de ce fichier sont ceux de la liasse déposée. À l'avenir, valider avant le dépôt.", nb=sum(n for d, n in val.items() if (d - x.cloture).days > 150)))
    elif len(val) == 1 and (derniere - x.cloture).days > 31:
        r.append(constat(INFO, "Validation unique en fin d'exercice", f"{seule}. Rien ne prouve que les écritures étaient figées en cours d'année.",
                         "Valider les journaux chaque mois, ou au moins à chaque déclaration de TVA.", nb=1))
    return r


FLOU = re.compile(r"(?i)\?{2,}|\b[àa] (voir|justifier|classer|identifier|v[ée]rifier|d[ée]finir|r[ée]gulariser)\b|\binconnue?s?\b|\bje ne sais\b|"
                  r"(facture|justif\w*|pi[èe]ce)s? (manquante?s?|absente?s?|non re[çc]ue?s?)|\b(sans|manque) (facture|justif\w*|pi[èe]ce)|\battente (facture|justif\w*|pi[èe]ce|info\w*)")


@controle("E07", "ecritures", "Libellés sans doute en suspens")
def libelles_en_suspens(x):
    l = [o for o in x.lignes if o.nature != "an" and FLOU.search(o.lib) and abs(o.solde) >= NEGLIGEABLE]
    vus, gardes = set(), []
    for o in l:
        if o.cle not in vus:
            vus.add(o.cle)
            gardes.append(o)
    if not gardes:
        return []
    return [constat(A_VERIFIER, pluriel(len(gardes), "écriture dont le libellé annonce", "écritures dont le libellé annonce") + " une question en suspens",
                    "Leur libellé contient « ?? », « à voir », « facture manquante », « inconnu »…", "Obtenir la pièce ou la réponse, puis corriger l'imputation et le libellé.",
                    l, sum(abs(o.solde) for o in gardes), [(ref(o), abs(o.solde)) for o in gardes], len(gardes))]


@controle("E08", "ecritures", "Pas d'écriture de solde des comptes 6 et 7", "LPF A47 A-1, VII")
def solde_gestion(x):
    if not x.solde_67:
        return []
    return [constat(A_CORRIGER, "L'écriture qui solde les charges et les produits est dans le fichier", "Un FEC s'arrête avant cette écriture. Elle a été écartée des calculs qui suivent.",
                    "Réexporter le fichier sans les écritures de solde des comptes de charges et de produits.", x.solde_67, nb=1)]


# -- À-nouveaux ------------------------------------------------------------------------------
@controle("O01", "ouverture", "À-nouveaux présents et identifiables", "BOI-CF-IOR-60-40-20 § 50, 100 et 110")
def a_nouveaux(x):
    if not x.an:
        bilan = any(c[:1] in "12345" for c in x.comptes)
        return [constat(A_VERIFIER, "Aucune écriture d'à-nouveaux", "C'est normal pour un premier exercice seulement. Sinon le fichier est incomplet et tous les soldes de bilan sont faux.",
                        "Confirmer que c'est le premier exercice, ou réexporter avec les à-nouveaux.", nb=1)] if bilan else "pas de compte de bilan"
    r = []
    g = [o for o in x.an if o.compte[:1] in "67"]
    if g:
        r.append(constat(A_CORRIGER, "Des charges ou des produits dans les à-nouveaux", "Les comptes 6 et 7 repartent de zéro à chaque exercice. Le résultat est faussé.",
                         "Réaffecter ces montants au compte de résultat (12).", g, abs(sum(o.solde for o in g)), [(f"{compte(x, o.compte)}", o.solde) for o in g]))
    if x.an_devine:
        o = x.an[0]
        r.append(constat(A_VERIFIER, "Les à-nouveaux ne sont pas identifiables", f"L'écriture n° {o.num} du journal {o.journal} (« {o.jlib} ») ressemble au bilan d'ouverture, mais ni le journal ni le libellé ne le disent.",
                         "Nommer le journal ou l'écriture « À-nouveaux », ou l'expliquer dans le descriptif.", x.an, nb=1))
    if x.numerotation == "unique" and not x.an_devine:
        def rang(o):
            m = re.search(r"\d+$", o.num)
            return int(m[0]) if m else 0
        num_an = min(rang(o) for o in x.an)
        avant = sum(1 for l in x.ecritures.values() if l[0].nature != "an" and rang(l[0]) < num_an)
        if avant:
            r.append(constat(INFO, "Les à-nouveaux ne portent pas les premiers numéros", f"{pluriel(avant, 'écriture porte', 'écritures portent')} un numéro plus petit. C'est admis si les à-nouveaux restent identifiables.",
                             f"Indiquer dans le descriptif que les à-nouveaux sont dans le journal {x.an[0].journal}.", nb=avant))
    return r


def soldes_bilan(x, fin):
    """Soldes de bilan par compte : à la clôture (fin) ou à l'ouverture, classe 12 regroupée avec le résultat."""
    s = defaultdict(int)
    for c, t in x.comptes.items():
        v = t[0] + t[1] - t[2] if fin else t[0]
        if v:
            s["résultat et report (11, 12)" if c[:2] in ("11", "12") or c[:1] in "67" else c] += v
    return s


@controle("O02", "ouverture", "À-nouveaux égaux à la clôture précédente", "C. com. L123-19")
def continuite(x):
    p = x.precedent
    if p is None:
        return "FEC de l'exercice précédent non fourni"
    if not x.an:
        return "pas d'à-nouveaux dans le fichier"
    r = []
    if p.cloture and x.debut and abs((x.debut - p.cloture).days - 1) > 3:
        r.append(constat(A_VERIFIER, "Les deux exercices ne se suivent pas", f"Le fichier précédent finit le {jour(p.cloture)}, celui-ci commence le {jour(x.debut)}.", "Fournir le FEC de l'exercice qui précède immédiatement.", nb=1))
        return r
    a, b = soldes_bilan(p, True), soldes_bilan(x, False)
    # Comparaison compte par compte, puis par racine de trois chiffres si le plan de comptes a changé
    ecarts = {c: b.get(c, 0) - a.get(c, 0) for c in {*a, *b} if abs(b.get(c, 0) - a.get(c, 0)) >= NEGLIGEABLE}
    racines = defaultdict(int)
    for c, v in ecarts.items():
        racines[c if c.startswith("r") else c[:3]] += v
    def racine(k):
        return next((y.libelles[c] for y in (x, p) for c in y.cherche(k) if c in ecarts), "")
    vrais = {k: v for k, v in racines.items() if abs(v) >= NEGLIGEABLE}
    if vrais:
        ex = sorted(vrais.items(), key=lambda y: (-abs(y[1]), y[0]))
        r.append(constat(A_CORRIGER, "Le bilan d'ouverture ne reprend pas la clôture précédente",
                         f"{pluriel(len(vrais), 'poste diffère', 'postes diffèrent')} entre la clôture du {jour(p.cloture)} et les à-nouveaux. Des écritures ont sans doute été modifiées après coup dans l'exercice précédent.",
                         "Comparer les deux balances, puis corriger les à-nouveaux ou expliquer l'écart.",
                         montant=max(abs(v) for v in vrais.values()), exemples=[(k if k.startswith("r") else f"{k} {racine(k)}", v) for k, v in ex], nb=len(vrais)))
    elif ecarts:
        ex = sorted(ecarts.items(), key=lambda y: (-abs(y[1]), y[0]))
        r.append(constat(INFO, "Des comptes ont changé de numéro entre les deux exercices", f"Les totaux sont repris, mais {pluriel(len(ecarts), 'compte diffère', 'comptes diffèrent')} dans le détail.",
                         "Garder la table de passage entre anciens et nouveaux comptes.", exemples=[(compte(x, c), v) for c, v in ex], nb=len(ecarts)))
    return r


# -- Trésorerie ------------------------------------------------------------------------------
def par_jour(x, comptes):
    """Suite (date, solde de fin de journée, dernière ligne) d'un ensemble de comptes."""
    jours = defaultdict(list)
    ouverture = 0
    for c in comptes:
        for o in x.par_compte[c]:
            if o.nature == "an":
                ouverture += o.solde
            elif o.date:
                jours[o.date].append(o)
    s, r = ouverture, [(x.debut, ouverture, None)]
    for d in sorted(jours):
        s += sum(o.solde for o in jours[d])
        r.append((d, s, jours[d][-1]))
    return r


def periodes(suite, test):
    """Périodes consécutives où test(solde) est vrai : (début, fin ou None, pire solde, date du pire, ligne)."""
    r, enc = [], None
    for d, s, o in suite:
        if test(s):
            if enc is None:
                enc = [d, None, s, d, o]
            elif abs(s) > abs(enc[2]):
                enc[2:] = [s, d, o]
        elif enc:
            enc[1] = d
            r.append(enc)
            enc = None
    return r + ([enc] if enc else [])


@controle("T01", "tresorerie", "Caisse jamais créditrice", "CAA Versailles, 9 mars 2023, n° 20VE03108")
def caisse(x):
    caisses = x.cherche("53")
    if not caisses:
        return "pas de compte de caisse (53)"
    r = []
    for c in caisses:
        suite = par_jour(x, [c])
        p = periodes(suite, lambda s: s <= -NEGLIGEABLE)
        if not p:
            continue
        pire = min(p, key=lambda y: y[2])
        exemples = [(f"du {jour(y[0])} " + (f"au {jour(y[1])}" if y[1] else "à la fin de l'exercice"), y[2]) for y in sorted(p, key=lambda y: y[2])]
        # Solde au dernier jour de chaque mois : négatif, l'erreur est certaine
        mois = {}
        for d, s, _ in suite:
            mois[(d.year, d.month)] = s
        faux = {m for m, s in mois.items() if s <= -NEGLIGEABLE}
        pire_txt = f"jusqu'à {euros(pire[2])} le {jour(pire[3])}"
        if faux:
            r.append(constat(A_CORRIGER, f"Caisse créditrice ({c})", f"Une caisse ne peut pas être négative. Elle l'est {pire_txt}, et l'est encore {'à la fin d\'un mois' if len(faux) == 1 else 'à la fin de ' + str(len(faux)) + ' mois'}. "
                             "L'administration y voit une recette non comptabilisée et peut rejeter la comptabilité.",
                             "Retrouver la recette, l'apport ou le retrait oublié, ou la date fausse.", [y[4] for y in p if y[4]], abs(pire[2]), exemples, len(p)))
        else:
            r.append(constat(A_VERIFIER, f"Caisse négative en cours de mois ({c})", f"Elle passe {pluriel(len(p), 'fois', 'fois')} sous zéro, {pire_txt}, mais redevient positive à chaque fin de mois. "
                             "C'est le cas quand les recettes sont saisies en une fois en fin de mois.",
                             "Saisir les recettes au jour le jour ou joindre le livre de caisse : les juges retiennent l'irrégularité même si la caisse est positive à la clôture.",
                             [y[4] for y in p if y[4]], abs(pire[2]), exemples, len(p)))
    return r


@controle("T02", "tresorerie", "Paiements en espèces de plus de 1 000 €", "Code monétaire et financier, L112-6 et D112-3")
def especes(x):
    if not x.cherche("53"):
        return "pas de compte de caisse (53)"
    paye, recu = [], []
    entrees = Counter((o.compte, o.date.year, o.date.month) for o in x.lignes_de("53") if o.date and o.solde > 0)
    for o in x.lignes_de("53"):
        if o.nature or not o.date:
            continue
        contre = {y.compte[:2] for y in x.ecritures[o.cle] if y.compte[:2] != "53"}
        if contre & {"58", "51"}:
            continue
        if o.solde < -ESPECES and contre & {"40", "60", "61", "62"}:
            paye.append(o)
        # Une ou deux entrées dans le mois : c'est la recette du mois, pas un règlement
        elif o.solde > ESPECES and "41" in contre and entrees[(o.compte, o.date.year, o.date.month)] > 2:
            recu.append(o)
    l = paye + recu
    if not l:
        return []
    quoi = " et ".join(t for t in (pluriel(len(paye), "paiement") if paye else "", pluriel(len(recu), "encaissement") if recu else "") if t)
    return [constat(A_VERIFIER, "Règlements en espèces au-dessus de 1 000 €", f"{quoi} au-dessus du plafond légal.",
                    "Vérifier qu'il s'agit d'un seul règlement et non d'un cumul. Au-delà du plafond, le règlement en espèces est interdit.", l, sum(abs(o.solde) for o in l), [(ref(o), abs(o.solde)) for o in l])]


@controle("T03", "tresorerie", "Apports en espèces de l'exploitant ou des associés")
def apports_especes(x):
    if not x.cherche("53"):
        return "pas de compte de caisse (53)"
    l = []
    for o in x.lignes_de("53"):
        if o.solde > NEGLIGEABLE and not o.nature and {y.compte[:3] for y in x.ecritures[o.cle] if y.solde < 0} & {"455", "108"}:
            l.append(o)
    if not l:
        return []
    return [constat(A_VERIFIER, "Apports en espèces dans la caisse", f"{pluriel(len(l), 'apport')} depuis un compte d'associé ou d'exploitant. L'administration demande l'origine des fonds.",
                    "Garder un justificatif (retrait bancaire personnel).", l, sum(o.solde for o in l), [(ref(o), o.solde) for o in l])]


@controle("T04", "tresorerie", "Virements internes soldés (58)")
def virements_internes(x):
    cs = x.cherche("58")
    if not cs:
        return "pas de compte de virements internes (58)"
    faux = [(c, x.solde(c)) for c in cs if abs(x.solde(c)) >= NEGLIGEABLE]
    if not faux:
        return []
    s = sum(v for _, v in faux)
    return [constat(A_VERIFIER if x.en_cours else A_CORRIGER, "Virements internes non soldés", f"Le compte 58 doit être à zéro : un virement n'a été saisi que d'un côté. Solde total {euros(s)}.",
                    "Pointer le compte et saisir la banque ou la caisse manquante.", [o for c, _ in faux for o in x.par_compte[c] if not o.let], abs(s) or max(abs(v) for _, v in faux), [(compte(x, c), v) for c, v in faux], len(faux))]


@controle("T05", "tresorerie", "Relevés bancaires tous saisis")
def releves(x):
    cs = x.cherche("512")
    if not cs:
        return "pas de compte bancaire (512)"
    n = len(x.mois)
    if n < 6:
        return "période trop courte"
    r = []
    for c in cs:
        actifs = {(o.date.year, o.date.month) for o in x.lignes_de(c) if o.date}
        trous = [m for m in x.mois if m not in actifs and actifs and min(actifs) < m < max(actifs)]
        if len(actifs) >= 0.6 * n and 0 < len(trous) <= 3:
            r.append((c, trous))
    if not r:
        return []
    return [constat(A_VERIFIER, "Mois sans mouvement bancaire", "Un relevé n'a peut-être pas été saisi sur un compte mouvementé les autres mois.", "Vérifier la présence du relevé et le solde de fin de mois.",
                    exemples=[(f"{compte(x, c)} : " + ", ".join(f"{m:02d}/{a}" for a, m in t), None) for c, t in r], nb=sum(len(t) for _, t in r))]


@controle("T06", "tresorerie", "Banque à découvert à la clôture")
def decouvert(x):
    faux = [(c, x.solde(c)) for c in x.cherche("512", "514", "517") if x.solde(c) <= -NEGLIGEABLE]
    if not faux:
        return [] if x.cherche("51") else "pas de compte bancaire"
    return [constat(INFO, "Compte bancaire créditeur", "La banque est à découvert dans la comptabilité.", "Comparer au relevé. S'il s'agit d'un découvert réel, le présenter au passif (519).",
                    montant=-sum(v for _, v in faux), exemples=[(compte(x, c), v) for c, v in faux], nb=len(faux))]


@controle("T07", "tresorerie", "Chèques et cartes à encaisser à jour (511)")
def valeurs_a_encaisser(x):
    cs = x.cherche("511")
    if not cs:
        return "pas de compte 511"
    r = []
    neg = [(c, x.solde(c)) for c in cs if x.solde(c) <= -NEGLIGEABLE]
    if neg:
        r.append(constat(A_VERIFIER, "Valeurs à l'encaissement créditrices (511)", "La banque a encaissé plus que ce qui a été enregistré : une recette manque peut-être."
                         + (f" L'écart existait déjà à l'ouverture ({euros(avant)})." if (avant := sum(x.comptes[c][0] for c, _ in neg)) <= -NEGLIGEABLE else ""), "Pointer les remises et retrouver la recette.",
                         montant=-sum(v for _, v in neg), exemples=[(compte(x, c), v) for c, v in neg], nb=len(neg)))
    vieux = [(c, min(x.comptes[c][0] - x.comptes[c][2], x.solde(c))) for c in cs if x.comptes[c][0] - x.comptes[c][2] >= NEGLIGEABLE]
    vieux = [(c, v) for c, v in vieux if v >= NEGLIGEABLE]
    if vieux:
        r.append(constat(A_VERIFIER, "Valeurs à l'encaissement depuis plus d'un exercice (511)", "Ces chèques ou cartes figuraient déjà à l'ouverture et n'ont pas été encaissés.", "Vérifier l'encaissement, ou passer la perte.",
                         montant=sum(v for _, v in vieux), exemples=[(compte(x, c), v) for c, v in vieux], nb=len(vieux)))
    return r


# À gravité égale, ce qui compte le plus pour le dossier passe devant
PRIORITE = ("E01 E02 F06 F04 K01 T01 C06 K04 O02 O01 E05 E08 C01 T04 E03 R05 R06 V01 V02 V03 I01 I05 T07 K02 C04 C02 T02 T03 E07 V04 V05 R01 R02 R04 P07 R03 S02 S03 S01 "
            "P10 K05 K03 P06 P05 P02 P03 P04 P08 I02 I03 I04 C05 R07 R08 T05 E06 E04 P01 P09").split()


def trier(constats, x):
    """Gravité, puis montants significatifs (1 % de l'activité), puis importance du contrôle."""
    rang = {A_CORRIGER: 0, A_VERIFIER: 1, INFO: 2}
    poids = max(100_000, abs(x.solde("7")) // 100, abs(x.solde("6")) // 100)

    def cle(c):
        importance = PRIORITE.index(c["code"]) if c["code"] in PRIORITE else 99
        significatif = c["montant"] >= poids if c["montant"] is not None else importance < 13
        return rang[c["niveau"]], not significatif, importance, -(c["montant"] or 0)
    return sorted(constats, key=cle)


def executer(x, codes=None, seuil=5000):
    """Lance les contrôles inscrits ; renvoie (liste des contrôles avec leur état, liste des constats)."""
    faits, constats = [], []
    for code, famille, titre, source, f in REGISTRE:
        if codes and code not in codes:
            continue
        r = f(x)
        etat = {"code": code, "famille": famille, "titre": titre, "source": source, "etat": "ok", "note": ""}
        if isinstance(r, str):
            etat.update(etat="sans objet", note=r)
        else:
            for c in r:
                c.update(code=code, famille=famille, source=source)
                # Un écart sous le seuil reste visible, mais ne doit pas détourner l'attention
                c["mineur"] = c["niveau"] != INFO and code[0] not in "EO" and code != "T01" and c["montant"] is not None and c["montant"] < seuil
                if c["mineur"]:
                    c["niveau"] = INFO
            constats += r
            if r:
                etat["etat"] = next(n for n in (A_CORRIGER, A_VERIFIER, INFO) if any(c["niveau"] == n for c in r))
        faits.append(etat)
    return faits, constats


def lancer(description):
    """Ligne de commande commune aux fichiers de contrôles."""
    p = argparse.ArgumentParser(description=description)
    p.add_argument("fichier")
    p.add_argument("--precedent", help="FEC de l'exercice précédent")
    a = p.parse_args()
    try:
        x = Analyse(lire(a.fichier))
        x.precedent = Analyse(lire(a.precedent)) if a.precedent else None
        x.forme = ""
    except FecIllisible as e:
        print(f"Fichier refusé : {e}.", file=sys.stderr)
        return 2
    faits, constats = executer(x)
    constats = trier(constats, x)
    noms = {A_CORRIGER: "À CORRIGER", A_VERIFIER: "À VÉRIFIER", INFO: "INFORMATION"}
    for niv in noms:
        for c in constats:
            if c["niveau"] == niv:
                print(f"[{noms[niv]}] {c['code']} {c['titre']}" + (f" — {euros(c['montant'])}" if c["montant"] else "") + f" : {c['detail']}")
                for t, m in c["exemples"][:6]:
                    print(f"      {t}" + (f" : {euros(m)}" if m is not None else ""))
    print(f"{len(faits)} contrôles : {sum(f['etat'] == 'ok' for f in faits)} sans anomalie, {sum(f['etat'] == 'sans objet' for f in faits)} sans objet, {pluriel(len(constats), 'constat')}.")
    return 1 if any(c["niveau"] == A_CORRIGER for c in constats) else 0


if __name__ == "__main__":
    sys.exit(lancer("Contrôle les écritures, les à-nouveaux et la trésorerie d'un FEC."))
