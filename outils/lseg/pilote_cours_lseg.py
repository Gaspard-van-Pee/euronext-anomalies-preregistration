"""
Pilote de l'extraction des cours dans LSEG Workspace (CodeBook), sur douze cotations, avant l'extraction complète.
Projet « Anomalies et MiFID II sur Euronext », protocole V5.15, section 3 ; dictionnaire, section 2.

Vérifie, sans rien enregistrer d'autre que de petits fichiers de contrôle :
  1. que les champs quotidiens du dictionnaire (cours, volume, plus haut, plus bas, rendement total, capitalisation)
     répondent pour des radiées comme pour des actives, de 2007 à 2025 ;
  2. le contrôle de troncature de la section 3 : dernière cotation effective (volume > 0) et nombre de jours cotés
     dans les 12 mois qui la précèdent, pour les cinq radiées de contrôle ;
  3. le paramètre qui donne le cours non ajusté des divisions et regroupements (dictionnaire : « à relever ») ;
  4. les champs fixes : date de première cotation, date d'introduction, code de marché (compartiment), statut.
"""

import pandas as pd

try:
    import lseg.data as ld
except ImportError:
    import refinitiv.data as ld

RADIEES = ["SCFI.BR^H13", "BEUK.BR^F16", "FNG.BR^D22", "HAMO.BR^H22", "MITRA.BR^I24"]
ACTIVES = ["UCB.BR", "ATEO.BR", "RLRT.BR", "AIR.PA", "ALJXR.PA", "ASML.AS", "GALP.LS"]
QUOTIDIENS = ["TR.PriceClose.date", "TR.PriceClose", "TR.Volume", "TR.HIGHPRICE", "TR.LOWPRICE",
              "TR.TotalReturn", "TR.CompanyMarketCap"]
FIXES = ["TR.ISIN", "TR.CommonName", "TR.ExchangeMarketIdCode", "TR.FOFirstTradingDate", "TR.IPODate",
         "TR.IsDelistedQuote", "TR.OrgInactiveEventTypeCode", "TR.OrgInactiveYear", "TR.OrgInactiveMonth",
         "TR.OrgInactiveDay"]
PERIODE = {"SDate": "2007-01-01", "EDate": "2025-12-31", "Frq": "D"}

ld.open_session()
pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 20)

print("1. Champs fixes")
try:
    print(ld.get_data(RADIEES + ACTIVES, FIXES).to_string(index=False))
except Exception as e:
    print("  erreur :", e)

print("\n2. Séries quotidiennes et contrôle de troncature")
bilan = []
for ric in RADIEES + ACTIVES:
    try:
        d = ld.get_data(ric, QUOTIDIENS, parameters=PERIODE)
    except Exception as e:
        print(f"  {ric} : erreur ({e})")
        continue
    d.columns = ["RIC", "date", "cours", "volume", "haut", "bas", "rend_total", "capi"]
    d["date"] = pd.to_datetime(d["date"], errors="coerce")
    d = d.dropna(subset=["date"]).sort_values("date")
    cotes = d[d["volume"].fillna(0) > 0]
    derniere = cotes["date"].max() if len(cotes) else pd.NaT
    an_avant = cotes[cotes["date"] > derniere - pd.DateOffset(years=1)] if len(cotes) else cotes
    bilan.append({"RIC": ric, "lignes": len(d), "premiere": d["date"].min(), "derniere_ligne": d["date"].max(),
                  "derniere_cotation_effective": derniere, "jours_cotes_12_mois": len(an_avant),
                  "lignes_apres_derniere_cotation": int((d["date"] > derniere).sum()) if len(cotes) else None,
                  "manquants": d[["cours", "volume", "haut", "bas", "rend_total", "capi"]].isna().sum().to_dict()})
    d.to_csv(f"pilote_{ric.replace('^', '_')}.csv", index=False)
print(pd.DataFrame(bilan).to_string(index=False))

print("\n3. Cours non ajusté (Archos, regroupement d'actions)")
for nom, extra in [("ajusté (défaut)", {}), ("Adjusted=0", {"Adjusted": 0}), ("Adjusted=0 texte", {"Adjusted": "0"})]:
    try:
        d = ld.get_data("ALJXR.PA", ["TR.PriceClose.date", "TR.PriceClose", "TR.Volume"],
                        parameters={**PERIODE, "SDate": "2023-01-01", **extra})
        d.columns = ["RIC", "date", "cours", "volume"]
        print(f"  {nom} : premier cours {d['cours'].iloc[0]}, dernier {d['cours'].iloc[-1]}, "
              f"plus haut {d['cours'].max()}, plus bas {d['cours'].min()}")
    except Exception as e:
        print(f"  {nom} : erreur ({e})")

ld.close_session()
print("\nTerminé. Envoyer tout le texte affiché ; les fichiers pilote_*.csv restent dans CodeBook.")
