"""
Pilote n° 4 : cours non ajusté autour des divisions de Dassault Systèmes (par cinq, 7 juillet 2021) et
d'Eurofins Scientific (par dix, 19 novembre 2020). Le contrôle D42 du script d'extraction n'a obtenu aucun volume
en euros sur ces fenêtres : on regarde ici ce que renvoie chaque source candidate. Rien n'est enregistré.
"""

import pandas as pd

try:
    import lseg.data as ld
except ImportError:
    import refinitiv.data as ld

CAS = [("DAST.PA", "2021-06-30", "2021-07-14"), ("EUFI.PA", "2020-11-12", "2020-11-26")]

ld.open_session()
pd.set_option("display.width", 250)


def montrer(titre, fonction):
    try:
        t = fonction()
        print(f"  {titre} : {len(t)} lignes")
        print(t.to_string())
    except Exception as e:
        print(f"  {titre} : erreur ({str(e)[:200]})")


for ric, debut, fin in CAS:
    print(f"\n{ric}, du {debut} au {fin}")
    for nom, extra in [("get_history non ajusté", {"adjustments": "unadjusted"}), ("get_history par défaut", {})]:
        montrer(nom, lambda: ld.get_history(universe=ric, fields=["TRDPRC_1", "ACVOL_UNS"], interval="daily",
                                            start=debut, end=fin, **extra))
    montrer("get_history sans champ précisé, non ajusté",
            lambda: ld.get_history(universe=ric, interval="daily", start=debut, end=fin,
                                   adjustments="unadjusted").iloc[:, :8])
    montrer("TR.CLOSEPRICE et TR.ACCUMULATEDVOLUME non ajustés, année entière puis fenêtre",
            lambda: ld.get_data(ric, ["TR.CLOSEPRICE(Adjusted=0).date", "TR.CLOSEPRICE(Adjusted=0)",
                                      "TR.ACCUMULATEDVOLUME(Adjusted=0)"],
                                parameters={"SDate": debut[:4] + "-01-01", "EDate": debut[:4] + "-12-31", "Frq": "D"})
            .set_axis(["RIC", "date", "cours", "volume"], axis=1)
            .assign(date=lambda d: pd.to_datetime(d["date"], errors="coerce"))
            .query("date >= @debut and date <= @fin"))

ld.close_session()
print("\nTerminé. Envoyer tout le texte affiché.")
