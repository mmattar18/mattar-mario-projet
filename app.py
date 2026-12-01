"""Interface Streamlit : chat avec l'agent, affichage du dashboard.

Lancer : python -m streamlit run app.py
"""
import asyncio
import os
import threading
import uuid
from pathlib import Path

import requests
import streamlit as st
import streamlit.components.v1 as components

from agent import MODEL, OLLAMA_URL, run_agent

DASHBOARD = os.path.join(os.path.dirname(__file__), "assets", "dashboard.html")

st.set_page_config(page_title="Assistant exoplanètes", layout="wide")
st.title("Assistant d'analyse des exoplanètes")
st.caption("Données : NASA Exoplanet Archive (6 473 planètes confirmées). Pose une question chiffrée ou "
           "demande un graphique.")


@st.cache_resource
def boucle_asyncio():
    """Une boucle asyncio unique, dans un thread : le client du modèle et les tools MCP la réutilisent
    à chaque question (asyncio.run en créerait une nouvelle, fermée ensuite, à chaque fois)."""
    boucle = asyncio.new_event_loop()
    threading.Thread(target=boucle.run_forever, daemon=True).start()
    return boucle


def poser(question: str, thread_id: str):
    return asyncio.run_coroutine_threadsafe(run_agent(question, thread_id), boucle_asyncio()).result()


def verifier_ollama() -> str | None:
    """Renvoie un message d'erreur si Ollama ou le modèle est indisponible, sinon None."""
    try:
        modeles = requests.get(OLLAMA_URL.replace("/v1", "") + "/api/tags", timeout=3).json()["models"]
    except Exception:  # noqa: BLE001
        return "Ollama ne répond pas. Lance `ollama serve` dans un terminal, puis recharge la page."
    if MODEL not in [m["name"] for m in modeles]:
        return f"Le modèle {MODEL} n'est pas installé. Lance `ollama pull {MODEL}`."
    return None


def nouvelle_conversation():
    st.session_state.thread_id = str(uuid.uuid4())     # une conversation = un thread_id (mémoire de l'agent)
    st.session_state.historique = []


if "thread_id" not in st.session_state:
    nouvelle_conversation()

with st.sidebar:
    st.write(f"Modèle : `{MODEL}`")
    if st.button("Nouvelle conversation"):
        nouvelle_conversation()
        st.rerun()
    st.markdown("**Exemples**\n- Quelle méthode a découvert le plus de planètes ?\n"
                "- Combien de planètes ont un rayon supérieur à 10 rayons terrestres ?\n"
                "- Et pour la méthode Radial Velocity ?\n"
                "- Montre-moi un dashboard des exoplanètes.")

erreur = verifier_ollama()
if erreur:
    st.error(erreur)
    st.stop()

for m in st.session_state.historique:
    with st.chat_message(m["role"]):
        st.write(m["texte"])
        if m.get("etapes"):
            with st.expander("Tools appelés"):
                for e in m["etapes"]:
                    if e["type"] == "appel":
                        st.code(f"{e['tool']}({e['args']})", language="python")
                    else:
                        st.text(e["contenu"][:800])
        if m.get("dashboard"):
            if hasattr(st, "iframe"):                 # Streamlit récent
                st.iframe(Path(DASHBOARD), height=900)    # fichier HTML produit par notre propre tool
            else:                                     # versions plus anciennes
                components.html(Path(DASHBOARD).read_text(encoding="utf-8"), height=900, scrolling=True)

question = st.chat_input("Ta question")
if question:
    st.session_state.historique.append({"role": "user", "texte": question})
    with st.spinner("L'agent réfléchit (le modèle tourne en local, cela peut prendre un moment)..."):
        try:
            reponse, etapes = poser(question, st.session_state.thread_id)
            dashboard = any(e["type"] == "resultat" and e["tool"] == "make_dashboard"
                            and not e["contenu"].startswith("Erreur") for e in etapes)
            st.session_state.historique.append({"role": "assistant", "texte": reponse, "etapes": etapes,
                                                "dashboard": dashboard})
        except Exception as e:  # noqa: BLE001  (Ollama arrêté en cours de route, serveur MCP en échec...)
            st.session_state.historique.append({
                "role": "assistant",
                "texte": f"Une erreur est survenue ({type(e).__name__}). Vérifie qu'Ollama tourne "
                         f"et que le serveur MCP démarre : `python mcp_exoplanets_server.py`."})
    st.rerun()
