#!/usr/bin/env python3
"""
Extraction de la couverture analyste, I/B/E/S International (fichier detail), via WRDS.
Projet « Anomalies et MiFID II sur Euronext », Gaspard van Pée, protocole V5.15, section 11.

Le script se connecte à WRDS, lit les estimations de BPA à un an (FY1) des sociétés
belges, françaises, néerlandaises, portugaises et luxembourgeoises, et n'enregistre que
des comptages : nombre de courtiers distincts par société et par mois, de juin 2008 à
décembre 2025. Aucune estimation, aucun code de courtier ni d'analyste n'est écrit sur
le disque ; les lignes lues restent en mémoire le temps du calcul.

Utilisation
    python extraction_couverture_ibes.py --test    vérifie l'installation et le calcul, sans connexion
    python extraction_couverture_ibes.py           extraction complète (connexion à valider sur le téléphone)

Fichiers produits dans le dossier « sortie_ibes » :
    couverture_par_societe_mois.csv   comptages par ticker I/B/E/S et par mois
    societes.csv                      identifiants des sociétés retenues, premier et dernier mois présents
    journal_extraction.txt            déroulement, contrôles et empreintes des fichiers
En cas d'anomalie, le script s'arrête avant toute extraction et écrit diagnostic_ibes.txt.
"""

import argparse
import datetime as dt
import hashlib
import os
import re
import sys

import numpy as np
import pandas as pd

VERSION = "1.3 du 16 décembre 2026"
MOIS_MIN = (2008, 6)      # premier mois rapporté : contrôle de juin 2008 (protocole, section 11)
MOIS_MAX = (2025, 12)     # dernier mois de la série
DEBUT_LECTURE = "2007-07-01"   # début de la fenêtre de 12 mois qui se termine en juin 2008
FIN_LECTURE = "2025-12-31"
TABLES_DETAIL = ["detu_epsint", "det_epsint"]   # non ajustée de préférence ; les comptages n'en dépendent pas
TAILLE_LOT = 300

# Codes pays de la colonne country d'ibes.idsum, relevés le 16 décembre 2026 dans le diagnostic
# de la version 1.1. Les sociétés repères servent à les confirmer : chaque code doit être le plus
# fréquent parmi les lignes repères de son pays.
CODES_PAYS = {"Belgique": "EB", "France": "EF", "Pays-Bas": "EN", "Portugal": "EP", "Luxembourg": "EL"}
# Sociétés repères. Sans ibes.idsum, elles servent aussi à retrouver le code pays dans ibes.id.
REPERES = {
    "Belgique": [r"^UCB\b", r"^SOLVAY", r"^AGEAS", r"^COLRUYT", r"^ACKERMANS"],
    "France": [r"^TOTAL", r"^L.?OREAL", r"^DANONE", r"^MICHELIN", r"^SCHNEIDER EL"],
    "Pays-Bas": [r"^HEINEKEN", r"^KONINKLIJKE PHIL", r"^AKZO", r"^WOLTERS", r"^ASML"],
    "Portugal": [r"^GALP", r"^JERONIMO", r"^SONAE", r"^NAVIGATOR", r"^CTT"],
    "Luxembourg": [r"^ARCELORMITTAL", r"^APERAM", r"^SES\b", r"^SUBSEA"],
}
# Contrôle de la règle de choix de la mesure (protocole, section 11) : juin 2008 et juin 2012.
CONTROLES = {"UCB": r"^UCB\b", "Atenor": r"^ATENOR", "Roularta": r"^ROULARTA"}


def idx(annee, mois):
    return annee * 12 + mois - 1


IDX_MIN, IDX_MAX = idx(*MOIS_MIN), idx(*MOIS_MAX)


def libelle(i):
    return f"{i // 12:04d}-{i % 12 + 1:02d}"


def mois_index(dates):
    return dates.dt.year * 12 + dates.dt.month - 1


# ---------------------------------------------------------------- calcul des comptages

def fusionner(d, cles):
    """Fusionne les intervalles de mois [deb, fin] qui se chevauchent ou se touchent, par clé."""
    d = d.sort_values(cles + ["deb"]).reset_index(drop=True)
    fin_cumulee = d.groupby(cles, sort=False)["fin"].cummax()
    nouvelle_cle = (d[cles] != d[cles].shift(1)).any(axis=1)
    debut_bloc = nouvelle_cle | (d["deb"] > fin_cumulee.shift(1) + 1)
    bloc = debut_bloc.cumsum()
    agg = {c: (c, "first") for c in cles}
    agg.update(deb=("deb", "min"), fin=("fin", "max"))
    return d.groupby(bloc).agg(**agg).reset_index(drop=True)


def etendre(d, cles):
    """Une ligne par clé et par mois couvert, limitée à la période rapportée."""
    d = d.assign(deb=d["deb"].clip(lower=IDX_MIN), fin=d["fin"].clip(upper=IDX_MAX))
    d = d[d["fin"] >= d["deb"]]
    n = (d["fin"] - d["deb"] + 1).to_numpy()
    if n.sum() == 0:
        return pd.DataFrame(columns=cles + ["m"])
    out = d.loc[d.index.repeat(n), cles].reset_index(drop=True)
    decalage = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
    out["m"] = np.repeat(d["deb"].to_numpy(), n) + decalage
    return out


def compter(brut):
    """
    brut : ticker, estimator, analys, anndats, revdats (une ligne par estimation FY1).
    Deux définitions, calculées toutes deux :
      courtiers_annonce : courtiers ayant émis ou révisé une estimation dont la date d'annonce
                          (anndats) tombe dans les 12 mois qui se terminent à la fin du mois m
                          (définition du protocole, section 11) ;
      courtiers_actifs  : courtiers dont une estimation est en vigueur à un moment de ces 12 mois,
                          c'est-à-dire annoncée avant la fin de m et confirmée (revdats) après le
                          début de la fenêtre ; I/B/E/S ne crée pas de nouvelle ligne quand une
                          estimation est confirmée sans changement, il en avance seulement revdats.
    analystes_annonce compte les codes d'analyste distincts, première définition, à titre descriptif.
    """
    b = brut.dropna(subset=["ticker", "estimator", "anndats"]).copy()
    if b.empty:
        vide = pd.DataFrame(columns=["ticker", "mois", "courtiers_annonce", "courtiers_actifs", "analystes_annonce"])
        return vide, pd.DataFrame(columns=["premier_mois_ibes", "dernier_mois_ibes"])
    b["revdats"] = b["revdats"].fillna(b["anndats"])
    b.loc[b["revdats"] < b["anndats"], "revdats"] = b["anndats"]
    b["ma"] = mois_index(b["anndats"])
    b["mr"] = mois_index(b["revdats"])

    res = []
    for nom, cle, fin in [("courtiers_annonce", "estimator", "ma"),
                          ("courtiers_actifs", "estimator", "mr"),
                          ("analystes_annonce", "analys", "ma")]:
        sel = b.dropna(subset=[cle])
        d = pd.DataFrame({"ticker": sel["ticker"], cle: sel[cle],
                          "deb": sel["ma"], "fin": sel[fin] + 11}).drop_duplicates()
        d = fusionner(d, ["ticker", cle])
        lignes = etendre(d, ["ticker", cle])
        res.append(lignes.groupby(["ticker", "m"]).size().rename(nom))

    c = pd.concat(res, axis=1).fillna(0).astype(int).reset_index()
    c["mois"] = c["m"].map(libelle)
    c = c.sort_values(["ticker", "m"])[["ticker", "mois", "courtiers_annonce", "courtiers_actifs", "analystes_annonce"]]

    bornes = b.groupby("ticker").agg(premier=("ma", "min"), dernier=("mr", "max"))
    bornes["premier_mois_ibes"] = bornes["premier"].map(libelle)
    bornes["dernier_mois_ibes"] = bornes["dernier"].map(libelle)
    return c.reset_index(drop=True), bornes[["premier_mois_ibes", "dernier_mois_ibes"]]


# ---------------------------------------------------------------- mode test, sans connexion

def test():
    D = pd.Timestamp
    brut = pd.DataFrame([
        # ticker, courtier, analyste, annonce, confirmation
        ("T1", "A", "a1", D("2010-01-15"), D("2010-02-01")),
        ("T1", "A", "a2", D("2010-06-10"), D("2010-06-10")),
        ("T1", "B", "b1", D("2009-12-20"), D("2011-03-01")),
        ("T1", "C", "c1", D("2007-01-10"), D("2008-08-31")),   # annoncée avant la période, encore active
        ("T2", "A", "a9", D("2025-11-03"), None),             # confirmation absente
    ], columns=["ticker", "estimator", "analys", "anndats", "revdats"])
    brut["revdats"] = pd.to_datetime(brut["revdats"])
    c, bornes = compter(brut)
    v = lambda t, m, col: int(c.loc[(c.ticker == t) & (c.mois == m), col].sum())
    assert v("T1", "2010-06", "courtiers_annonce") == 2      # A et B
    assert v("T1", "2010-06", "analystes_annonce") == 3      # a1, a2, b1
    assert v("T1", "2010-12", "courtiers_annonce") == 1      # B sorti en novembre 2010
    assert v("T1", "2010-12", "courtiers_actifs") == 2       # B confirmé jusqu'en mars 2011
    assert v("T1", "2011-05", "courtiers_annonce") == 1      # A jusqu'en mai 2011
    assert v("T1", "2011-06", "courtiers_annonce") == 0
    assert v("T1", "2012-02", "courtiers_actifs") == 1       # B : mars 2011 + 11 mois
    assert v("T1", "2012-03", "courtiers_actifs") == 0
    assert v("T1", "2008-06", "courtiers_annonce") == 0      # C annoncé en 2007, fenêtre close
    assert v("T1", "2008-06", "courtiers_actifs") == 1       # C confirmé en août 2008
    assert v("T1", "2009-07", "courtiers_actifs") == 1 and v("T1", "2009-08", "courtiers_actifs") == 0
    assert v("T2", "2025-12", "courtiers_annonce") == 1      # dernier mois inclus
    assert c["mois"].min() >= libelle(IDX_MIN) and c["mois"].max() <= libelle(IDX_MAX)
    assert bornes.loc["T1", "premier_mois_ibes"] == "2007-01"
    vide, _ = compter(brut.iloc[0:0])
    assert vide.empty
    # Codes pays : des filiales cotées ailleurs (Gabon, Sénégal, Suisse) ne doivent pas tromper le contrôle.
    ident = pd.DataFrame({"cname": ["UCB SA", "SOLVAY SA", "TOTAL SA", "TOTAL GABON", "TOTAL SENEGAL",
                                    "MICHELIN FIN B", "TOTAL ACCESS", "L'OREAL", "HEINEKEN NV", "GALP ENERGIA", "APERAM"],
                          "code": ["EB", "EB", "EF", "KG", "SE", "ES", "FT", "EF", "EN", "EP", "EL"]})
    trouves, manquants = codes_pays(ident, "code", [], CODES_PAYS)
    assert trouves == CODES_PAYS and not manquants
    ident.loc[ident.cname == "L'OREAL", "code"] = "KG"
    trouves, manquants = codes_pays(ident, "code", [], CODES_PAYS)
    assert "France" not in trouves and len(manquants) == 1
    print("Test réussi : installation correcte et comptages conformes aux cas prévus.")


# ---------------------------------------------------------------- extraction WRDS

def empreinte(chemin):
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def arret(sortie, texte):
    chemin = os.path.join(sortie, "diagnostic_ibes.txt")
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(texte)
    print(f"\nArrêt avant extraction. Merci d'envoyer le fichier {chemin} à Gaspard van Pée.")
    sys.exit(1)


def codes_pays(ident, colonne_code, journal, attendus=None):
    """Confirme (attendus donnés) ou retrouve, pour chaque pays, le code utilisé dans `colonne_code`."""
    noms = ident["cname"].fillna("").str.upper()
    trouves, manquants = {}, []
    for pays, motifs in REPERES.items():
        masque = np.zeros(len(ident), dtype=bool)
        for motif in motifs:
            masque |= noms.str.contains(motif, regex=True).to_numpy()
        codes = ident.loc[masque, colonne_code].dropna().astype(str).str.strip()
        codes = codes[codes != ""]
        if codes.empty:
            manquants.append(pays)
            continue
        freq = codes.value_counts()
        if attendus:
            code, n = attendus[pays], int(freq.get(attendus[pays], 0))
            journal.append(f"  {pays} : code « {code} » ({n} lignes repères sur {freq.sum()} ; "
                           f"code le plus fréquent parmi elles : « {freq.index[0]} », {freq.iloc[0]} lignes)")
            if n < freq.iloc[0]:
                manquants.append(f"{pays} (code « {code} » non confirmé)")
            else:
                trouves[pays] = code
            continue
        part = freq.iloc[0] / freq.sum()
        journal.append(f"  {pays} : code « {freq.index[0]} » ({freq.iloc[0]} lignes repères sur {freq.sum()}, part {part:.0%})")
        if part < 0.5:
            manquants.append(f"{pays} (code ambigu)")
        else:
            trouves[pays] = freq.index[0]
    return trouves, manquants


def tableau_codes(ident, colonne_code):
    lignes = []
    for code, groupe in ident.groupby(colonne_code):
        exemples = ", ".join(groupe["cname"].dropna().astype(str).unique()[:4])
        lignes.append(f"{code}\t{len(groupe)}\t{exemples}")
    return "\n".join(lignes)


def extraire(sortie, utilisateur):
    import wrds

    journal = [f"Extraction de la couverture I/B/E/S, script version {VERSION}",
               f"Date (UTC) : {dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M}",
               f"Empreinte SHA-256 du script : {empreinte(os.path.abspath(__file__))}",
               f"Versions : wrds {getattr(wrds, '__version__', '?')}, pandas {pd.__version__}", ""]

    print("Connexion à WRDS : identifiant et mot de passe, puis validation sur le téléphone.")
    db = wrds.Connection(wrds_username=utilisateur) if utilisateur else wrds.Connection()

    tables = set(db.list_tables(library="ibes"))
    detail = next((t for t in TABLES_DETAIL if t in tables), None)
    diag = [f"Tables I/B/E/S visibles ({len(tables)}) :", ", ".join(sorted(tables)), ""]
    if detail is None or ("idsum" not in tables and "id" not in tables):
        arret(sortie, "\n".join(diag + ["Table detail internationale ou table d'identifiants introuvable : "
                                        "l'abonnement couvre-t-il I/B/E/S International, fichier detail ?"]))
    colonnes = {}
    for t in [detail, "idsum", "id"]:
        if t in tables:
            desc = db.describe_table(library="ibes", table=t)
            noms_col = desc["name"] if "name" in desc.columns else desc.iloc[:, 0]
            colonnes[t] = set(noms_col.astype(str).str.lower())
    for t, cols in colonnes.items():
        diag.append(f"Colonnes de ibes.{t} : {', '.join(sorted(cols))}")
    requis = {"ticker", "estimator", "analys", "fpi", "anndats", "revdats"}
    if not requis <= colonnes[detail]:
        arret(sortie, "\n".join(diag + [f"Colonnes manquantes dans ibes.{detail} : {sorted(requis - colonnes[detail])}"]))
    journal.append(f"Table detail : ibes.{detail}")

    # Identifiants des sociétés internationales et codes pays. ibes.id ne sert qu'en l'absence
    # d'ibes.idsum : les deux premiers caractères de son champ cusip n'indiquent pas toujours le pays.
    tickers, ident_garde = set(), []
    for t in (["idsum"] if "idsum" in colonnes else ["id"]):
        cols = colonnes[t]
        champs = [c for c in ["ticker", "cusip", "oftic", "cname", "country", "usfirm"] if c in cols]
        ident = db.raw_sql(f"select distinct {', '.join(champs)} from ibes.{t}")
        for c in ["ticker", "cusip", "oftic", "cname", "country"]:
            if c in ident.columns:
                ident[c] = ident[c].map(lambda x: x.strip() if isinstance(x, str) else x)
        if "usfirm" in ident.columns:   # filtre fait ici : le type de la colonne varie selon les tables
            ident = ident[pd.to_numeric(ident["usfirm"], errors="coerce") == 0].drop(columns=["usfirm"])
        if "country" in ident.columns:
            ident["code"] = ident["country"]
            origine = "la colonne country"
        else:
            ident["code"] = ident["cusip"].astype(str).str[:2]
            origine = "les deux premiers caractères du champ cusip"
        journal.append(f"ibes.{t} : {len(ident)} lignes d'identifiants internationales ; code pays lu dans {origine}")
        trouves, manquants = codes_pays(ident, "code", journal,
                                        CODES_PAYS if "country" in ident.columns else None)
        diag.append(f"\nibes.{t}, codes rencontrés (code, lignes, exemples) :\n{tableau_codes(ident, 'code')}")
        if manquants:
            journal.append(f"  pays non reconnus dans ibes.{t} : {', '.join(manquants)}")
            arret(sortie, "\n".join(diag + journal))
        garde = ident[ident["code"].isin(trouves.values())].copy()
        garde["source"] = t
        ident_garde.append(garde)
        tickers |= set(garde["ticker"].dropna().astype(str))
        journal.append(f"  {garde['ticker'].nunique()} tickers retenus dans ibes.{t}")

    valides = sorted(t for t in tickers if re.fullmatch(r"[!-~]+", t))   # caractères imprimables, sans espace
    journal.append(f"Tickers retenus : {len(valides)}"
                   + (f" ({len(tickers) - len(valides)} écartés pour caractères inattendus)" if len(valides) < len(tickers) else ""))
    tickers = valides
    if len(tickers) < 300:
        arret(sortie, "\n".join(diag + journal + ["Moins de 300 sociétés retenues : sélection invraisemblable."]))

    # Lecture des estimations FY1 et calcul, lot par lot : chaque société est comptée
    # indépendamment, et rien n'est écrit sur le disque.
    filtre_mesure = "and measure = 'EPS'" if "measure" in colonnes[detail] else ""
    parts_c, parts_b, n_lues, n_societes = [], [], 0, 0
    for i in range(0, len(tickers), TAILLE_LOT):
        lot = ", ".join("'" + t.replace("'", "''") + "'" for t in tickers[i:i + TAILLE_LOT])
        sql = (f"select ticker, estimator, analys, anndats, revdats from ibes.{detail} "
               f"where ticker in ({lot}) and fpi = '1' {filtre_mesure} "
               f"and anndats <= '{FIN_LECTURE}' "
               f"and (anndats >= '{DEBUT_LECTURE}' or revdats >= '{DEBUT_LECTURE}')")
        brut = db.raw_sql(sql, date_cols=["anndats", "revdats"])
        if len(brut):
            for c in ["ticker", "estimator", "analys"]:
                brut[c] = brut[c].astype("string").str.strip()
            for c in ["anndats", "revdats"]:
                brut[c] = pd.to_datetime(brut[c], errors="coerce")
            n_lues += len(brut)
            n_societes += brut["ticker"].nunique()
            c_lot, b_lot = compter(brut)
            parts_c.append(c_lot)
            parts_b.append(b_lot)
        del brut
        print(f"  lot {i // TAILLE_LOT + 1} sur {(len(tickers) - 1) // TAILLE_LOT + 1} traité")
    db.close()
    if n_lues == 0:
        arret(sortie, "\n".join(diag + journal + ["Aucune estimation FY1 lue pour les sociétés retenues."]))
    journal.append(f"Estimations FY1 lues (non conservées) : {n_lues}, sur {n_societes} sociétés")
    couverture = pd.concat(parts_c, ignore_index=True)
    bornes = pd.concat(parts_b)

    ident = pd.concat(ident_garde, ignore_index=True)
    ident = ident.drop(columns=["code"]).drop_duplicates()
    ident = ident.merge(bornes, left_on="ticker", right_index=True, how="left")

    # Contrôles de la règle de choix de la mesure.
    journal.append("\nContrôle du protocole (section 11), courtiers distincts, définition du protocole / actifs :")
    noms = ident["cname"].fillna("").str.upper()
    for nom, motif in CONTROLES.items():
        tk = sorted(set(ident.loc[noms.str.contains(motif, regex=True), "ticker"].astype(str)))
        for mois in ["2008-06", "2012-06"]:
            sel = couverture[couverture["ticker"].isin(tk) & (couverture["mois"] == mois)]
            journal.append(f"  {nom} ({', '.join(tk) or 'introuvable'}), {mois} : "
                           f"{int(sel['courtiers_annonce'].sum())} / {int(sel['courtiers_actifs'].sum())}")

    f1 = os.path.join(sortie, "couverture_par_societe_mois.csv")
    f2 = os.path.join(sortie, "societes.csv")
    couverture.to_csv(f1, index=False)
    ident.sort_values(["ticker", "source"]).to_csv(f2, index=False)
    journal += ["", f"{os.path.basename(f1)} : {len(couverture)} lignes, SHA-256 {empreinte(f1)}",
                f"{os.path.basename(f2)} : {len(ident)} lignes, SHA-256 {empreinte(f2)}",
                "Aucune estimation individuelle ni aucun code de courtier ou d'analyste n'a été enregistré."]
    with open(os.path.join(sortie, "journal_extraction.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(journal) + "\n")
    print("\n".join(journal))
    print(f"\nTerminé. Merci d'envoyer les trois fichiers du dossier « {sortie} » à Gaspard van Pée.")


def main():
    p = argparse.ArgumentParser(description="Couverture analyste I/B/E/S International, comptages seulement.")
    p.add_argument("--test", action="store_true", help="vérifie le calcul sur des données fictives, sans connexion")
    p.add_argument("--utilisateur", help="identifiant WRDS (sinon demandé à la connexion)")
    p.add_argument("--sortie", default="sortie_ibes", help="dossier des fichiers produits")
    a = p.parse_args()
    if a.test:
        test()
        return
    os.makedirs(a.sortie, exist_ok=True)
    extraire(a.sortie, a.utilisateur)


if __name__ == "__main__":
    main()
