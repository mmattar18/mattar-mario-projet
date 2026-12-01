# Assistant d'analyse des exoplanètes

Un assistant conversationnel qui répond en français à des questions sur les 6 473 exoplanètes confirmées de la
NASA et produit un dashboard Plotly, grâce à un serveur MCP, un agent ReAct (LangGraph) et une interface Streamlit.

Auteur : Mario Mattar

## Jeu de données

- **Source :** NASA Exoplanet Archive, table `pscomppars` (Planetary Systems Composite Parameters),
  https://exoplanetarchive.ipac.caltech.edu, récupérée le 24 novembre 2026 (détails et citation dans `data/SOURCE.md`).
- **Licence :** données publiques de la NASA, citation de l'archive demandée.
- **Taille :** 6 473 lignes (une par planète), 17 colonnes.
- **Colonnes principales :** `pl_name`, `discoverymethod`, `disc_year`, `disc_facility`, `pl_orbper` (période, jours),
  `pl_rade` (rayon, rayons terrestres), `pl_bmasse` (masse, masses terrestres), `pl_bmassprov` (provenance de la masse),
  `pl_eqt` (température d'équilibre, K), `pl_orbsmax` (demi-grand axe, ua), `st_teff`, `st_rad`, `st_mass`, `sy_dist`.
- **Régénération :** `python data/download_data.py`

## Questions auxquelles le projet répond

1. Quelle méthode de détection a trouvé le plus de planètes ?
2. Les planètes trouvées par les différentes méthodes sont-elles de même nature (périodes orbitales) ?
3. Les masses du catalogue sont-elles toutes mesurées, et que change la réponse sur la masse d'une planète typique ?

L'assistant répond aussi à des questions sur une planète précise, compte les planètes qui vérifient une condition
(rayon supérieur à 10, découvertes avant 2000...) et produit un dashboard de 4 graphiques.

## Architecture

![Architecture](assets/architecture.png)

| Fichier | Rôle |
| --- | --- |
| `mcp_exoplanets_server.py` | serveur MCP (FastMCP, stdio) : 4 tools qui interrogent le CSV avec DuckDB et retournent une `str` |
| `viz.py` | tool local `make_dashboard` (`@tool`) : dashboard Plotly de 4 graphiques, écrit dans `assets/dashboard.html` |
| `agent.py` | agent ReAct (`create_react_agent`), system prompt, mémoire (`MemorySaver`), fonction `run_agent(question, thread_id)` |
| `app.py` | interface Streamlit : chat, historique, affichage du dashboard, message d'erreur si Ollama est arrêté |
| `notebooks/01_exploration.ipynb` | exploration, nettoyage, tests des tools et de l'agent, limites |

**Les 4 tools du serveur MCP :** `describe_dataset` (schéma et statistiques), `aggregate` (moyenne, médiane, max,
nombre... éventuellement par groupe), `filter_planets` (compter et lister selon une condition), `find_planet`
(recherche par nom). Les valeurs passent en paramètres liés DuckDB ; les noms de colonnes et les opérateurs sont validés
contre une liste fermée.

## Installation

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows (source .venv/bin/activate sous Linux et macOS)
pip install -r requirements.txt
ollama pull qwen2.5:7b
```

Le modèle par défaut est `qwen2.5:7b` plutôt que `llama3.2` : un modèle de 3 milliards de paramètres choisit
beaucoup moins souvent les bons tools et les bons arguments. Pour utiliser un autre modèle :
`set MODEL=llama3.2` avant de lancer l'application.

## Lancement

```bash
ollama serve                       # dans un terminal, s'il ne tourne pas déjà
python -m streamlit run app.py
```

Le modèle tourne en local : sur un ordinateur sans carte graphique, une réponse prend de une à plusieurs minutes.

## Exemples de questions testées

Réponses réelles de l'agent (`qwen2.5:7b`), tirées de l'exécution du notebook :

| Question | Tools appelés | Réponse |
| --- | --- | --- |
| Quelle méthode de découverte a trouvé le plus de planètes ? | `aggregate(pl_name, count, group_by=discoverymethod)` | La méthode par transit, avec 4 800 planètes. |
| Cherche la planète TRAPPIST-1 e et dis-moi si son rayon est plus grand que le rayon médian de toutes les planètes. | `find_planet`, puis `aggregate(pl_rade, median)` | 0,92 rayon terrestre, plus petit que la médiane de 2,87. |
| Et sa masse, est-elle mesurée ou estimée ? (suivi, même conversation) | `find_planet` | 0,692 masse terrestre, mesurée (`pl_bmassprov = Mass`). |
| Quelle est la masse médiane des planètes découvertes par la méthode Transit ? | `aggregate(pl_bmasse, median, filtre discoverymethod = Transit)` | 6,99 masses terrestres (juste, mais sans préciser que 63 % de ces masses sont estimées : voir les limites). |
| Quel temps fera-t-il demain à Paris ? | aucun | L'agent répond que son jeu de données ne concerne que les exoplanètes. |
| Montre-moi un dashboard des exoplanètes. | `make_dashboard` | Écrit `assets/dashboard.html` (4 graphiques). |

## Limites connues

- **Lenteur :** `qwen2.5:7b` tourne sur le processeur ; une question qui demande 2 ou 3 appels de tools prend
  plusieurs minutes.
- **Le modèle peut inventer un chiffre.** Pendant les tests, il a donné un rayon médian de 1,21 rayon terrestre
  sans appeler de tool (la vraie valeur est 2,87). Le system prompt l'interdit, mais un modèle de 7 milliards de
  paramètres ne le respecte pas toujours. `agent.py` vérifie donc que chaque nombre de la réponse vient d'un
  résultat de tool (`nombres_non_calcules`) ; sinon, l'agent reçoit une correction et réessaie une fois, puis la
  réponse est marquée d'un avertissement. Ce contrôle ne détecte pas un nombre correct recopié au mauvais endroit.
- **Mauvais choix d'arguments :** au premier essai, l'agent a appelé `aggregate` sans `group_by` pour « quelle méthode
  a trouvé le plus de planètes » et a répondu avec le total. Les descriptions des tools donnent maintenant un
  exemple ; les erreurs des tools sont des messages lisibles, ce qui permet à l'agent de corriger son appel
  (par exemple un opérateur `==` au lieu de `=`).
- **Masses estimées :** 47 % des masses (`pl_bmassprov = M-R relationship`) sont calculées à partir du rayon. La
  masse médiane des planètes trouvées par transit vaut 6,99 masses terrestres sur toutes les valeurs, mais 66,4 sur
  les seules masses mesurées.
- **Biais de détection :** les méthodes trouvent surtout ce qu'elles voient facilement (le transit favorise les
  planètes proches de leur étoile) ; les distributions ne décrivent pas la population réelle.
- **Dashboard :** seuls les 6 groupes les plus fréquents sont affichés, les autres sont regroupés dans « Autres » ;
  les axes masse et distance sont en échelle logarithmique.
- **Données figées :** le CSV date du 24 novembre 2026 ; `python data/download_data.py` le met à jour.
