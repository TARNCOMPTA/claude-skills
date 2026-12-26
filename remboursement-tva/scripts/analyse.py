#!/usr/bin/env python3
"""Prépare un FEC lu pour les contrôles : exercice, écritures, à-nouveaux, soldes par compte.

    python analyse.py 123456789FEC20251231.txt            # balance et chiffres clés
    python analyse.py 123456789FEC20251231.txt --compte 401

Sortie : 0 = balance affichée, 2 = fichier illisible. Bibliothèque standard uniquement.
"""
import argparse
import re
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta

from lecture_fec import FecIllisible, euros, jour, lire, nombre

AN = re.compile(r"(?i)\b(a|à)[ -]?nouveaux?\b|\bnouveaux?\b|\bRAN\b|\bANO?U?V?\b|report\b.*(solde|nouveau)|bilan d'ouverture|r[ée]ouverture")
EXTOURNE = re.compile(r"(?i)^\W*(ext|extou?rne?s?|contre-?passation|cp)\b|\bextourn")


def fin_de_mois(d):
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def un_an_avant(d):
    """Premier jour de l'exercice de douze mois qui finit le jour d."""
    try:
        return d.replace(year=d.year - 1) + timedelta(days=1)
    except ValueError:
        return date(d.year - 1, 3, 1)


class Analyse:
    """Écritures regroupées et soldes. Tous les montants sont en centimes, débit positif."""

    def __init__(self, fec, cloture=None, debut=None, aujourdhui=None):
        self.fec, self.lignes = fec, fec.lignes
        self.aujourdhui = aujourdhui or date.today()
        dates = sorted(o.date for o in self.lignes if o.date)
        self.cloture = cloture or fec.cloture_nom or (fin_de_mois(dates[-1]) if dates else None)
        self.cloture_deduite = not (cloture or fec.cloture_nom)
        self.cloture_annoncee = None
        if self.cloture and not cloture and dates:
            dedans = sum(self.cloture - timedelta(days=735) < d <= self.cloture for d in dates)
            if dedans < 0.5 * len(dates):   # le nom du fichier ne correspond pas à son contenu
                self.cloture_annoncee, self.cloture = self.cloture, fin_de_mois(dates[-1])
        self._ecritures()
        self._a_nouveaux(dates)
        self._debut(debut, dates)
        self._extournes_et_solde()
        self._soldes()
        self.en_cours = bool(self.cloture and self.cloture >= self.aujourdhui)
        fin = min(self.cloture, dates[-1]) if self.en_cours and dates else self.cloture
        self.mois = self._mois(self.debut, fin) if self.debut and fin else []

    # -- écritures ---------------------------------------------------------------------------
    def _ecritures(self):
        """Une écriture = un numéro, seul (numérotation unique) ou avec son journal."""
        journaux = defaultdict(set)
        for o in self.lignes:
            if o.num:
                journaux[o.num].add(o.journal)
        partages = sum(len(v) > 1 for v in journaux.values())
        self.numerotation = "aucune" if not journaux else "journal" if partages else "unique"
        self.ecritures = defaultdict(list)
        for o in self.lignes:
            if not o.num:
                o.cle = ("", o.journal, str(o.date), o.piece)
            elif self.numerotation == "unique":
                o.cle = (o.num,)
            else:
                o.cle = (o.num, o.journal)
            self.ecritures[o.cle].append(o)

    def _a_nouveaux(self, dates):
        """Repère les à-nouveaux par le journal, le libellé, ou à défaut la forme de l'écriture."""
        self.an, self.an_devine = [], False
        journaux = {}
        for o in self.lignes:
            if o.journal not in journaux:
                journaux[o.journal] = bool(AN.search(o.jlib) or re.fullmatch(r"(?i)ANO?|RAN|ANOUV|NOUV", o.journal))
        for k, l in self.ecritures.items():
            if journaux[l[0].journal]:
                self.an += l
        if not self.an and dates:
            debut = dates[0]
            for k, l in self.ecritures.items():
                if l[0].date and (l[0].date - debut).days <= 31 and len(l) >= 3:
                    dits = sum(bool(AN.search(o.lib)) for o in l) >= 0.8 * len(l)
                    racines = {o.compte[:2] for o in l}
                    forme = (l[0].date == debut and all(o.compte[:1] in "12345" for o in l) and len(racines) >= 3
                             and racines & {"10", "11", "12"} and any(o.compte[:1] in "25" for o in l) and len(l) >= 6)
                    if dits or forme:
                        self.an += l
                        self.an_devine = not dits
                        if forme and not dits:
                            break
        for o in self.an:
            o.nature = "an"

    def _debut(self, debut, dates):
        self.debut = debut
        if debut or not self.cloture:
            return
        normal = un_an_avant(self.cloture)
        if self.an:
            d = Counter(o.date for o in self.an if o.date).most_common(1)
            if d and timedelta(0) < self.cloture - d[0][0] < timedelta(days=735):
                # À-nouveaux parfois datés de la clôture précédente
                self.debut = d[0][0] if d[0][0].day == 1 else d[0][0] + timedelta(days=1)
                return
        # Premier exercice : il peut durer plus de douze mois
        avant = [d for d in dates if self.cloture - timedelta(days=735) < d < normal]
        dedans = [d for d in dates if d >= normal]
        capital = any(o.date in avant and o.compte[:3] in ("101", "108") for o in self.lignes) if avant else False
        if avant and not self.an and (len(avant) >= 9 or capital):
            self.debut = avant[0]
        elif dedans and not self.an and (dedans[0] - normal).days > 45:
            self.debut = dedans[0]
        else:
            self.debut = normal

    def _extournes_et_solde(self):
        """Extournes de début d'exercice, et écriture qui solde les comptes 6 et 7 (à exclure d'un FEC)."""
        for l in self.ecritures.values():
            o = l[0]
            if o.nature:
                continue
            if o.date and self.debut and 0 <= (o.date - self.debut).days <= 62 and (
                    EXTOURNE.search(o.jlib) or sum(bool(EXTOURNE.search(x.lib)) for x in l) > len(l) / 2):
                for x in l:
                    x.nature = "extourne"
        self.solde_67 = []
        gestion = defaultdict(int)
        for o in self.lignes:
            if o.compte[:1] in "67":
                gestion[o.compte] += o.solde
        for l in self.ecritures.values():
            c67 = {o.compte for o in l if o.compte[:1] in "67"}
            if (len(c67) >= 5 and l[0].date == self.cloture and any(o.compte[:2] == "12" for o in l)
                    and all(o.compte[:1] in "67" or o.compte[:2] == "12" for o in l)
                    and sum(gestion[c] == 0 for c in c67) >= 0.9 * len(c67)):
                self.solde_67 += l
        for o in self.solde_67:
            o.nature = "solde"

    # -- soldes ------------------------------------------------------------------------------
    def _soldes(self):
        """Par compte et par tiers : [à-nouveaux, débits, crédits], hors écriture de solde des comptes 6 et 7."""
        self.comptes, self.tiers = {}, {}
        self.libelles, self.noms = {}, {}
        self.par_compte = defaultdict(list)
        for o in self.lignes:
            if o.nature == "solde":
                continue
            self.par_compte[o.compte].append(o)
            self.libelles.setdefault(o.compte, o.clib)
            for table, cle in ((self.comptes, o.compte), (self.tiers, o.tiers)):
                t = table.get(cle)
                if t is None:
                    t = table[cle] = [0, 0, 0]
                if o.nature == "an":
                    t[0] += o.solde
                else:
                    t[1] += o.debit
                    t[2] += o.credit
            self.noms.setdefault(o.tiers, o.alib or o.clib)
        self.triees = sorted(self.comptes)

    @staticmethod
    def _mois(a, b):
        r = []
        while (a.year, a.month) <= (b.year, b.month):
            r.append((a.year, a.month))
            a = (a.replace(day=1) + timedelta(days=32)).replace(day=1)
        return r

    def cherche(self, *racines, sauf=()):
        return [c for c in self.triees if c.startswith(racines) and not (sauf and c.startswith(tuple(sauf)))]

    def solde(self, *racines, sauf=()):
        """Solde final, débit positif."""
        return sum(sum((t[0], t[1], -t[2])) for t in (self.comptes[c] for c in self.cherche(*racines, sauf=sauf)))

    def ouverture(self, *racines, sauf=()):
        return sum(self.comptes[c][0] for c in self.cherche(*racines, sauf=sauf))

    def debits(self, *racines, sauf=()):
        return sum(self.comptes[c][1] for c in self.cherche(*racines, sauf=sauf))

    def credits(self, *racines, sauf=()):
        return sum(self.comptes[c][2] for c in self.cherche(*racines, sauf=sauf))

    def lignes_de(self, *racines, sauf=(), an=False):
        """Lignes des comptes demandés, sans les à-nouveaux sauf demande."""
        for c in self.cherche(*racines, sauf=sauf):
            for o in self.par_compte[c]:
                if an or o.nature != "an":
                    yield o

    @property
    def resultat(self):
        return -self.solde("6", "7")

    def chiffres(self):
        """Chiffres clés : (libellé, montant de clôture, montant d'ouverture ou None)."""
        def bilan(sens, *r, sauf=()):
            return sens * self.solde(*r, sauf=sauf), (sens * self.ouverture(*r, sauf=sauf) if self.an else None)
        cp, cp0 = bilan(-1, "10", "11", "12", "13", "14")
        clients, fourn = [0, 0], [0, 0]
        for (c, _), t in self.tiers.items():
            fin = t[0] + t[1] - t[2]
            if c.startswith("41") and not c.startswith("419"):
                clients[0] += max(fin, 0)
                clients[1] += max(t[0], 0)
            if c.startswith(("401", "403", "404", "405", "408")):
                fourn[0] += max(-fin, 0)
                fourn[1] += max(-t[0], 0)
        ouv = bool(self.an)
        return [("Chiffre d'affaires (70)", -self.solde("70"), None),
                ("Total des produits (7)", -self.solde("7"), None),
                ("Total des charges (6)", self.solde("6"), None),
                ("Résultat (7 − 6)", self.resultat, None),
                ("Trésorerie (50, 51, 53, 54)", *bilan(1, "50", "51", "53", "54", sauf=("519",))),
                ("Créances clients (41)", clients[0], clients[1] if ouv else None),
                ("Dettes fournisseurs (40)", fourn[0], fourn[1] if ouv else None),
                ("Emprunts (16)", *bilan(-1, "16")),
                ("Comptes courants d'associés (455)", *bilan(-1, "455")),
                ("Capitaux propres, résultat compris", cp + self.resultat, cp0)]


def main():
    p = argparse.ArgumentParser(description="Affiche les chiffres clés et la balance d'un FEC.")
    p.add_argument("fichier")
    p.add_argument("--compte", default="", help="début de numéro de compte à afficher (exemple : 401)")
    a = p.parse_args()
    try:
        x = Analyse(lire(a.fichier))
    except FecIllisible as e:
        print(f"Fichier refusé : {e}.", file=sys.stderr)
        return 2
    print(f"Exercice du {jour(x.debut)} au {jour(x.cloture)}, {nombre(len(x.ecritures))} écritures, {nombre(len(x.lignes))} lignes")
    for lib, fin, ouv in x.chiffres():
        print(f"  {lib:<40}{euros(fin):>18}" + (f"   ouverture {euros(ouv)}" if ouv is not None else ""))
    print(f"\n{'Compte':<22}{'Libellé':<32}{'Ouverture':>16}{'Débit':>16}{'Crédit':>16}{'Solde':>16}")
    tot = [0, 0, 0]
    for c in x.cherche(a.compte):
        t = x.comptes[c]
        tot = [u + v for u, v in zip(tot, t)]
        print(f"{c:<22}{x.libelles[c][:30]:<32}" + "".join(f"{euros(v):>16}" for v in (*t, t[0] + t[1] - t[2])))
    print(f"{'Total':<54}" + "".join(f"{euros(v):>16}" for v in (*tot, tot[0] + tot[1] - tot[2])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
