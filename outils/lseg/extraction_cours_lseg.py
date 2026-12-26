"""
Extraction des cours LSEG (CodeBook) pour toutes les cotations de l'univers, version 1.1.
Projet « Anomalies et MiFID II sur Euronext », protocole V5.15, section 3 ; dictionnaire, section 2 ;
champs établis par les pilotes du 26 décembre 2026 (journal, entrée 45).

Pour chaque cotation, du 1er janvier 2007 au 31 décembre 2025 :
  cours_brut, volume_brut  cours de clôture et nombre de titres échangés tels qu'ils ont été traités ce jour-là
                           (ld.get_history, TRDPRC_1 et ACVOL_UNS, adjustments="unadjusted") ;
  rend_total               rendement total du jour, en % (TR.TotalReturn) ;
  capi                     capitalisation boursière du jour (TR.CompanyMarketCap).
Chaque champ est lu avec sa propre date. LSEG recopie le dernier cours connu, avec sa date d'origine, les jours
sans cours : les lignes sans date sont écartées et seule la première occurrence de chaque date est gardée.

Avant toute extraction, le contrôle D42 du dictionnaire est fait sur deux divisions du nominal : Dassault Systèmes
(par cinq, 7 juillet 2021) et Eurofins Scientific (par dix, 19 novembre 2020). Le volume en euros ne doit pas
présenter de rupture à la date de la division ; le script s'arrête sinon.

Le script reprend là où il s'est arrêté : un lot déjà enregistré n'est pas relu. Il suffit de relancer la cellule
après une coupure. À la fin, tout est réuni dans extraction_cours.zip, à télécharger.

Fichier à déposer dans le même dossier de CodeBook : rics_univers_v1.1.txt (une cotation par ligne).
"""

import glob
import os
import shutil
import sys
import time

import pandas as pd

try:
    import lseg.data as ld
except ImportError:
    import refinitiv.data as ld

LISTE = "rics_univers_v1.1.txt"
DOSSIER = "cours"
JOURNAL = os.path.join(DOSSIER, "journal_extraction_cours.txt")
DEBUT, FIN = "2007-01-01", "2025-12-31"
TAILLE_LOT = 20
ESSAIS = 3
CHAMPS_TR = ["TR.TotalReturn.date", "TR.TotalReturn", "TR.CompanyMarketCap.date", "TR.CompanyMarketCap"]
COLONNES = ["RIC", "date", "cours_brut", "volume_brut", "rend_total", "capi"]
DIVISIONS = [("DAST.PA", "2021-07-07", 5), ("EUFI.PA", "2020-11-19", 10)]


def noter(texte):
    print(texte, flush=True)
    with open(JOURNAL, "a", encoding="utf-8") as f:
        f.write(texte + "\n")


def propre(d, nom):
    """Deux colonnes, date et valeur ; lignes sans date écartées, première occurrence de chaque date gardée."""
    d = d.copy()
    d.columns = ["date", nom]
    d["date"] = pd.to_datetime(d["date"], errors="coerce")
    return d.dropna(subset=["date"]).drop_duplicates("date", keep="first").set_index("date")


def historique(ric, debut=DEBUT, fin=FIN):
    h = ld.get_history(universe=ric, fields=["TRDPRC_1", "ACVOL_UNS"], interval="daily",
                       start=debut, end=fin, adjustments="unadjusted")
    return mise_en_forme_historique(h)


def mise_en_forme_historique(h):
    h = h.copy()
    if {"TRDPRC_1", "ACVOL_UNS"} <= set(h.columns):
        h = h[["TRDPRC_1", "ACVOL_UNS"]]
    h.columns = ["cours_brut", "volume_brut"]
    h.index = pd.to_datetime(h.index).normalize()
    h.index.name = "date"
    return h[~h.index.duplicated(keep="first")]


def rendement_et_capi(ric, debut=DEBUT, fin=FIN):
    d = ld.get_data(ric, CHAMPS_TR, parameters={"SDate": debut, "EDate": fin, "Frq": "D"})
    return propre(d.iloc[:, [1, 2]], "rend_total"), propre(d.iloc[:, [3, 4]], "capi")


def lot_groupe(rics):
    """Un appel pour tout le lot ; renvoie un dictionnaire par cotation, et la liste des cotations à reprendre seules."""
    h = ld.get_history(universe=rics, fields=["TRDPRC_1", "ACVOL_UNS"], interval="daily",
                       start=DEBUT, end=FIN, adjustments="unadjusted")
    d = ld.get_data(rics, CHAMPS_TR, parameters={"SDate": DEBUT, "EDate": FIN, "Frq": "D"})
    if not isinstance(h.columns, pd.MultiIndex):
        raise ValueError("colonnes de get_history sans le nom des cotations")
    resultats, a_reprendre = {}, []
    for ric in rics:
        if ric not in h.columns.get_level_values(0) or ric not in set(d.iloc[:, 0]):
            a_reprendre.append(ric)
            continue
        sous = d[d.iloc[:, 0] == ric]
        resultats[ric] = assembler(ric, mise_en_forme_historique(h[ric].dropna(how="all")),
                                   propre(sous.iloc[:, [1, 2]], "rend_total"), propre(sous.iloc[:, [3, 4]], "capi"))
    return resultats, a_reprendre


def assembler(ric, h, r, c):
    t = pd.concat([h, r, c], axis=1).sort_index()
    t = t[t.notna().any(axis=1)].reset_index()
    t.insert(0, "RIC", ric)
    return t[COLONNES]


def cotation(ric):
    """Une cotation seule ; une partie qui échoue est notée et laissée vide, l'autre est gardée."""
    parties, erreurs = [], []
    for nom, fonction in [("cours et volume", historique), ("rendement et capitalisation", rendement_et_capi)]:
        valeur, erreur = avec_essais(fonction, ric)
        if erreur:
            erreurs.append(f"{nom} : {erreur}")
            valeur = (pd.DataFrame(columns=["cours_brut", "volume_brut"], index=pd.DatetimeIndex([], name="date"))
                      if fonction is historique else
                      (pd.DataFrame(columns=["rend_total"], index=pd.DatetimeIndex([], name="date")),
                       pd.DataFrame(columns=["capi"], index=pd.DatetimeIndex([], name="date"))))
        parties.append(valeur)
    h, (r, c) = parties
    return assembler(ric, h, r, c), erreurs


def avec_essais(fonction, ric):
    erreur = None
    for essai in range(1, ESSAIS + 1):
        try:
            return fonction(ric), None
        except Exception as e:
            erreur = str(e).replace("\n", " ")[:300]
            if essai < ESSAIS:
                time.sleep(5 * essai)
    return None, erreur


def controle_d42():
    noter("Contrôle D42 : volume en euros autour de deux divisions du nominal")
    reussi = True
    for ric, jour, parite in DIVISIONS:
        j = pd.Timestamp(jour)
        h = historique(ric, (j - pd.Timedelta(days=60)).strftime("%Y-%m-%d"),
                       (j + pd.Timedelta(days=60)).strftime("%Y-%m-%d"))
        r, _ = rendement_et_capi(ric, (j - pd.Timedelta(days=10)).strftime("%Y-%m-%d"),
                                 (j + pd.Timedelta(days=10)).strftime("%Y-%m-%d"))
        h["vol_euros"] = h["cours_brut"] * h["volume_brut"]
        avant, apres = h[h.index < j].tail(20), h[h.index >= j].head(20)
        saut_cours = apres["cours_brut"].iloc[0] / avant["cours_brut"].iloc[-1]
        rapport_vol = apres["vol_euros"].median() / avant["vol_euros"].median()
        rend_jour = r["rend_total"].get(j, float("nan"))
        ok = (0.8 / parite < saut_cours < 1.25 / parite) and (1 / 3 < rapport_vol < 3) and abs(rend_jour) < 30
        reussi &= bool(ok)
        noter(f"  {ric} division par {parite} le {jour} : cours brut le jour même / la veille = {saut_cours:.4f} "
              f"(attendu près de {1 / parite:.4f}) ; médiane du volume en euros, 20 jours après / 20 jours avant = "
              f"{rapport_vol:.2f} (sans rupture entre 0,33 et 3) ; rendement total du jour = {rend_jour:.2f} % ; "
              f"{'conforme' if ok else 'NON CONFORME'}")
    return reussi


def main():
    os.makedirs(DOSSIER, exist_ok=True)
    if not os.path.exists(LISTE):
        sys.exit(f"Fichier {LISTE} introuvable : le déposer dans le dossier de ce notebook.")
    rics = sorted({l.strip() for l in open(LISTE, encoding="utf-8") if l.strip()})
    lots = [rics[i:i + TAILLE_LOT] for i in range(0, len(rics), TAILLE_LOT)]
    ld.open_session()
    noter(f"\nSéance du {pd.Timestamp.now():%Y-%m-%d %H:%M} : {len(rics)} cotations, {len(lots)} lots")
    if not os.path.exists(os.path.join(DOSSIER, "controle_d42_conforme.txt")):
        if not controle_d42():
            ld.close_session()
            sys.exit("Contrôle D42 non conforme : extraction arrêtée. Envoyer le texte affiché.")
        open(os.path.join(DOSSIER, "controle_d42_conforme.txt"), "w").write("conforme\n")
    t0, faits, echecs_groupes = time.time(), 0, 0
    for k, lot in enumerate(lots, start=1):
        sortie = os.path.join(DOSSIER, f"lot_{k:04d}.csv.gz")
        if os.path.exists(sortie):
            continue
        resultats, a_reprendre = {}, list(lot)
        if echecs_groupes < 3:
            try:
                resultats, a_reprendre = lot_groupe(lot)
                echecs_groupes = 0
            except Exception as e:
                echecs_groupes += 1
                noter(f"  Lot {k} : appel groupé impossible ({str(e)[:200]}), repris cotation par cotation"
                      + (" ; trois échecs de suite, la suite se fait cotation par cotation" if echecs_groupes == 3 else ""))
        for ric in a_reprendre:
            t, erreurs = cotation(ric)
            for e in erreurs:
                noter(f"  {ric} : erreur après {ESSAIS} essais, {e}")
            resultats[ric] = t
        for ric in lot:
            if ric in resultats and len(resultats[ric]) == 0:
                noter(f"  {ric} : aucune donnée")
        tables = [t for t in resultats.values() if len(t)]
        table = pd.concat(tables, ignore_index=True) if tables else pd.DataFrame(columns=COLONNES)
        table.to_csv(sortie + ".tmp", index=False, compression="gzip")
        os.replace(sortie + ".tmp", sortie)
        faits += 1
        reste = sum(not os.path.exists(os.path.join(DOSSIER, f"lot_{i:04d}.csv.gz")) for i in range(1, len(lots) + 1))
        minutes = (time.time() - t0) / 60
        noter(f"Lot {k}/{len(lots)} enregistré ; {minutes:.0f} min pour {faits} lots ; reste {reste} lots, "
              f"environ {minutes / faits * reste:.0f} min")
    ld.close_session()
    fichiers = sorted(glob.glob(os.path.join(DOSSIER, "lot_*.csv.gz")))
    if len(fichiers) == len(lots):
        n = sum(len(pd.read_csv(f, usecols=["RIC"])) for f in fichiers)
        noter(f"Extraction complète : {len(fichiers)} lots, {n} lignes. Archive : extraction_cours.zip")
        shutil.make_archive("extraction_cours", "zip", DOSSIER)
        print("Terminé. Télécharger extraction_cours.zip et envoyer tout le texte affiché.")


if __name__ == "__main__":
    main()
