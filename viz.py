"""Tool local make_dashboard : produit un dashboard Plotly de 4 graphiques et l'enregistre en HTML.

Ce tool est un @tool LangChain défini dans le code de l'agent (contrairement aux tools du serveur MCP,
qui tournent dans un autre processus). Il retourne une chaîne : le chemin du fichier et un résumé.
"""
import os

import pandas as pd
import plotly.graph_objects as go
from langchain_core.tools import tool
from plotly.subplots import make_subplots

BASE = os.path.dirname(__file__)
CSV = os.path.join(BASE, "data", "exoplanets.csv")
SORTIE = os.path.join(BASE, "assets", "dashboard.html")
TEXTE = ["pl_name", "hostname", "discoverymethod", "disc_facility", "pl_bmassprov"]
# Couleurs fixées dans le code : une couleur par groupe, la même dans le nuage, les boîtes et la légende.
# (Avec Plotly 7, sans couleur explicite, toutes les traces sortaient en noir.)
COULEURS = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#7f7f7f"]


@tool
def make_dashboard(group_by: str = "discoverymethod", x: str = "pl_orbsmax", y: str = "pl_bmasse") -> str:
    """Génère un dashboard de 4 graphiques sur les exoplanètes et l'enregistre dans assets/dashboard.html.

    Les 4 graphiques : nombre de planètes par groupe (barres), nombre de découvertes par année (courbe),
    nuage de points y en fonction de x (échelles logarithmiques, couleur = groupe), et boîtes à moustaches
    de y par groupe. À appeler quand l'utilisateur demande un graphique, un dashboard ou une visualisation.

    - group_by : colonne texte qui définit les groupes (discoverymethod ou disc_facility). Par défaut discoverymethod.
    - x, y : colonnes numériques du nuage de points. Par défaut pl_orbsmax (demi-grand axe, ua) et
      pl_bmasse (masse, masses terrestres). Autres : pl_rade, pl_orbper, pl_eqt, st_teff, st_mass, sy_dist.
    Retourne le chemin du fichier et un résumé de ce qui est affiché.
    """
    try:
        df = pd.read_csv(CSV)
        if group_by not in ("discoverymethod", "disc_facility"):
            return "Erreur : group_by doit valoir 'discoverymethod' ou 'disc_facility'."
        for col in (x, y):
            if col not in df.columns or col in TEXTE:
                nums = [c for c in df.columns if c not in TEXTE]
                return f"Erreur : {col!r} n'est pas une colonne numérique. Possibles : {', '.join(nums)}."

        # les 6 groupes les plus fréquents ; les autres sont regroupés pour garder des graphiques lisibles
        top = df[group_by].value_counts().head(6).index
        df["groupe"] = df[group_by].where(df[group_by].isin(top), "Autres")
        compte = df["groupe"].value_counts()
        par_an = df["disc_year"].value_counts().sort_index()
        nuage = df.dropna(subset=[x, y])
        nuage = nuage[(nuage[x] > 0) & (nuage[y] > 0)]

        fig = make_subplots(rows=2, cols=2, subplot_titles=(
            f"Planètes par {group_by}", "Découvertes par année",
            f"{y} en fonction de {x} (échelles log)", f"{y} par {group_by} (échelle log)"))
        couleur = {g: COULEURS[i % len(COULEURS)] for i, g in enumerate(compte.index)}
        fig.add_trace(go.Bar(x=compte.index, y=compte.values, name="Nombre de planètes", showlegend=False,
                             marker_color=[couleur[g] for g in compte.index]), 1, 1)
        fig.add_trace(go.Scatter(x=par_an.index, y=par_an.values, mode="lines+markers", name="Découvertes",
                                 showlegend=False, line_color="#1f77b4"), 1, 2)
        for g in compte.index:
            sous = nuage[nuage["groupe"] == g]
            fig.add_trace(go.Scatter(x=sous[x], y=sous[y], mode="markers", name=g, legendgroup=g,
                                     marker={"size": 5, "opacity": 0.6, "color": couleur[g]}), 2, 1)
            fig.add_trace(go.Box(y=sous[y], name=g, legendgroup=g, showlegend=False, marker_color=couleur[g]), 2, 2)
        fig.update_xaxes(type="log", row=2, col=1)
        fig.update_yaxes(type="log", row=2, col=1)
        fig.update_yaxes(type="log", row=2, col=2)
        fig.update_xaxes(title_text="Année", row=1, col=2)
        fig.update_yaxes(title_text="Nombre de planètes", row=1, col=1)
        fig.update_yaxes(title_text="Nombre de découvertes", row=1, col=2)
        fig.update_xaxes(title_text=x, row=2, col=1)
        fig.update_yaxes(title_text=y, row=2, col=1)
        fig.update_yaxes(title_text=y, row=2, col=2)
        fig.update_layout(height=850, title_text="Dashboard des exoplanètes confirmées (NASA Exoplanet Archive)")

        os.makedirs(os.path.dirname(SORTIE), exist_ok=True)
        fig.write_html(SORTIE, include_plotlyjs=True)
        return (f"Dashboard enregistré dans {SORTIE}. Contenu : {len(df)} planètes par {group_by} "
                f"({', '.join(map(str, compte.index))}), découvertes de {par_an.index.min()} à {par_an.index.max()}, "
                f"nuage de {len(nuage)} planètes ayant {x} et {y}.")
    except Exception as e:  # noqa: BLE001
        return f"Erreur : {type(e).__name__}: {e}"
