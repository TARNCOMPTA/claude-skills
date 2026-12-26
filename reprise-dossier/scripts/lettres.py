#!/usr/bin/env python3
"""Rédige les courriers de reprise au format Word. Appelé par reprise.py ; seul, il liste les courriers possibles."""
import argparse
from datetime import date

from documents import choisir

TEXTE = "Code de déontologie, décret n° 2012-432 du 30 mars 2012"
MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()


def long(d):
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"


def bloc(x, contact=""):
    return [x["nom"], *([contact] if contact else []), x["adresse"], f"{x['code_postal']} {x['ville']}"]


def courrier(chemin, expediteur, destinataire, lieu, jour, objet, appel, corps, signature, mention="", annexe=None):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor
    doc = Document()
    s = doc.sections[0]
    s.page_width, s.page_height = Cm(21), Cm(29.7)
    s.left_margin = s.right_margin = Cm(2.5)
    s.top_margin, s.bottom_margin = Cm(2), Cm(1.8)
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(11)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    st.paragraph_format.space_after, st.paragraph_format.line_spacing = Pt(8), 1.08

    def para(t="", gras=False, apres=None, gauche=None, style=None):
        p = doc.add_paragraph(style=style)
        r = p.add_run(t)
        r.bold = gras
        if apres is not None:
            p.paragraph_format.space_after = Pt(apres)
        if gauche is not None:
            p.paragraph_format.left_indent = Cm(gauche)
        return p, r
    for i, l in enumerate(expediteur):
        _, r = para(l, gras=i == 0, apres=0)
        if i == 0:
            r.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
    para(apres=4)
    for i, l in enumerate(destinataire):
        para(l, gras=i == 0, apres=0, gauche=9)
    para(apres=2)
    para(f"{lieu}, le {long(jour)}", gauche=9, apres=14)
    p, _ = para("Objet : ", gras=True, apres=12)
    p.add_run(objet)
    para(appel)
    for x in corps:
        if isinstance(x, list):
            for y in x:
                q, _ = para(y, style="List Bullet", apres=2)
            q.paragraph_format.space_after = Pt(8)
        else:
            q, _ = para(x)
            q.alignment = WD_ALIGN_PARAGRAPH.LEFT
    para(apres=2)
    for l in signature:
        q, _ = para(l, gauche=9, apres=0)
        q.paragraph_format.keep_with_next = True
    if mention:
        para(apres=6)
        _, r = para(mention)
        r.font.size, r.italic = Pt(9), True
    if annexe:
        doc.add_page_break()
        _, r = para("Documents demandés", gras=True, apres=2)
        r.font.size, r.font.color.rgb = Pt(14), RGBColor(0x1F, 0x3A, 0x5F)
        para(objet[:1].upper() + objet[1:], apres=8)
        themes = []
        for x in annexe:
            if x[0] not in themes:
                themes.append(x[0])
        for t in themes:
            q, _ = para(t, gras=True, apres=2)
            q.paragraph_format.keep_with_next = True
            for x in annexe:
                if x[0] == t:
                    para(x[1] + (" (urgent)" if x[4] == 1 else ""), style="List Bullet", apres=1)
    doc.core_properties.title, doc.core_properties.author = objet, expediteur[0]
    doc.save(chemin)


def ecrire(d, dossier, nom):
    """Crée les courriers utiles selon la situation. Rend [(fichier, description)]."""
    cab, conf, cli, dt = d["cabinet"], d["confrere"], d["client"], d["dates"]
    entete = bloc(cab) + [x for x in (cab.get("telephone"), cab.get("email")) if x]
    signe = [cab["signataire"], cab["qualite"]]
    ident = cli["nom"] + (f" (SIREN {cli['siren']})" if cli["siren"] else "")
    appel_conf = "Cher confrère, chère consœur,"
    salut = "Je vous prie d'agréer mes salutations confraternelles."
    crees = []

    def fait(code, quoi, *args, **kw):
        f = dossier / f"{code}-{nom}.docx"
        courrier(f, *args, **kw)
        crees.append((f, quoi))
    demande = ["Avec l'accord de notre client commun, je vous remercie de me transmettre les documents listés en annexe. Le fichier des écritures comptables, la dernière balance et la dernière liasse sont les plus urgents.",
               f"Une réponse avant le {long(dt['reponse_avant'])} me permettrait d'assurer la continuité des déclarations."]
    if d["honoraires"] == "regles":
        hono = "Notre client m'indique que vos honoraires sont réglés. Je vous remercie de me le confirmer."
    elif d["honoraires"] == "impayes":
        hono = "Il semble que des honoraires vous restent dus. Je vous remercie de m'en indiquer le montant et l'origine. J'invite notre client à régulariser cette situation."
    elif d["honoraires"] == "contestes":
        hono = "Notre client conteste une partie de vos honoraires. Je lui propose par écrit de recourir à la conciliation ou à l'arbitrage de l'Ordre."
    else:
        hono = "Je vous remercie de m'indiquer si des honoraires vous restent dus, avec leur montant et leur origine."
    relance = "relance_du" in dt
    if not relance:   # sinon, ces courriers sont déjà partis
        fait("1-lettre-au-confrere", "information du confrère, honoraires, demande de documents", entete, bloc(conf, conf.get("contact") or ""), cab["ville"], dt["date"], f"reprise du dossier {ident}", appel_conf, [
            f"{cli['nom']} me sollicite pour vous succéder. La mission porterait sur {d['mission']}, à compter de l'exercice ouvert le {long(dt['premier_exercice'])}.",
            "Conformément à l'article 163 de notre code de déontologie, je vous en informe avant d'accepter cette mission. Je vous remercie de me signaler tout élément qui devrait m'amener à y renoncer, dans le respect du secret professionnel.",
            hono, *demande, salut], signe, mention="Annexe : documents demandés. Pièce jointe : accord écrit du client.",
             annexe=[x for x in choisir(d["profil"])[0] if x[3] == "Confrère"])
        fait("2-accord-du-client", "autorisation du client pour la transmission du dossier", bloc(cli, cli["representant"]), bloc(conf, conf.get("contact") or ""), cli["ville"], dt["date"], "accord pour la transmission de mon dossier comptable", "Madame, Monsieur,", [
            f"Je confie désormais {d['mission']} de {ident} au cabinet {cab['nom']}, à compter de l'exercice ouvert le {long(dt['premier_exercice'])}.",
            "Je vous autorise à lui transmettre directement l'ensemble des documents et des fichiers de mon dossier : comptabilité, déclarations fiscales et sociales, dossier juridique.",
            "Je vous autorise également à échanger avec ce cabinet sur les points utiles à la reprise du dossier.",
            "Je vous remercie de votre collaboration et vous prie d'agréer mes salutations distinguées."], [cli["representant"], cli.get("qualite") or "", "Signature :"])
        r = d.get("resiliation")
        if r:
            avant = f" du {r['date_lettre_mission']}" if r.get("date_lettre_mission") else ""
            fait("3-fin-de-mission", "lettre du client qui met fin à la mission précédente", bloc(cli, cli["representant"]), bloc(conf, conf.get("contact") or ""), cli["ville"], dt["date"], "fin de votre mission", "Madame, Monsieur,", [
                f"Je mets fin à la mission que je vous ai confiée pour {ident} par la lettre de mission{avant}. Cette décision prend effet le {long(r['effet'])}" + (", dans le respect du préavis prévu." if r.get("preavis_verifie") else ". [PRÉAVIS À VÉRIFIER DANS L'ANCIENNE LETTRE DE MISSION]"),
                "Je vous remercie de terminer les travaux en cours jusqu'à cette date et de m'adresser votre décompte d'honoraires.",
                f"Le cabinet {cab['nom']} prend votre suite. Il vous contacte de son côté pour organiser la transmission du dossier.",
                "Je vous remercie du travail accompli et vous prie d'agréer mes salutations distinguées."], [cli["representant"], cli.get("qualite") or "", "Signature :"], mention="À envoyer en recommandé avec avis de réception.")
    if d["honoraires"] == "contestes":
        fait("4-conciliation-client", "proposition écrite de conciliation au client", entete, bloc(cli, cli["representant"]), cab["ville"], dt["date"], "honoraires contestés de votre précédent expert-comptable", "Madame, Monsieur,", [
            f"Vous m'indiquez contester une partie des honoraires du cabinet {conf['nom']}.",
            "Je vous suggère de recourir à la conciliation ou à l'arbitrage du président du conseil régional de l'Ordre des experts-comptables. Cette démarche est prévue par les articles 159, 160 et 163 de notre code de déontologie. Elle évite souvent un procès.",
            "La demande s'adresse par écrit au conseil régional" + (f" {cab['conseil_regional']}" if cab.get("conseil_regional") else "") + ", avec la lettre de mission, les factures contestées et vos échanges avec le cabinet.",
            "Je reste à votre disposition pour en parler et vous prie d'agréer mes salutations distinguées."], signe)
    if d["honoraires"] == "impayes":
        fait("4-conseil-regional", "information du président du conseil régional", entete, ["Conseil régional de l'Ordre", f"des experts-comptables {cab.get('conseil_regional') or '[RÉGION]'}", "À l'attention de la présidence", "[ADRESSE À COMPLÉTER]"], cab["ville"], dt["date"], f"reprise du dossier {ident}, honoraires du prédécesseur", "Madame, Monsieur,", [
            f"{cli['nom']} me demande de succéder au cabinet {conf['nom']}, à {conf['ville']}, pour {d['mission']}.",
            "Je n'ai pas obtenu la justification du paiement des honoraires de mon prédécesseur. Conformément à l'article 163 du code de déontologie, je vous en réfère avant de commencer ma mission.",
            "J'ai informé mon confrère de cette reprise et j'ai fait part de mes réserves au client. Je joins une copie de ces courriers.",
            "Je me tiens à votre disposition et vous prie d'agréer mes salutations confraternelles."], signe)
        fait("5-reserves-au-client", "réserves écrites au client avant le début de la mission", entete, bloc(cli, cli["representant"]), cab["ville"], dt["date"], "honoraires de votre précédent expert-comptable", "Madame, Monsieur,", [
            f"Vous souhaitez me confier {d['mission']}. À ce jour, je n'ai pas la preuve que les honoraires du cabinet {conf['nom']} sont réglés.",
            "Mon code de déontologie, à son article 163, me demande d'obtenir cette preuve avant de commencer. À défaut, je dois en informer le président du conseil régional de l'Ordre et vous faire part de mes réserves. C'est l'objet de ce courrier.",
            "En pratique, deux conséquences sont possibles :", ["mon confrère peut retenir les travaux qu'il a réalisés et qui ne lui ont pas été payés ;", "la reprise des comptes peut être retardée, comme certaines déclarations."],
            "Je vous invite à régler ces honoraires, ou à me transmettre la preuve de leur paiement. Si vous les contestez, une conciliation devant l'Ordre est possible : dites-le-moi.",
            "Je vous prie d'agréer mes salutations distinguées."], signe)
    if relance:
        fait("6-relance-au-confrere", "relance du confrère", entete, bloc(conf, conf.get("contact") or ""), cab["ville"], dt["date"], f"relance, dossier {ident}", appel_conf, [
            f"Par courrier du {long(dt['relance_du'])}, je vous ai informé de la reprise du dossier {cli['nom']} et je vous ai demandé les documents nécessaires. Sauf erreur, je n'ai pas reçu de réponse.",
            f"Je vous remercie de me les adresser avant le {long(dt['reponse_avant'])}. À défaut de tout, le fichier des écritures comptables, la dernière balance et la dernière liasse me permettraient de commencer.",
            "Si un point empêche cette transmission, je vous remercie de me l'indiquer. L'article 163 de notre code de déontologie prévoit que le prédécesseur la favorise, avec l'accord du client.", salut], signe,
             mention="Annexe : documents demandés.", annexe=[x for x in choisir(d["profil"])[0] if x[3] == "Confrère"])
    return crees


def main():
    p = argparse.ArgumentParser(description="Liste les courriers que reprise.py peut créer.")
    p.parse_args()
    print(f"Courriers possibles ({TEXTE}, vérifié le {long(date(2026, 12, 26))}) :")
    for x in ("1 lettre au confrère et 2 accord du client : au premier envoi", "3 fin de mission : au premier envoi, si « resiliation » est rempli", "4 conciliation : honoraires contestés",
              "4 conseil régional et 5 réserves au client : honoraires impayés", "6 relance : si « relance_du » est rempli"):
        print(f"  {x}")


if __name__ == "__main__":
    main()
