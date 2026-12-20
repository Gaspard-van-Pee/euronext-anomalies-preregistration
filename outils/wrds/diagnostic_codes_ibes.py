#!/usr/bin/env python3
"""
Diagnostic complémentaire des codes de courtier et d'analyste, I/B/E/S International (fichier detail), via WRDS.
Projet « Anomalies et MiFID II sur Euronext », Gaspard van Pée, protocole V5.15, section 11.

Mêmes sociétés et mêmes estimations que extraction_couverture_ibes.py (BPA FY1, cinq pays).
Le script n'enregistre que des totaux, sans aucun ticker ni aucun code :
  - par année d'annonce : nombre d'estimations, nombre sans code de courtier, nombre sans code d'analyste ;
  - par mois : nombre de codes de courtier actifs, apparus et disparus ce mois-là, toutes sociétés réunies.
Il sert à mesurer la part des estimations sans courtier identifié et à repérer un éventuel
changement de codes à l'intérieur de l'historique, par exemple en octobre 2018.

Utilisation, dans le même dossier que extraction_couverture_ibes.py :
    python diagnostic_codes_ibes.py --test    vérification sans connexion
    python diagnostic_codes_ibes.py           diagnostic (connexion à valider sur le téléphone)
Fichiers produits dans le dossier « sortie_ibes » : diagnostic_codes_annee.csv, diagnostic_codes_mois.csv,
journal_diagnostic.txt.
"""

import argparse
import datetime as dt
import os

import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # le script d'extraction est dans le même dossier
from extraction_couverture_ibes import (CODES_PAYS, DEBUT_LECTURE, FIN_LECTURE, TABLES_DETAIL,
                                        arret, empreinte, libelle, mois_index)

VERSION = "1.0 du 20 décembre 2026"
MOIS_TEST = ["2018-09", "2018-10", "2018-11"]   # changement d'identifiants annoncé par LSEG le 18 octobre 2018


def sql_tickers():
    codes = ", ".join(f"'{c}'" for c in CODES_PAYS.values())
    return f"select distinct ticker from ibes.idsum where trim(country) in ({codes})"


def sql_filtre(detail, mesure):
    filtre_mesure = "and d.measure = 'EPS'" if mesure else ""
    return (f"from ibes.{detail} d where d.ticker in ({sql_tickers()}) "
            f"and d.fpi = '1' {filtre_mesure} and d.anndats >= '{DEBUT_LECTURE}' and d.anndats <= '{FIN_LECTURE}'")


def sans_code(colonne):
    return f"sum(case when d.{colonne} is null or trim(cast(d.{colonne} as varchar(20))) in ('', '0') then 1 else 0 end)"


def par_mois(codes):
    """codes : une ligne par code de courtier, avec premiere et derniere (dates d'annonce)."""
    c = codes.dropna(subset=["premiere", "derniere"]).copy()
    c["mp"] = mois_index(pd.to_datetime(c["premiere"]))
    c["md"] = mois_index(pd.to_datetime(c["derniere"]))
    debut, fin = int(c["mp"].min()), int(c["md"].max())
    mois = pd.RangeIndex(debut, fin + 1)
    apparus = c["mp"].value_counts().reindex(mois, fill_value=0)
    disparus = c["md"].value_counts().reindex(mois, fill_value=0)
    actifs = (apparus.cumsum() - disparus.cumsum().shift(1, fill_value=0)).astype(int)
    out = pd.DataFrame({"mois": [libelle(i) for i in mois], "codes_actifs": actifs.to_numpy(),
                        "codes_apparus": apparus.to_numpy(), "codes_disparus": disparus.to_numpy()})
    return out


def test():
    codes = pd.DataFrame({"premiere": ["2010-01-05", "2010-01-20", "2010-03-01", "2018-11-02"],
                          "derniere": ["2018-10-10", "2010-02-15", "2025-12-01", "2025-11-30"]})
    m = par_mois(codes).set_index("mois")
    assert m.loc["2010-01", "codes_apparus"] == 2 and m.loc["2010-01", "codes_actifs"] == 2
    assert m.loc["2010-02", "codes_disparus"] == 1 and m.loc["2010-02", "codes_actifs"] == 2
    assert m.loc["2010-03", "codes_actifs"] == 2
    assert m.loc["2018-10", "codes_disparus"] == 1 and m.loc["2018-11", "codes_apparus"] == 1
    assert m.loc["2018-11", "codes_actifs"] == 2 and m.loc["2025-12", "codes_actifs"] == 1
    print("Test réussi : comptages conformes aux cas prévus.")


def diagnostiquer(sortie, utilisateur):
    import wrds

    journal = [f"Diagnostic des codes I/B/E/S, script version {VERSION}",
               f"Date (UTC) : {dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M}",
               f"Empreinte SHA-256 du script : {empreinte(os.path.abspath(__file__))}", ""]
    print("Connexion à WRDS : identifiant et mot de passe, puis validation sur le téléphone.")
    db = wrds.Connection(wrds_username=utilisateur) if utilisateur else wrds.Connection()
    tables = set(db.list_tables(library="ibes"))
    detail = next((t for t in TABLES_DETAIL if t in tables), None)
    if detail is None or "idsum" not in tables:
        arret(sortie, "Table detail internationale ou ibes.idsum introuvable.")
    desc = db.describe_table(library="ibes", table=detail)
    cols = set((desc["name"] if "name" in desc.columns else desc.iloc[:, 0]).astype(str).str.lower())
    journal.append(f"Table detail : ibes.{detail}")

    filtre = sql_filtre(detail, "measure" in cols)
    annees = db.raw_sql(f"select substr(cast(d.anndats as varchar(10)), 1, 4) as annee, count(*) as estimations, "
                        f"{sans_code('estimator')} as sans_courtier, {sans_code('analys')} as sans_analyste "
                        f"{filtre} group by 1 order by 1")
    codes = db.raw_sql(f"select d.estimator, min(d.anndats) as premiere, max(d.anndats) as derniere "
                       f"{filtre} and d.estimator is not null group by d.estimator")
    db.close()
    if annees.empty or codes.empty:
        arret(sortie, "\n".join(journal + ["Aucune estimation lue."]))

    for c in ["estimations", "sans_courtier", "sans_analyste"]:
        annees[c] = pd.to_numeric(annees[c]).astype(int)
    annees["part_sans_courtier"] = (annees["sans_courtier"] / annees["estimations"]).round(5)
    annees["part_sans_analyste"] = (annees["sans_analyste"] / annees["estimations"]).round(5)
    mois = par_mois(codes.drop(columns=["estimator"]))
    n_codes = len(codes)
    del codes

    journal.append(f"Estimations lues : {int(annees['estimations'].sum())} ; codes de courtier distincts : {n_codes}")
    journal.append(f"Sans code de courtier : {int(annees['sans_courtier'].sum())} ; "
                   f"sans code d'analyste : {int(annees['sans_analyste'].sum())}")
    ref = mois[(mois["mois"] >= "2017-01") & (mois["mois"] <= "2019-12") & ~mois["mois"].isin(MOIS_TEST)]
    journal.append(f"Codes apparus / disparus par mois, médiane 2017-2019 hors mois testés : "
                   f"{ref['codes_apparus'].median():.0f} / {ref['codes_disparus'].median():.0f}")
    for _, r in mois[mois["mois"].isin(MOIS_TEST)].iterrows():
        journal.append(f"  {r['mois']} : {r['codes_apparus']} apparus, {r['codes_disparus']} disparus, "
                       f"{r['codes_actifs']} actifs")

    f1 = os.path.join(sortie, "diagnostic_codes_annee.csv")
    f2 = os.path.join(sortie, "diagnostic_codes_mois.csv")
    annees.to_csv(f1, index=False)
    mois.to_csv(f2, index=False)
    journal += ["", f"{os.path.basename(f1)} : {len(annees)} lignes, SHA-256 {empreinte(f1)}",
                f"{os.path.basename(f2)} : {len(mois)} lignes, SHA-256 {empreinte(f2)}",
                "Aucun ticker ni aucun code de courtier ou d'analyste n'a été enregistré."]
    with open(os.path.join(sortie, "journal_diagnostic.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(journal) + "\n")
    print("\n".join(journal))
    print(f"\nTerminé. Merci d'envoyer les trois fichiers diagnostic du dossier « {sortie} » à Gaspard van Pée.")


def main():
    p = argparse.ArgumentParser(description="Diagnostic des codes de courtier I/B/E/S, totaux seulement.")
    p.add_argument("--test", action="store_true", help="vérification sans connexion")
    p.add_argument("--utilisateur", help="identifiant WRDS (sinon demandé à la connexion)")
    p.add_argument("--sortie", default="sortie_ibes", help="dossier des fichiers produits")
    a = p.parse_args()
    if a.test:
        test()
        return
    os.makedirs(a.sortie, exist_ok=True)
    diagnostiquer(a.sortie, a.utilisateur)


if __name__ == "__main__":
    main()
