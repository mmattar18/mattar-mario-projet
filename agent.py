"""Agent ReAct : choisit et enchaîne les tools du serveur MCP et le tool local make_dashboard.

    run_agent(question, thread_id) -> (reponse, etapes)

Utilisé par le notebook et par l'application Streamlit. Test rapide : python agent.py "ta question"
"""
import asyncio
import os
import re
import sys
import warnings

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.errors import GraphRecursionError

warnings.filterwarnings("ignore", category=DeprecationWarning)
from langgraph.prebuilt import create_react_agent  # noqa: E402

from viz import make_dashboard  # noqa: E402

# Dans Jupyter, sys.stderr n'a pas de descripteur de fichier (fileno) : le sous-processus du serveur MCP ne
# peut pas l'utiliser et le client plante avec « UnsupportedOperation: fileno ». La bibliothèque MCP fixe
# sa valeur par défaut (sys.stderr) à l'import ; on la remplace donc par la vraie sortie d'erreur du processus.
try:
    sys.stderr.fileno()
except Exception:  # noqa: BLE001
    import mcp.client.stdio as _mcp_stdio
    _mcp_stdio.stdio_client.__wrapped__.__defaults__ = (sys.__stderr__,)

BASE = os.path.dirname(__file__)
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/v1")
# qwen2.5:7b plutôt que llama3.2 (3B) : il appelle les tools avec les bons arguments beaucoup plus souvent.
MODEL = os.getenv("MODEL", "qwen2.5:7b")

SYSTEM_PROMPT = """Tu es un assistant d'analyse des exoplanètes confirmées de la NASA (une ligne par planète).
Tu ne réponds qu'à partir des résultats de tes outils.

Ordre d'appel des outils :
1. Si tu ne connais pas les noms exacts des colonnes, appelle d'abord describe_dataset.
2. Pour obtenir un chiffre : aggregate (moyenne, médiane, maximum, nombre... éventuellement par groupe) ou
   filter_planets (compter ou lister les planètes qui vérifient une condition). Pour une planète précise : find_planet.
3. Pour un graphique, un dashboard ou une visualisation : appelle make_dashboard, puis indique le fichier
   produit et ce qu'il montre.

Règles :
- N'invente jamais un chiffre : chaque nombre de ta réponse vient d'un outil appelé dans cette conversation,
  même si tu crois le connaître.
- Pour une statistique sur un sous-ensemble (« les planètes découvertes par transit », « celles de plus de
  10 rayons terrestres »), utilise les arguments filter_* de aggregate. Pour comparer une planète à
  l'ensemble des planètes, appelle aggregate (sans filtre) pour obtenir la valeur de référence : ne la
  devine jamais.
- Vérifie que le résultat de l'outil répond vraiment à la question avant de répondre : pour « quel groupe a
  le plus de... » ou une comparaison, le résultat doit être une liste par groupe (appelle aggregate avec
  group_by). N'écris dans ta réponse que ce que le résultat de l'outil contient.
- Masses : environ la moitié des valeurs de pl_bmasse sont estimées à partir du rayon, pas mesurées (colonne
  pl_bmassprov : « Mass » = mesurée, « M-R relationship » = estimée). Quand ta réponse porte sur des masses,
  précise-le, ou calcule sur les masses mesurées avec filter_planets / aggregate en regroupant par pl_bmassprov.
- Si find_planet renvoie plusieurs planètes pour un nom incomplet et que la question ne dit pas laquelle
  choisir, ne choisis pas à la place de l'utilisateur : liste leurs noms et demande-lui laquelle il veut.
  Si le résultat contient 5 planètes, il peut en exister d'autres : dis-le.
- Si un outil renvoie une erreur, corrige ton appel (nom de colonne, opération) et réessaie.
- Si la question dépasse le jeu de données (prévision, autre sujet), dis-le sans inventer.
- Pour une question de suivi (« et pour... ? »), appuie-toi sur la conversation précédente.
- Réponds en français, en quelques phrases, avec les unités : rayons terrestres, masses terrestres,
  jours, ua, K, parsecs."""

# Le serveur est lancé avec le même Python que l'agent (sys.executable) et un chemin absolu.
client = MultiServerMCPClient({
    "exoplanets": {"command": sys.executable, "args": [os.path.join(BASE, "mcp_exoplanets_server.py")],
                   "transport": "stdio"},
})
memoire = MemorySaver()   # garde la conversation de chaque thread_id : permet les questions de suivi
_agent = None


def _texte(contenu) -> str:
    """Texte d'un résultat de tool (le client MCP renvoie une liste de blocs {type, text})."""
    if isinstance(contenu, list):
        return "\n".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in contenu)
    return str(contenu)


def _nombres(texte: str) -> list[float]:
    texte = re.sub(r"(?<=\d)[\s  ](?=\d{3}\b)", "", texte)   # « 6 473 » devient « 6473 »
    return [float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", texte)]


def nombres_non_calcules(reponse: str, messages: list) -> list[float]:
    """Nombres de la réponse qui ne figurent ni dans un résultat de tool ni dans une question de l'utilisateur.

    Garde-fou de la règle « aucun chiffre sans calcul » : un petit modèle peut ignorer le system prompt.
    Tolérance de 1 % pour les arrondis ; les petits entiers (10 ou moins) sont ignorés.
    """
    sources = []
    for m in messages:
        if isinstance(m, HumanMessage) and m.additional_kwargs.get("correction"):
            continue        # le message de correction cite justement les nombres douteux : pas une source
        if isinstance(m, (ToolMessage, HumanMessage)):
            sources += _nombres(_texte(m.content))
    return [n for n in _nombres(reponse)
            if not (n.is_integer() and n <= 10) and not any(abs(n - s) <= 0.01 * abs(s) for s in sources)]


async def get_agent():
    """Crée l'agent une seule fois : tools MCP + tool local, modèle servi par Ollama."""
    global _agent
    if _agent is None:
        outils_mcp = await client.get_tools()
        llm = ChatOpenAI(base_url=OLLAMA_URL, api_key="ollama", model=MODEL, temperature=0,
                         timeout=300, max_tokens=800)
        _agent = create_react_agent(llm, outils_mcp + [make_dashboard], prompt=SYSTEM_PROMPT,
                                    checkpointer=memoire)
    return _agent


async def run_agent(question: str, thread_id: str = "defaut", reessais: int = 1, _correction: bool = False):
    """Pose une question à l'agent. Renvoie (réponse, étapes).

    étapes : liste de dicts {"type": "appel", "tool", "args"} ou {"type": "resultat", "tool", "contenu"}
    pour les tools appelés pendant CE tour (pas ceux des tours précédents).
    Si la réponse contient des nombres qui ne viennent d'aucun tool, l'agent reçoit une correction et
    réessaie (`reessais` fois au maximum) ; s'il persiste, la réponse est marquée d'un avertissement.
    """
    agent = await get_agent()
    try:
        res = await agent.ainvoke({"messages": [HumanMessage(content=question,
                                                             additional_kwargs={"correction": _correction})]},
                                  {"configurable": {"thread_id": thread_id}, "recursion_limit": 15})
    except GraphRecursionError:
        return "Je n'ai pas réussi à répondre en un nombre raisonnable d'étapes. Reformule la question.", []
    messages = res["messages"]
    debut = max(i for i, m in enumerate(messages) if isinstance(m, HumanMessage))
    etapes = []
    for m in messages[debut + 1:]:
        if isinstance(m, AIMessage):
            etapes += [{"type": "appel", "tool": c["name"], "args": c["args"]} for c in m.tool_calls]
        elif isinstance(m, ToolMessage):
            etapes.append({"type": "resultat", "tool": m.name, "contenu": _texte(m.content)})
    reponse = messages[-1].content
    inconnus = nombres_non_calcules(reponse, messages)
    if inconnus and reessais > 0:
        liste = ", ".join(f"{n:g}" for n in inconnus)
        correction = (f"Ta réponse contient des nombres qui ne viennent d'aucun outil : {liste}. Ils peuvent être "
                      "faux. Appelle l'outil adapté pour obtenir chaque valeur manquante, puis réponds de nouveau "
                      "à ma question précédente en n'utilisant que les résultats des outils.")
        reponse, etapes_suite = await run_agent(correction, thread_id, reessais - 1, _correction=True)
        return reponse, etapes + etapes_suite
    if inconnus:
        reponse += ("\n\n⚠ Attention : ces nombres ne viennent d'aucun outil et peuvent être faux : "
                    + ", ".join(f"{n:g}" for n in inconnus))
    return reponse, etapes


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "Quelle méthode a découvert le plus de planètes ?"
    reponse, etapes = asyncio.run(run_agent(q))
    for e in etapes:
        print(e)
    print("\nRéponse :", reponse)
