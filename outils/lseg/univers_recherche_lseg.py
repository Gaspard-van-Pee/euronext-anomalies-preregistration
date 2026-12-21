"""
Liste des cotations d'actions des quatre places historiques (Bruxelles, Paris, Amsterdam, Lisbonne), radiées comprises,
par l'outil de recherche de LSEG Workspace (vue EquityQuotes). À lancer dans CodeBook.
Projet « Anomalies et MiFID II sur Euronext », protocole V5.15, section 1 et étape 1 de la section 15.

Méthode retenue après le test du 21 décembre 2026 (journal, entrée 42) : le Screener ne retrouve aucune des cinq
radiées belges de contrôle, la recherche les retrouve toutes. Aucune donnée de cours ni de rendement n'est lue ici,
seulement les fiches des cotations (code, nom, place, statut, date de retrait, ISIN, catégorie, identifiants).

Étape A : relevé des codes de place dont le nom contient « Euronext ».
Étape B : pour chaque code des quatre places, toutes les cotations, actives puis radiées année par année, pour rester
sous la limite de 10 000 résultats par requête. Fichier produit dans CodeBook : univers_cotations_lseg.csv, à
télécharger (clic droit, Download) et à ranger dans data/lseg/ du dépôt, hors Git.
"""

import datetime as dt

import pandas as pd

try:
    import lseg.data as ld
except ImportError:
    import refinitiv.data as ld

VUE = ld.discovery.Views.EQUITY_QUOTES
CHAMPS = ("RIC,DocumentTitle,ExchangeCode,ExchangeName,AssetState,ListingStatus,RetireDate,IssueISIN,"
          "RCSAssetCategoryLeaf,IsPrimaryRIC,IssuerOAPermID,PermID,RCSIssuerCountryLeaf")
PLACES = ["Brussels", "Paris", "Amsterdam", "Lisbon"]
LIMITE = 10000

ld.open_session()


def chercher(filtre, champs=CHAMPS):
    try:
        return ld.discovery.search(view=VUE, filter=filtre, select=champs, top=LIMITE)
    except Exception as e:
        print(f"  erreur pour « {filtre} » : {e}")
        return pd.DataFrame()


# Étape A : codes de place. Les places sont retrouvées à partir de cotations connues, une par place et par compartiment.
print("A. Codes de place")
reperes = ["UCB.BR", "ABI.BR", "AIR.PA", "ALCJ.PA", "ASML.AS", "AD.AS", "GALP.LS", "JMT.LS"]
codes = {}
for ric in reperes:
    r = chercher(f"RIC eq '{ric}'", "RIC,ExchangeCode,ExchangeName")
    if len(r):
        codes[r["ExchangeCode"].iloc[0]] = r["ExchangeName"].iloc[0]
# Autres codes dont le nom contient l'une des quatre places (compartiments Growth, Access, anciens marchés).
for place in PLACES:
    r = chercher(f"ExchangeName eq '*{place}*' and AssetState eq 'AC'", "ExchangeCode,ExchangeName")
    for _, x in r.drop_duplicates().iterrows():
        codes[x["ExchangeCode"]] = x["ExchangeName"]
for c, n in sorted(codes.items()):
    print(f"  {c} : {n}")

# Étape B : cotations par code, actives puis radiées par année de retrait.
print("\nB. Cotations")
morceaux = []
for code in sorted(codes):
    tranches = [("actives", f"ExchangeCode eq '{code}' and AssetState eq 'AC'")]
    tranches += [(str(a), f"ExchangeCode eq '{code}' and AssetState eq 'DC' and RetireDate ge {a}-01-01 and RetireDate lt {a + 1}-01-01")
                 for a in range(2000, dt.date.today().year + 1)]
    tranches += [("avant 2000", f"ExchangeCode eq '{code}' and AssetState eq 'DC' and RetireDate lt 2000-01-01")]
    total = 0
    for nom, filtre in tranches:
        r = chercher(filtre)
        if len(r) >= LIMITE:
            print(f"  ATTENTION {code} {nom} : limite de {LIMITE} atteinte, résultats tronqués")
        if len(r):
            r["tranche"] = nom
            morceaux.append(r)
            total += len(r)
    tout = chercher(f"ExchangeCode eq '{code}'", "RIC")
    print(f"  {code} ({codes[code]}) : {total} cotations par tranches ; {len(tout)} sans découpage"
          + ("" if len(tout) < LIMITE else " (tronqué)"))

univers = pd.concat(morceaux, ignore_index=True).drop_duplicates(subset=["RIC"])
univers.to_csv("univers_cotations_lseg.csv", index=False)
print(f"\nFichier univers_cotations_lseg.csv : {len(univers)} cotations distinctes")
print(univers.groupby(["ExchangeCode", "AssetState"]).size().to_string())
controle = ["SCFI.BR^H13", "BEUK.BR^F16", "FNG.BR^D22", "HAMO.BR^H22", "MITRA.BR^I24"]
print("Radiées de contrôle présentes :", [r for r in controle if r in set(univers["RIC"])])

ld.close_session()
