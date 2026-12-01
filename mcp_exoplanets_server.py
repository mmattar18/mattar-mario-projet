"""Serveur MCP des exoplanètes (FastMCP, transport stdio).

Quatre tools, tous retournent une chaîne de caractères (pas de DataFrame) :
    describe_dataset, aggregate, filter_planets, find_planet

Lancer à la main pour voir une erreur de démarrage : python mcp_exoplanets_server.py
Ne jamais utiliser print() : stdout est le canal de communication du protocole MCP.
"""
import os

import duckdb
from mcp.server.fastmcp import FastMCP

CSV = os.path.join(os.path.dirname(__file__), "data", "exoplanets.csv")

mcp = FastMCP("exoplanets")

# Le CSV est chargé une seule fois, dans une base DuckDB en mémoire.
con = duckdb.connect()
con.execute("CREATE TABLE planets AS SELECT * FROM read_csv_auto(?)", [CSV])
COLONNES = {nom: type_ for nom, type_, *_ in con.execute("DESCRIBE planets").fetchall()}
NUMERIQUES = [c for c, t in COLONNES.items() if t in ("DOUBLE", "BIGINT", "INTEGER", "FLOAT")]

# Un nom de colonne ou un opérateur ne peut pas être un paramètre lié (?). On les valide donc contre une
# liste fermée, et on insère dans le SQL la valeur de NOTRE dictionnaire, jamais le texte reçu.
COLONNES_SQL = {c: f'"{c}"' for c in COLONNES}
AGREGATS = {"avg": "avg", "median": "median", "min": "min", "max": "max",
            "sum": "sum", "count": "count", "std": "stddev"}
OPERATEURS = {">": ">", ">=": ">=", "<": "<", "<=": "<=", "=": "=", "==": "=", "!=": "!="}   # == accepté comme =


def _fmt(v) -> str:
    if v is None:
        return "NA"
    return f"{v:.6g}" if isinstance(v, float) else str(v)


def _erreur_colonne(nom) -> str:
    return f"Erreur : la colonne {nom!r} n'existe pas. Colonnes disponibles : {', '.join(COLONNES)}."


def _condition(column: str, operator: str, value: str):
    """Valide une condition « colonne opérateur valeur ». Renvoie (morceau de SQL, valeur à lier avec ?).

    Lève ValueError avec un message lisible si la colonne, l'opérateur ou la valeur est invalide.
    """
    if column not in COLONNES:
        raise ValueError(_erreur_colonne(column))
    if operator not in OPERATEURS:
        raise ValueError(f"Erreur : opérateur {operator!r} inconnu. Possibles : {', '.join(OPERATEURS)}.")
    valeur = value
    if column in NUMERIQUES:
        try:
            valeur = float(value)
        except ValueError:
            raise ValueError(f"Erreur : {column!r} est numérique, {value!r} n'est pas un nombre.") from None
    return f"{COLONNES_SQL[column]} {OPERATEURS[operator]} ?", valeur


@mcp.tool()
def describe_dataset() -> str:
    """Décrit le jeu de données des exoplanètes confirmées (une ligne par planète).

    Retourne le nombre de lignes, puis pour chaque colonne : son type, son nombre de valeurs manquantes
    et soit son minimum, sa médiane et son maximum (colonne numérique), soit ses valeurs les plus
    fréquentes (colonne texte). À appeler en premier pour connaître les noms exacts des colonnes.
    """
    try:
        total = con.execute("SELECT count(*) FROM planets").fetchone()[0]
        lignes = [f"{total} planètes, {len(COLONNES)} colonnes."]
        for col, type_ in COLONNES.items():
            c = COLONNES_SQL[col]
            manquants = con.execute(f"SELECT count(*) - count({c}) FROM planets").fetchone()[0]
            if col in NUMERIQUES:
                mn, med, mx = con.execute(f"SELECT min({c}), median({c}), max({c}) FROM planets").fetchone()
                detail = f"min={_fmt(mn)}, médiane={_fmt(med)}, max={_fmt(mx)}"
            else:
                top = con.execute(f"SELECT {c}, count(*) n FROM planets GROUP BY 1 ORDER BY n DESC LIMIT 3").fetchall()
                detail = "plus fréquents : " + ", ".join(f"{v} ({n})" for v, n in top)
            lignes.append(f"- {col} ({type_}), {manquants} manquants, {detail}")
        return "\n".join(lignes)
    except Exception as e:  # noqa: BLE001
        return f"Erreur : {type(e).__name__}: {e}"


@mcp.tool()
def aggregate(column: str, operation: str = "avg", group_by: str = "", limit: int = 10,
              filter_column: str = "", filter_operator: str = "=", filter_value: str = "") -> str:
    """Calcule une statistique sur une colonne, éventuellement par groupe et/ou sur un sous-ensemble de
    planètes. À utiliser pour toute question chiffrée (moyenne, médiane, maximum, nombre...).

    - column : nom exact de la colonne (ex. pl_rade). Numérique, sauf pour operation=count.
      Pour compter des planètes, utiliser column=pl_name et operation=count.
    - operation : avg, median, min, max, sum, count ou std.
    - group_by : nom exact d'une colonne pour calculer par groupe (ex. discoverymethod), sinon vide.
      OBLIGATOIRE pour « quel groupe a le plus / le moins de... » ou pour comparer des groupes : sans
      group_by, le résultat est une seule valeur pour tout le jeu. Exemple : « quelle méthode a découvert
      le plus de planètes » = column=pl_name, operation=count, group_by=discoverymethod.
    - limit : nombre maximal de groupes renvoyés (1 à 50), triés par valeur décroissante.
    - filter_column, filter_operator, filter_value : pour calculer sur un sous-ensemble de planètes (les
      trois ensemble). Opérateurs : >, >=, <, <=, = ou !=. À utiliser pour « les planètes découvertes par
      transit », « les planètes de plus de 10 rayons terrestres »... Exemple : masse médiane des planètes
      trouvées par transit : column="pl_bmasse", operation="median", filter_column="discoverymethod",
      filter_operator="=", filter_value="Transit". Ne cherche pas un groupe dans une liste tronquée : filtre.
    Retourne un texte. Les valeurs manquantes sont ignorées ; n est le nombre de lignes utilisées.
    """
    try:
        if column not in COLONNES:
            return _erreur_colonne(column)
        if operation not in AGREGATS:
            return f"Erreur : opération {operation!r} inconnue. Possibles : {', '.join(AGREGATS)}."
        if operation != "count" and column not in NUMERIQUES:
            return f"Erreur : {column!r} n'est pas numérique, impossible de calculer {operation!r}."
        if group_by and group_by not in COLONNES:
            return _erreur_colonne(group_by)
        c, op = COLONNES_SQL[column], AGREGATS[operation]
        limit = max(1, min(int(limit), 50))
        conditions, parametres, note = [], [], ""
        if filter_column or filter_value:
            sql_filtre, valeur = _condition(filter_column, filter_operator, filter_value)
            conditions.append(sql_filtre)
            parametres.append(valeur)
            note = f" [filtre : {filter_column} {filter_operator} {filter_value}]"
        if not group_by:
            where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
            valeur, n = con.execute(f"SELECT {op}({c}), count({c}) FROM planets {where}", parametres).fetchone()
            return f"{operation}({column}) = {_fmt(valeur)} (n = {n}){note}"
        g = COLONNES_SQL[group_by]
        where = "WHERE " + " AND ".join([f"{g} IS NOT NULL"] + conditions)
        lignes = con.execute(
            f"SELECT {g}, {op}({c}) AS valeur, count({c}) AS n FROM planets {where} "
            f"GROUP BY {g} ORDER BY valeur DESC NULLS LAST LIMIT ?", parametres + [limit]).fetchall()
        corps = "\n".join(f"{k} : {_fmt(v)} (n = {n})" for k, v, n in lignes)
        return f"{operation}({column}) par {group_by}{note} :\n{corps}"
    except ValueError as e:     # condition invalide : le message est déjà lisible
        return str(e)
    except Exception as e:  # noqa: BLE001
        return f"Erreur : {type(e).__name__}: {e}"


@mcp.tool()
def filter_planets(column: str, operator: str, value: str, limit: int = 10) -> str:
    """Compte et liste les planètes qui vérifient une condition sur une colonne.

    - column : nom exact de la colonne (ex. pl_rade, disc_year, discoverymethod).
    - operator : >, >=, <, <=, = ou !=.
    - value : la valeur de comparaison (un nombre pour une colonne numérique, du texte sinon).
    - limit : nombre maximal de planètes listées (1 à 20).
    Retourne le nombre total de planètes qui vérifient la condition, puis les premières
    (nom, méthode de découverte, année, valeur de la colonne), triées par valeur décroissante.
    """
    try:
        condition, valeur = _condition(column, operator, value)
        c = COLONNES_SQL[column]
        limit = max(1, min(int(limit), 20))
        total = con.execute(f"SELECT count(*) FROM planets WHERE {condition}", [valeur]).fetchone()[0]
        lignes = con.execute(
            f"SELECT pl_name, discoverymethod, disc_year, {c} FROM planets WHERE {condition} "
            f"ORDER BY {c} DESC NULLS LAST LIMIT ?", [valeur, limit]).fetchall()
        corps = "\n".join(f"{nom} | {meth} | {an} | {column}={_fmt(v)}" for nom, meth, an, v in lignes)
        return f"{total} planètes vérifient {column} {operator} {value}.\n{corps}"
    except ValueError as e:     # condition invalide : le message est déjà lisible
        return str(e)
    except Exception as e:  # noqa: BLE001
        return f"Erreur : {type(e).__name__}: {e}"


@mcp.tool()
def find_planet(name: str) -> str:
    """Cherche une planète par son nom (recherche partielle, sans tenir compte des majuscules).

    - name : une partie du nom, ex. 'Kepler-22' ou 'TRAPPIST'.
    Retourne jusqu'à 5 planètes avec toutes leurs colonnes, ou un message si aucune ne correspond.
    """
    try:
        if not name.strip():
            return "Erreur : le nom recherché est vide."
        cur = con.execute("SELECT * FROM planets WHERE lower(pl_name) LIKE lower(?) LIMIT 5", [f"%{name.strip()}%"])
        noms = [d[0] for d in cur.description]
        lignes = cur.fetchall()
        if not lignes:
            return f"Aucune planète dont le nom contient {name!r}."
        return "\n\n".join("\n".join(f"{n} = {_fmt(v)}" for n, v in zip(noms, ligne)) for ligne in lignes)
    except Exception as e:  # noqa: BLE001
        return f"Erreur : {type(e).__name__}: {e}"


if __name__ == "__main__":
    mcp.run()
