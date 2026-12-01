# Source des données

**Jeu de données :** planètes extrasolaires confirmées, table `pscomppars` (Planetary Systems Composite Parameters)
de la NASA Exoplanet Archive.

- **URL :** https://exoplanetarchive.ipac.caltech.edu (export CSV via l'API TAP, requête dans `download_data.py`)
- **Date de récupération :** 24 novembre 2026
- **Contenu :** 6 473 planètes confirmées, une ligne par planète, 17 colonnes sélectionnées
- **Régénération :** `python data/download_data.py` (le contenu évolue : de nouvelles planètes sont ajoutées régulièrement)
- **Licence / citation :** données publiques de la NASA. L'archive ne donne pas de licence formelle ; elle demande
  d'inclure son texte de remerciement (https://exoplanetarchive.ipac.caltech.edu/docs/acknowledge.html), qui commence
  par « This research has made use of the NASA Exoplanet Archive, which is operated by the California Institute of
  Technology... », et de citer Christiansen et al. (2025), *Planetary Science Journal*, DOI 10.3847/PSJ/ade3c2.
- **DOI de la table :** Planetary Systems Composite Parameters, DOI 10.26133/NEA13.
- **Données personnelles :** aucune (objets astronomiques).

## Colonnes

| Colonne | Signification | Unité |
| --- | --- | --- |
| `pl_name` | nom de la planète | |
| `hostname` | nom de l'étoile hôte | |
| `discoverymethod` | méthode de découverte (Transit, Radial Velocity, Microlensing, Imaging...) | |
| `disc_year` | année de découverte | |
| `disc_facility` | télescope ou observatoire de découverte | |
| `sy_snum` | nombre d'étoiles du système | |
| `sy_pnum` | nombre de planètes du système | |
| `pl_orbper` | période orbitale | jours |
| `pl_rade` | rayon de la planète | rayons terrestres |
| `pl_bmasse` | masse de la planète (ou masse minimale M·sin i, ou masse estimée : voir `pl_bmassprov`) | masses terrestres |
| `pl_bmassprov` | provenance de la masse : `Mass` (mesurée), `M-R relationship` (estimée), `Msini`, `Msin(i)/sin(i)` | |
| `pl_eqt` | température d'équilibre | K |
| `pl_orbsmax` | demi-grand axe de l'orbite | ua |
| `st_teff` | température effective de l'étoile | K |
| `st_rad` | rayon de l'étoile | rayons solaires |
| `st_mass` | masse de l'étoile | masses solaires |
| `sy_dist` | distance du système à la Terre | parsecs |

## Limites et biais de collecte

- **Valeurs manquantes :** `pl_eqt` 8,4 %, `pl_orbsmax` 7,7 %, `pl_orbper` 5,5 %, `st_rad` 5,2 %, `st_teff` 4,8 %,
  `pl_rade` 0,8 %, `pl_bmasse` 0,5 %. Ces taux sont faibles parce que la table `pscomppars` est une table
  « composite » : pour chaque planète, l'archive choisit les meilleurs paramètres publiés et en calcule
  certains quand ils manquent.
- **Masses estimées (limite importante) :** `pl_bmasse` n'est pas toujours une mesure. Selon la colonne de
  provenance `pl_bmassprov` : 2 498 masses mesurées (`Mass`), 3 035 masses **estimées à partir du rayon** par une
  relation masse-rayon (`M-R relationship`, 47 % des planètes), 925 masses minimales M·sin i (`Msini`) et 15
  `Msin(i)/sin(i)`. Toute statistique sur la masse doit le mentionner ; la corrélation masse-rayon est en partie
  circulaire pour les planètes estimées.
- **Biais de détection :** la méthode des transits (74 % des planètes) favorise les grosses planètes proches de leur
  étoile ; les distributions observées ne représentent donc pas la population réelle de planètes.
