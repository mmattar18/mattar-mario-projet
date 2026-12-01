"""Télécharge le jeu de données des exoplanètes confirmées (NASA Exoplanet Archive).

Usage : python data/download_data.py
Écrit data/exoplanets.csv (une ligne par planète, 17 colonnes choisies).
"""
import os
import urllib.request

URL = (
    "https://exoplanetarchive.ipac.caltech.edu/TAP/sync?query="
    "select+pl_name,hostname,discoverymethod,disc_year,disc_facility,sy_snum,sy_pnum,"
    "pl_orbper,pl_rade,pl_bmasse,pl_bmassprov,pl_eqt,pl_orbsmax,st_teff,st_rad,st_mass,sy_dist"
    "+from+pscomppars&format=csv"
)
SORTIE = os.path.join(os.path.dirname(__file__), "exoplanets.csv")

if __name__ == "__main__":
    urllib.request.urlretrieve(URL, SORTIE)
    with open(SORTIE, encoding="utf-8") as f:
        print(sum(1 for _ in f) - 1, "planètes écrites dans", SORTIE)
