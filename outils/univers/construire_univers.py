#!/usr/bin/env python3
"""
Univers, version 1 : cotations d'actions ordinaires des quatre places historiques d'Euronext, radiées comprises,
à partir de l'extraction LSEG du 21 décembre 2026 (outils/lseg/univers_recherche_lseg.py).
Projet « Anomalies et MiFID II sur Euronext », protocole V5.15, section 3 ; règles datées au journal, entrée 43.

Aucune donnée de cours ni de rendement n'est lue. Le script lit les fiches des cotations et applique, dans l'ordre :
  R1  place : suffixe de RIC .AS, .BR, .PA, .LS (marché réglementé et Euronext Growth) ou .EUA, .EUB, .EUL
      (Euronext Access) ; les autres lignes (.PAp, .SMp, .NXT, .TFB...) sont des lignes de négociation secondaires ;
  R2  type d'instrument : action ordinaire (« Ordinary Share », « Fully Paid Ordinary Share ») ; par précision
      d'interprétation (journal, entrée 43), les certificats néerlandais d'actions et les actions jumelées
      (« Dutch Certificate », « Stapled Security ») sont admis quand l'ISIN est néerlandais, belge, français
      ou portugais, car ils sont alors la seule action cotée de la société ; option --strict pour les écarter ;
  R3  période : cotation active, ou radiée le 1er janvier 2008 ou après ;
  R4  Euronext Expert Market (ex-marché des ventes publiques de Bruxelles) écarté : RIC formé de l'ISIN ;
  R5  lignes techniques écartées, à condition que l'émetteur garde une autre ligne : racine du RIC terminée
      par n, na, y ou a (actions nouvelles, lignes non regroupées ou d'assimilation), ou libellé signalant une
      ligne provisoire (New, Old, NR, Non Regroup, Unconsolidated, Strip). Les autres minuscules (c, e sur
      Amsterdam, par exemple) marquent des lignes ordinaires et sont gardées ;
  R6  émetteur : IssuerOAPermID (à défaut, PermID de la cotation) ; une société cotée sur plusieurs places
      est rattachée à la place de son pays d'émission (préfixe de l'ISIN), sinon à sa ligne la plus longue.
Version 1.1 (journal, entrée 45) : les lignes techniques gardées par R5 faute d'autre ligne pour l'émetteur sont
tranchées à la main dans verifications_manuelles_v1.csv (décision « garder » ou « ecarter », avec le motif).

Utilisation :  python construire_univers.py DOSSIER_EXTRACTION DOSSIER_SORTIE [--strict]
Fichiers produits (hors Git) : univers_lignes_v1.1.csv, univers_emetteurs_v1.1.csv, univers_bilan_v1.1.txt.
"""

import os
import sys

import pandas as pd

FICHIERS = ["univers_cotations_lseg.csv", "univers_cotations_complement.csv", "univers_par_2017.csv"]
PLACES = {"AS": "Amsterdam", "BR": "Bruxelles", "PA": "Paris", "LS": "Lisbonne",
          "EUA": "Paris", "EUB": "Bruxelles", "EUL": "Lisbonne"}
PAYS_PLACE = {"NL": "Amsterdam", "BE": "Bruxelles", "FR": "Paris", "PT": "Lisbonne"}
TYPES = {"Ordinary Share", "Fully Paid Ordinary Share"}
TYPES_DOMESTIQUES = {"Dutch Certificate", "Stapled Security"}
PAYS = ("NL", "BE", "FR", "PT")
DEBUT = pd.Timestamp("2008-01-01")
VERSION = "1.1"
VERIFICATIONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "verifications_manuelles_v1.csv")


def charger(dossier):
    d = pd.concat([pd.read_csv(os.path.join(dossier, f), low_memory=False) for f in FICHIERS], ignore_index=True)
    d = d.drop_duplicates("RIC").copy()
    d["RetireDate"] = pd.to_datetime(d["RetireDate"], errors="coerce")
    d["suffixe"] = d["RIC"].str.extract(r"\.([A-Za-z0-9]+)(?:\^|$)")[0]
    d["racine"] = d["RIC"].str.split(".").str[0]
    return d


def construire(d, bilan, strict=False):
    n0 = len(d)
    bilan.append(f"Cotations extraites, toutes catégories : {n0}")
    etapes = [
        ("R1 place (suffixe)", d["suffixe"].isin(PLACES)),
        ("R2 action ordinaire", d["RCSAssetCategoryLeaf"].isin(TYPES) | (
            ~pd.Series(strict, index=d.index) & d["RCSAssetCategoryLeaf"].isin(TYPES_DOMESTIQUES)
            & d["IssueISIN"].fillna("").str[:2].isin(PAYS))),
        ("R3 active ou radiée depuis 2008", (d["AssetState"] == "AC") | (d["RetireDate"] >= DEBUT)),
        ("R4 hors Expert Market", ~(d["racine"].str.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]") & (d["suffixe"] == "BR"))),
    ]
    garde = pd.Series(True, index=d.index)
    for nom, masque in etapes:
        avant = int(garde.sum())
        garde &= masque.fillna(False)
        bilan.append(f"  {nom} : {avant} -> {int(garde.sum())}")
    u = d[garde].copy()
    u["emetteur"] = u["IssuerOAPermID"].astype("Int64").astype(str).where(u["IssuerOAPermID"].notna(),
                                                                         "Q" + u["PermID"].astype(str))
    code = u["racine"].str.extract(r"([a-z]+)$")[0]
    titre = u["DocumentTitle"].fillna("")
    tech = code.isin(["n", "na", "y", "a"]) | titre.str.contains(
        r"\bNew\b|\bOld\b|\bNR\b|Non Regroup|Unconsolidated|Strip", regex=True)
    u["ligne_technique"] = tech
    autres = u.loc[~tech, "emetteur"]
    orphelines = tech & ~u["emetteur"].isin(set(autres))
    bilan.append(f"  R5 lignes techniques : {int(tech.sum())} écartées, dont {int(orphelines.sum())} "
                 f"gardées faute d'autre ligne pour l'émetteur (à vérifier à la main)")
    u = u[~tech | orphelines].copy()
    v = pd.read_csv(VERIFICATIONS).set_index("RIC")["decision"]
    orph = u.loc[u["ligne_technique"], "RIC"]
    sans_decision = sorted(set(orph) - set(v.index))
    if sans_decision:
        sys.exit("Lignes techniques sans décision dans " + VERIFICATIONS + " : " + ", ".join(sans_decision))
    ecart = u["RIC"].map(v).eq("ecarter")
    bilan.append(f"  Vérification manuelle des lignes gardées : {int(ecart.sum())} écartées, "
                 f"{int(u['ligne_technique'].sum() - ecart.sum())} gardées")
    u = u[~ecart].copy()
    u["place"] = u["suffixe"].map(PLACES)
    u["acces"] = u["suffixe"].str.startswith("EU")
    u["ligne_technique_gardee"] = u["ligne_technique"]
    u = u.drop(columns=["ligne_technique"])
    bilan.append(f"Cotations retenues : {len(u)} ; émetteurs : {u['emetteur'].nunique()}")
    return u


def emetteurs(u, bilan):
    u = u.copy()
    u["fin"] = u["RetireDate"].fillna(pd.Timestamp("2026-12-31"))
    places = u.groupby("emetteur")["place"].nunique()
    multi = set(places[places > 1].index)
    bilan.append(f"Émetteurs cotés sur plusieurs des quatre places : {len(multi)}")

    def place_principale(g):
        pays = g["IssueISIN"].dropna().str[:2]
        candidates = {PAYS_PLACE[p] for p in pays if p in PAYS_PLACE} & set(g["place"])
        if len(candidates) == 1:
            return candidates.pop()
        return g.sort_values("fin").iloc[-1]["place"]

    e = u.groupby("emetteur").apply(lambda g: pd.Series({
        "place": place_principale(g),
        "nom": g.sort_values("fin").iloc[-1]["DocumentTitle"].split(",")[0],
        "isin_recent": g.sort_values("fin").iloc[-1]["IssueISIN"],
        "nb_lignes": len(g),
        "acces_seulement": bool(g["acces"].all()),
        "active": bool((g["AssetState"] == "AC").any()),
        "derniere_radiation": pd.NaT if (g["AssetState"] == "AC").any() else g["RetireDate"].max(),
        "multi_places": g.name in multi,
    }), include_groups=False).reset_index()
    return e


def main():
    args = [a for a in sys.argv[1:] if a != "--strict"]
    strict = "--strict" in sys.argv
    if len(args) != 2:
        sys.exit(__doc__)
    entree, sortie = args
    os.makedirs(sortie, exist_ok=True)
    bilan = [f"Univers, version {VERSION}" + (" (lecture stricte de R2)" if strict else ""), ""]
    u = construire(charger(entree), bilan, strict)
    e = emetteurs(u, bilan)
    bilan += ["", "Émetteurs par place : actifs aujourd'hui / radiés depuis 2008"]
    for p, g in e.groupby("place"):
        bilan.append(f"  {p} : {int(g['active'].sum())} / {int((~g['active']).sum())}"
                     f" (dont Euronext Access seulement : {int(g['acces_seulement'].sum())})")
    e["annee_radiation"] = e["derniere_radiation"].dt.year
    t = e[~e["active"]].pivot_table(index="annee_radiation", columns="place", values="emetteur",
                                    aggfunc="count", fill_value=0)
    bilan += ["", "Émetteurs radiés par année (dernière cotation de l'émetteur sur les quatre places)", t.to_string()]
    u.drop(columns=["racine"]).to_csv(os.path.join(sortie, f"univers_lignes_v{VERSION}.csv"), index=False)
    e.to_csv(os.path.join(sortie, f"univers_emetteurs_v{VERSION}.csv"), index=False)
    with open(os.path.join(sortie, f"univers_bilan_v{VERSION}.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(bilan) + "\n")
    print("\n".join(bilan))


if __name__ == "__main__":
    main()
