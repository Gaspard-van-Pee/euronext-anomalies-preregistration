"""
Test des méthodes de constitution de l'univers dans LSEG Workspace (CodeBook), avant toute extraction par place.
Projet « Anomalies et MiFID II sur Euronext », protocole V5.15, section 1 : l'inclusion des instruments inactifs
est vérifiée sur cinq sociétés belges radiées avant usage.

À lancer dans CodeBook (Workspace). Le script n'enregistre rien : il affiche, pour chaque méthode, le nombre de
résultats et les radiées de contrôle retrouvées.
"""

try:
    import lseg.data as ld
except ImportError:
    import refinitiv.data as ld

RADIEES = ["SCFI.BR^H13", "BEUK.BR^F16", "FNG.BR^D22", "HAMO.BR^H22", "MITRA.BR^I24"]
CHAMPS = "RIC,DocumentTitle,ExchangeCode,ExchangeName,AssetState,ListingStatus,RetireDate,IssueISIN,RCSAssetCategoryLeaf"
VUE = ld.discovery.Views.EQUITY_QUOTES

ld.open_session()


def bilan(nom, rics, erreur=None):
    if erreur:
        print(f"{nom} : erreur ({erreur})")
        return
    rics = set(str(r) for r in rics)
    trouvees = [r for r in RADIEES if r in rics]
    print(f"{nom} : {len(rics)} résultats ; radiées retrouvées {len(trouvees)}/5 {trouvees}")


# 1. Ce que LSEG sait des cinq radiées : codes de place et statut, pour écrire les filtres suivants.
print("1. Fiches des cinq radiées")
codes_place = set()
for ric in RADIEES:
    try:
        r = ld.discovery.search(view=VUE, filter=f"RIC eq '{ric}'", select=CHAMPS, top=1)
        print(r.to_string(index=False) if len(r) else f"{ric} : introuvable dans la recherche")
        if len(r) and "ExchangeCode" in r.columns:
            codes_place.update(r["ExchangeCode"].dropna().astype(str))
    except Exception as e:
        print(f"{ric} : erreur ({e})")
print("Codes de place relevés :", codes_place, "\n")

# 2. Screener, actions actives ou inactives, filtre par code de marché (MIC) de Bruxelles.
print("2. Screener")
for nom, expr in [
    ("Screener, place XBRU", 'SCREEN(U(IN(Equity(active or inactive,public,primary))),IN(TR.ExchangeMarketIdCode,"XBRU"))'),
    ("Screener, place XBRU, sans « primary »", 'SCREEN(U(IN(Equity(active or inactive,public))),IN(TR.ExchangeMarketIdCode,"XBRU"))'),
    ("Screener, siège en Belgique", 'SCREEN(U(IN(Equity(active or inactive,public,primary))),IN(TR.HQCountryCode,"BE"))'),
]:
    try:
        df = ld.get_data(universe=expr, fields=["TR.RIC"])
        bilan(nom, df.iloc[:, 0])
    except Exception as e:
        bilan(nom, [], e)
print()

# 3. Recherche (équivalent d'Advanced Search), cotations radiées sur la place de Bruxelles.
print("3. Recherche")
for code in sorted(codes_place) or ["BRU"]:
    for nom, filtre in [
        (f"Recherche, place {code}, AssetState DC", f"ExchangeCode eq '{code}' and AssetState eq 'DC'"),
        (f"Recherche, place {code}, ListingStatus DEL", f"ExchangeCode eq '{code}' and ListingStatus eq 'DEL'"),
        (f"Recherche, place {code}, toutes", f"ExchangeCode eq '{code}'"),
    ]:
        try:
            df = ld.discovery.search(view=VUE, filter=filtre, select="RIC", top=10000)
            bilan(nom, df["RIC"] if len(df) else [])
        except Exception as e:
            bilan(nom, [], e)

ld.close_session()
