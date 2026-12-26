"""
Pilote n° 3 de l'extraction des cours LSEG (CodeBook) : les deux regroupements d'actions d'Archos.
Dates publiées par la société : 10 000 anciennes pour 1 nouvelle (opérations jusqu'au 10 mars 2022) et
400 anciennes pour 1 nouvelle (premières cotations des actions regroupées le 9 novembre 2023).

Pour quelques jours autour de chaque regroupement, affiche le cours ajusté et non ajusté, deux mesures du volume
et le rendement total du jour. Attendus : le cours non ajusté est multiplié par la parité le jour de l'opération,
le cours ajusté ne saute pas, et le rendement total du jour reste d'un ordre de grandeur normal.
Rien n'est enregistré.
"""

import pandas as pd

try:
    import lseg.data as ld
except ImportError:
    import refinitiv.data as ld

RIC = "ALJXR.PA"
FENETRES = [("2022-03-04", "2022-03-18"), ("2023-11-03", "2023-11-15"), ("2025-12-22", "2025-12-31")]
CHAMPS = {"cours_ajuste": ("TR.CLOSEPRICE", {"Adjusted": 1}),
          "cours_brut": ("TR.CLOSEPRICE", {"Adjusted": 0}),
          "volume": ("TR.Volume", {}),
          "volume_brut": ("TR.ACCUMULATEDVOLUME", {"Adjusted": 0}),
          "rend_total_jour": ("TR.TotalReturn", {})}

ld.open_session()
pd.set_option("display.width", 250)

for debut, fin in FENETRES:
    print(f"\nDu {debut} au {fin}")
    tableau = []
    for nom, (champ, extra) in CHAMPS.items():
        try:
            d = ld.get_data(RIC, [champ + ".date", champ],
                            parameters={"SDate": debut, "EDate": fin, "Frq": "D", **extra}).iloc[:, 1:3]
            d.columns = ["date", nom]
            d["date"] = pd.to_datetime(d["date"], errors="coerce")
            tableau.append(d.dropna(subset=["date"]).drop_duplicates("date").set_index("date"))
        except Exception as e:
            print(f"  {nom} : erreur ({e})")
    try:
        h = ld.get_history(universe=RIC, fields=["TRDPRC_1", "ACVOL_UNS"], interval="daily",
                           start=debut, end=fin, adjustments="unadjusted")
        h.columns = ["hist_cours_brut", "hist_volume_brut"]
        h.index = pd.to_datetime(h.index)
        tableau.append(h)
    except Exception as e:
        print(f"  get_history : erreur ({e})")
    if tableau:
        print(pd.concat(tableau, axis=1).to_string())

ld.close_session()
print("\nTerminé. Envoyer tout le texte affiché.")
