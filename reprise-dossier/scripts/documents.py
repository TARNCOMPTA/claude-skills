#!/usr/bin/env python3
"""Liste des documents à récupérer, selon le profil du client. Appelé par reprise.py ; seul, il affiche la liste."""
import argparse

# (thème, document, à quoi il sert, chez qui, urgence 1 à 3, profils concernés ou vide pour tous)
DOCUMENTS = [
    ("Comptabilité", "Fichier des écritures comptables (FEC) du dernier exercice clos et de l'exercice en cours", "Reprendre les à-nouveaux et l'historique", "Confrère", 1, ""),
    ("Comptabilité", "FEC des deux exercices précédents", "Comparer, et répondre à un contrôle fiscal", "Confrère", 2, ""),
    ("Comptabilité", "Balance générale et balances clients et fournisseurs à la clôture", "Contrôler les à-nouveaux", "Confrère", 1, ""),
    ("Comptabilité", "Grand livre avec le lettrage", "Justifier les soldes", "Confrère", 2, ""),
    ("Comptabilité", "Dernier état de rapprochement de chaque compte bancaire", "Reprendre les opérations en suspens", "Confrère", 1, ""),
    ("Comptabilité", "Détail des comptes d'attente, charges à payer, produits à recevoir et provisions", "Extourner et suivre", "Confrère", 2, ""),
    ("Comptes annuels", "Comptes annuels et liasses fiscales des trois derniers exercices, avec preuves de dépôt", "Point de départ, déficits, options", "Confrère", 1, ""),
    ("Comptes annuels", "Dossier de travail du dernier exercice, si le confrère accepte de le partager", "Comprendre les choix faits", "Confrère", 3, ""),
    ("Immobilisations", "Fichier des immobilisations et des amortissements, factures des principaux biens", "Continuer les plans d'amortissement", "Confrère", 1, "is ir bnc immobilisations sci agricole association"),
    ("Emprunts", "Contrats et tableaux d'amortissement des emprunts, contrats de crédit-bail", "Intérêts courus, échéances", "Client", 2, "emprunts immobilisations sci agricole"),
    ("Stock", "Inventaire détaillé à la clôture et méthode de valorisation", "Garder la même méthode", "Confrère", 2, "stock agricole"),
    ("Fiscal", "Déclarations de TVA des douze derniers mois, avec crédit reporté et demandes de remboursement", "Reprendre le crédit, éviter les doublons", "Confrère", 1, "tva"),
    ("Fiscal", "Preuve du régime de TVA et des options (débits, loyers, franchise)", "Appliquer le bon régime", "Confrère", 1, "tva sci"),
    ("Fiscal", "Acomptes d'impôt sur les sociétés versés, relevé de solde, crédits d'impôt et suivi des déficits", "Calculer l'impôt et les prochains acomptes", "Confrère", 1, "is groupe"),
    ("Fiscal", "Dernière déclaration de revenus et suivi des déficits du foyer", "Lien avec le résultat de l'entreprise", "Client", 3, "ir bnc sci agricole"),
    ("Fiscal", "Lettres d'option fiscale et réponses de l'administration", "Vérifier le régime d'imposition", "Confrère", 1, ""),
    ("Fiscal", "Avis de cotisation foncière des entreprises et dernière taxe foncière", "Contrôler les bases", "Client", 3, ""),
    ("Fiscal", "Contrôles fiscaux ou sociaux, réclamations et contentieux en cours ou récents", "Délais de réponse", "Confrère", 1, ""),
    ("Fiscal", "Convention d'intégration fiscale et tableaux de suivi", "Reprendre les retraitements", "Confrère", 1, "groupe"),
    ("Dirigeant", "Dernier appel de cotisations des indépendants et dernière régularisation", "Provisionner les cotisations", "Client", 2, "ir bnc agricole is"),
    ("Dirigeant", "Convention et détail des comptes courants d'associés", "Justifier le solde et les intérêts", "Confrère", 2, "is sci groupe"),
    ("Social", "Bulletins de paie et livre de paie des douze derniers mois", "Reprendre les cumuls et les congés", "Confrère", 1, "salaries"),
    ("Social", "Déclarations sociales nominatives des douze derniers mois et comptes rendus", "Contrôler les cotisations", "Confrère", 1, "salaries"),
    ("Social", "Contrats de travail, avenants, convention collective et accords", "Paramétrer la paie", "Client", 1, "salaries"),
    ("Social", "Contrats de prévoyance, de mutuelle et de retraite, taux d'accident du travail", "Paramétrer les cotisations", "Client", 2, "salaries"),
    ("Juridique", "Statuts à jour, extrait Kbis et répartition du capital", "Dossier permanent", "Client", 1, "is ir sci groupe agricole"),
    ("Juridique", "Statuts, récépissé de déclaration et liste des dirigeants de l'association", "Dossier permanent", "Client", 1, "association"),
    ("Juridique", "Conventions de subvention et comptes rendus d'emploi", "Suivre les fonds dédiés", "Client", 2, "association"),
    ("Juridique", "Procès-verbaux d'assemblée des trois derniers exercices, registres", "Affectation du résultat, dividendes", "Confrère", 2, "is sci groupe association"),
    ("Juridique", "Baux, contrats importants et assurances professionnelles", "Engagements et échéances", "Client", 3, ""),
    ("Juridique", "Baux des locataires et état des loyers et des dépôts de garantie", "Contrôler les loyers", "Client", 1, "sci"),
    ("Mission", "Pièce d'identité du dirigeant et déclaration des bénéficiaires effectifs", "Vigilance contre le blanchiment", "Client", 1, ""),
    ("Mission", "Ancienne lettre de mission", "Connaître le préavis et le partage des tâches", "Client", 1, ""),
    ("Accès", "Accès à l'espace professionnel des impôts, à l'Urssaf et aux banques : nouvelles délégations", "Déclarer et payer à la place du confrère", "Client", 1, ""),
    ("Accès", "Plateforme choisie pour la facture électronique et mandat donné", "Recevoir et émettre les factures", "Client", 1, ""),
]
CONTROLES = [
    ("Les à-nouveaux sont identiques à la balance de clôture, compte par compte", ""),
    ("Le résultat du FEC est celui de la liasse déposée", ""),
    ("Le total des soldes clients et fournisseurs est égal au compte général", ""),
    ("Chaque compte bancaire est rapproché de son relevé à la date de reprise", ""),
    ("Le crédit de TVA repris est celui de la dernière déclaration", "tva"),
    ("Les déficits et les crédits d'impôt repris sont ceux de la dernière liasse", "is ir bnc groupe"),
    ("Le total du fichier des immobilisations est égal aux comptes 2 et 28", "is ir bnc immobilisations sci agricole association"),
    ("Le capital restant dû des emprunts est égal au compte 164", "emprunts immobilisations sci agricole"),
    ("Les cumuls de paie et les congés sont repris pour chaque salarié", "salaries"),
    ("Les anciennes délégations du confrère sont supprimées, les nouvelles sont actives", ""),
    ("Les échéances fiscales et sociales des trois prochains mois sont notées, avec la personne qui s'en charge", ""),
    ("La lettre de mission est signée avant le début des travaux", ""),
]


def choisir(profil):
    p = set(profil)

    def garde(t):
        return not t or bool(p & set(t.split()))
    return [d for d in DOCUMENTS if garde(d[5])], [c for c, t in CONTROLES if garde(t)]


def liste(d, chemin, profils):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.worksheet.datavalidation import DataValidation
    docs, controles = choisir(d["profil"])
    wb = Workbook()

    def feuille(f, titre, sous, tetes, lignes, larg):
        f.sheet_view.showGridLines = False
        f["A1"], f["A2"] = titre, sous
        f["A1"].font, f["A2"].font = Font(name="Calibri", bold=True, size=14, color="1F3A5F"), Font(name="Calibri", size=10, color="555555")
        for j, t in enumerate(tetes, 1):
            c = f.cell(4, j, t)
            c.font, c.fill = Font(name="Calibri", bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3A5F")
            f.column_dimensions["ABCDEFGH"[j - 1]].width = larg[j - 1]
        for i, l in enumerate(lignes, 5):
            for j, v in enumerate(l, 1):
                c = f.cell(i, j, v)
                c.alignment, c.border = Alignment(wrap_text=True, vertical="top"), Border(bottom=Side(style="thin", color="D9DEE5"))
            f.row_dimensions[i].height = 15 * max(1 + int(len(str(v or "")) / (larg[j] * 1.08)) for j, v in enumerate(l))
        f.freeze_panes = "A5"
        f.page_setup.orientation, f.page_setup.paperSize, f.page_setup.fitToHeight = "landscape", 9, 0
        f.sheet_properties.pageSetUpPr.fitToPage = True
        f.print_title_rows = "4:4"
    sous = f"Reprise du cabinet {d['confrere']['nom']} par {d['cabinet']['nom']}. Profil : {', '.join(profils[p] for p in d['profil'])}."
    f = wb.active
    f.title = "Documents"
    docs.sort(key=lambda x: (x[4], x[3] != "Confrère"))
    feuille(f, f"Documents à récupérer, {d['client']['nom']}", sous, ["Urgence", "Thème", "Document", "À quoi il sert", "À demander à", "Reçu le", "Observation"],
            [[{1: "1. Tout de suite", 2: "2. Avant la clôture", 3: "3. Dès que possible"}[x[4]], x[0], x[1], x[2], x[3], None, None] for x in docs], [18, 17, 56, 38, 13, 12, 30])
    f.auto_filter.ref = f"A4:G{f.max_row}"
    g = wb.create_sheet("Contrôles à la réception")
    feuille(g, "Contrôles à la réception", "À faire avant de saisir la première écriture.", ["Contrôle", "Résultat", "Observation"], [[c, None, None] for c in controles], [80, 16, 50])
    v = DataValidation(type="list", formula1='"Bon,Écart,Sans objet"', allow_blank=True)
    g.add_data_validation(v)
    v.add(f"B5:B{g.max_row}")
    wb.save(chemin)
    return len(docs)


def main():
    p = argparse.ArgumentParser(description="Affiche les documents à demander selon le profil du client.")
    p.add_argument("profil", nargs="*", default=["is", "tva"], help="is ir bnc tva salaries immobilisations emprunts stock sci association agricole groupe")
    a = p.parse_args()
    docs, controles = choisir(a.profil)
    for x in sorted(docs, key=lambda x: x[4]):
        print(f"{x[4]}  {x[3]:<9} {x[1]}")
    print(f"{len(docs)} documents, {len(controles)} contrôles à la réception.")


if __name__ == "__main__":
    main()
