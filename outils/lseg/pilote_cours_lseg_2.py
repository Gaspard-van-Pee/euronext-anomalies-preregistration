"""
Pilote n° 2 de l'extraction des cours LSEG (CodeBook), après le pilote n° 1 du 26 décembre 2026.

Le pilote n° 1 a montré trois choses à éclaircir :
  A. Les radiées reçoivent autant de lignes que si elles avaient été cotées jusqu'en 2025, alors que la dernière
     date de cours est celle de la radiation : les champs demandés ensemble ne sont donc pas alignés sur une même
     date. On demande ici chaque champ avec sa propre date, et on compte les dates en double.
  B. Le paramètre Adjusted=0 de TR.PriceClose ne change rien. On teste TR.CLOSEPRICE, qui accepte ce paramètre,
     et on repère les dates où le rapport entre cours non ajusté et cours ajusté change (divisions, regroupements).
  C. On teste ld.get_history, qui renvoie un tableau indexé par date, avec et sans ajustement.
Seuls des comptes et quelques valeurs sont affichés ; rien n'est enregistré.
"""

import pandas as pd

try:
    import lseg.data as ld
except ImportError:
    import refinitiv.data as ld

TESTS = ["MITRA.BR^I24", "FNG.BR^D22", "UCB.BR"]
CHAMPS = ["TR.PriceClose", "TR.Volume", "TR.TotalReturn", "TR.CompanyMarketCap", "TR.HIGHPRICE", "TR.LOWPRICE"]
PERIODE = {"SDate": "2007-01-01", "EDate": "2025-12-31", "Frq": "D"}

ld.open_session()
pd.set_option("display.width", 250)


def serie(ric, champ, extra=None):
    """Un champ quotidien avec sa propre date ; renvoie un tableau date, valeur."""
    d = ld.get_data(ric, [champ + ".date", champ], parameters={**PERIODE, **(extra or {})})
    d = d.iloc[:, 1:3]
    d.columns = ["date", "valeur"]
    d["date"] = pd.to_datetime(d["date"], errors="coerce")
    return d


print("A. Chaque champ avec sa propre date")
for ric in TESTS:
    for champ in CHAMPS:
        try:
            d = serie(ric, champ)
            ok = d.dropna(subset=["date"])
            print(f"  {ric:13} {champ:20} lignes {len(d):5}  sans date {d['date'].isna().sum():5}  "
                  f"dates en double {ok['date'].duplicated().sum():5}  valeurs {d['valeur'].notna().sum():5}  "
                  f"de {ok['date'].min()} à {ok['date'].max()}")
        except Exception as e:
            print(f"  {ric:13} {champ:20} erreur ({e})")

print("\nB. Cours non ajusté avec TR.CLOSEPRICE (Archos, puis UCB)")
for ric in ["ALJXR.PA", "UCB.BR"]:
    try:
        aj = serie(ric, "TR.CLOSEPRICE", {"Adjusted": 1}).dropna().drop_duplicates("date").set_index("date")
        na = serie(ric, "TR.CLOSEPRICE", {"Adjusted": 0}).dropna().drop_duplicates("date").set_index("date")
        r = (na["valeur"] / aj["valeur"]).dropna().round(4)
        sauts = r[r != r.shift()]
        print(f"  {ric} : {len(aj)} cours ajustés, {len(na)} non ajustés ; "
              f"{len(sauts)} valeurs du rapport non ajusté / ajusté, avec leur première date :")
        print("   ", ", ".join(f"{k.date()} : {v}" for k, v in sauts.head(15).items()))
    except Exception as e:
        print(f"  {ric} : erreur ({e})")

print("\nC. ld.get_history")
for ric in ["MITRA.BR^I24", "ALJXR.PA"]:
    for nom, extra in [("défaut", {}), ("non ajusté", {"adjustments": "unadjusted"})]:
        try:
            h = ld.get_history(universe=ric, fields=["TRDPRC_1", "ACVOL_UNS"], interval="daily",
                               start="2007-01-01", end="2025-12-31", **extra)
            print(f"  {ric:13} {nom:11} lignes {len(h):5}  de {h.index.min()} à {h.index.max()}  "
                  f"premier cours {h.iloc[0, 0]}  dernier {h.iloc[-1, 0]}")
        except Exception as e:
            print(f"  {ric:13} {nom:11} erreur ({e})")

ld.close_session()
print("\nTerminé. Envoyer tout le texte affiché.")
