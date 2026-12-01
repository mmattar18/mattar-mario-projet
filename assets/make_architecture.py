"""Génère assets/architecture.png (schéma d'architecture). Usage : python assets/make_architecture.py"""
import os

from PIL import Image, ImageDraw, ImageFont

W, H = 1500, 820
img = Image.new("RGB", (W, H), "white")
d = ImageDraw.Draw(img)


def police(taille, gras=False):
    for nom in ("arialbd.ttf" if gras else "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(nom, taille)
        except OSError:
            pass
    return ImageFont.load_default()


def boite(x, y, w, h, titre, detail="", couleur="#dbeafe"):
    d.rounded_rectangle([x, y, x + w, y + h], 14, fill=couleur, outline="#334155", width=2)
    d.text((x + w / 2, y + 26), titre, font=police(22, True), fill="#0f172a", anchor="mm")
    for i, ligne in enumerate(detail.split("\n")):
        d.text((x + w / 2, y + 58 + i * 22), ligne, font=police(17), fill="#334155", anchor="mm")


def fleche(x1, y1, x2, y2, texte="", decale=(0, -14)):
    d.line([x1, y1, x2, y2], fill="#475569", width=3)
    dx, dy = x2 - x1, y2 - y1
    n = (dx * dx + dy * dy) ** 0.5 or 1
    ux, uy = dx / n, dy / n
    d.polygon([(x2, y2), (x2 - 14 * ux - 7 * uy, y2 - 14 * uy + 7 * ux), (x2 - 14 * ux + 7 * uy, y2 - 14 * uy - 7 * ux)],
              fill="#475569")
    if texte:
        d.text(((x1 + x2) / 2 + decale[0], (y1 + y2) / 2 + decale[1]), texte, font=police(16), fill="#475569", anchor="mm")


d.text((W / 2, 36), "Architecture : assistant d'analyse des exoplanètes", font=police(30, True), fill="#0f172a", anchor="mm")

boite(40, 300, 220, 120, "Utilisateur", "pose une question\nen langage naturel", "#fef9c3")
boite(340, 300, 260, 120, "app.py (Streamlit)", "chat, historique,\naffichage du dashboard", "#dcfce7")
boite(700, 270, 300, 180, "agent.py", "agent ReAct (create_react_agent)\nsystem prompt\nMemorySaver (thread_id)", "#e0e7ff")
boite(1120, 90, 320, 120, "LLM : Ollama", "qwen2.5:7b\nhttp://localhost:11434/v1", "#fce7f3")
boite(700, 560, 300, 130, "viz.py : make_dashboard", "tool local (@tool)\nPlotly, 4 graphiques", "#ffedd5")
boite(1120, 330, 340, 190, "mcp_exoplanets_server.py", "serveur MCP (FastMCP)\ndescribe_dataset, aggregate\nfilter_planets, find_planet", "#dbeafe")
boite(1120, 600, 340, 110, "DuckDB + data/exoplanets.csv", "6 473 planètes, requêtes à\nparamètres liés", "#f1f5f9")
boite(340, 600, 260, 90, "assets/dashboard.html", "fichier produit", "#f1f5f9")

fleche(260, 360, 340, 360, "question")
fleche(600, 340, 700, 340)
fleche(700, 400, 600, 400, "réponse")
fleche(900, 270, 1120, 160, "raisonne, choisit\nles tools", (-20, -26))
fleche(1000, 380, 1120, 400, "MCP / stdio", (0, -16))
fleche(1290, 520, 1290, 600, "SQL", (24, 0))
fleche(850, 450, 850, 560, "appel direct", (50, 0))
fleche(700, 625, 600, 645, "écrit", (0, -14))
fleche(470, 600, 470, 420, "affiche", (-34, 0))

d.text((W / 2, H - 30), "Le serveur MCP tourne dans un autre processus ; le tool make_dashboard tourne dans le processus de l'agent.",
       font=police(17), fill="#475569", anchor="mm")
img.save(os.path.join(os.path.dirname(__file__), "architecture.png"))
print("architecture.png écrit")
