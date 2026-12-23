"""Interface Streamlit de la plateforme de tests.

Lancement : streamlit run dashboard/app.py
Variables : PLATEFORME_URL (défaut http://127.0.0.1:8000) et PLATEFORME_CLE_UI (clé du rôle utilisé).
"""
import json
import os
import time

import pandas as pd
import requests
import streamlit as st

URL = os.getenv("PLATEFORME_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="Plateforme de tests d'APIs IA", layout="wide")
st.sidebar.title("Plateforme de tests")
cle = st.sidebar.text_input("Clé d'accès (X-API-Key)", value=os.getenv("PLATEFORME_CLE_UI", ""), type="password")
page = st.sidebar.radio("Vue", ["Tableau de bord", "Configuration", "Lancer une campagne",
                                "Détail d'une campagne", "Historique des versions"])


def api(methode, chemin, **kw):
    try:
        r = requests.request(methode, URL + chemin, headers={"X-API-Key": cle}, timeout=30, **kw)
    except requests.exceptions.ConnectionError:
        st.error(f"Plateforme injoignable à {URL}.")
        st.stop()
    if r.status_code >= 400:
        try:
            st.error(f"Erreur {r.status_code} : {r.json().get('erreur')} {r.json().get('details', '')}")
        except ValueError:
            st.error(f"Erreur {r.status_code}")
        return None
    return r


if page == "Tableau de bord":
    st.header("Campagnes de test")
    r = api("GET", "/api/v1/campagnes")
    if r:
        campagnes = r.json()
        if not campagnes:
            st.info("Aucune campagne. Lancez-en une depuis la vue « Lancer une campagne ».")
        else:
            lignes = []
            for c in campagnes:
                res = c.get("resume") or {}
                lignes.append({"Campagne": c["id"], "API": c["api_nom"], "Version": c["version_api"],
                               "Statut": c["statut"], "Réussis": f"{res.get('succes', '-')}/{res.get('total', '-')}",
                               "Taux de succès": res.get("taux_succes"), "Réussite IA": res.get("taux_reussite_ia"),
                               "p95 (ms)": res.get("latence_p95_ms"), "Décision": c.get("decision") or "",
                               "Lancée par": c["lance_par"], "Début": c.get("debut")})
            df = pd.DataFrame(lignes)
            derniere = campagnes[0].get("resume") or {}
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Campagnes", len(campagnes))
            k2.metric("Dernier taux de succès", f"{derniere.get('taux_succes', 0):.0%}" if derniere.get("taux_succes") is not None else "-")
            k3.metric("Dernière réussite IA", f"{derniere.get('taux_reussite_ia', 0):.0%}" if derniere.get("taux_reussite_ia") is not None else "-")
            k4.metric("Dernier p95", f"{derniere.get('latence_p95_ms', '-')} ms")
            st.dataframe(df, use_container_width=True, hide_index=True)

elif page == "Configuration":
    st.header("Enregistrer une API")
    with st.form("api"):
        modele = json.dumps({"nom": "API sentiment", "url_base": "http://127.0.0.1:8001", "environnement": "test",
                             "version": "1.0", "endpoints": [{"chemin": "/api/v1/predire", "methodes": ["POST"]}]},
                            ensure_ascii=False, indent=2)
        texte = st.text_area("Définition JSON de l'API", value=modele, height=220)
        if st.form_submit_button("Enregistrer"):
            try:
                r = api("POST", "/api/v1/endpoints", json=json.loads(texte))
                if r:
                    st.success(f"API enregistrée avec l'id {r.json()['id']}.")
            except json.JSONDecodeError as e:
                st.error(f"JSON invalide : {e}")
    st.header("Créer une suite de scénarios")
    with st.form("suite"):
        nom = st.text_input("Nom de la suite", "Suite de non-régression")
        api_id = st.number_input("Id de l'API", min_value=1, value=1)
        exemple = [{"nom": "Prédiction nominale", "type": "fonctionnel", "categorie": "valide", "methode": "POST",
                    "chemin": "/api/v1/predire", "entetes": {"X-API-Key": "{{secret:CIBLE_API_KEY}}"},
                    "corps": {"texte": "Produit parfait"}, "attendu": {"code": 200, "champs": ["classe", "score"]}}]
        scenarios = st.text_area("Scénarios (liste JSON)", json.dumps(exemple, ensure_ascii=False, indent=2), height=260)
        st.caption("Les clés d'API s'écrivent {{secret:NOM}} : la valeur est lue côté serveur dans l'environnement.")
        if st.form_submit_button("Créer la suite"):
            try:
                r = api("POST", "/api/v1/suites", json={"nom": nom, "api_id": int(api_id), "scenarios": json.loads(scenarios)})
                if r:
                    st.success(f"Suite créée avec l'id {r.json()['id']} ({r.json()['nb_scenarios']} scénarios).")
            except json.JSONDecodeError as e:
                st.error(f"JSON invalide : {e}")
    r = api("GET", "/api/v1/endpoints")
    if r:
        st.subheader("Catalogue")
        st.dataframe(pd.DataFrame([{"id": a["id"], "nom": a["nom"], "url": a["url_base"], "version": a["version"],
                                    "endpoints": ", ".join(f"{'/'.join(e['methodes'])} {e['chemin']}" for e in a["endpoints"])}
                                   for a in r.json()]), hide_index=True, use_container_width=True)

elif page == "Lancer une campagne":
    st.header("Lancer une campagne")
    suites = api("GET", "/api/v1/suites")
    apis = api("GET", "/api/v1/endpoints")
    if suites and apis and suites.json():
        choix_suite = st.selectbox("Suite", suites.json(), format_func=lambda s: f"{s['id']} - {s['nom']}")
        choix_api = st.selectbox("API cible", apis.json(), format_func=lambda a: f"{a['id']} - {a['nom']} {a['version']} ({a['url_base']})")
        if st.button("Lancer"):
            r = api("POST", f"/api/v1/suites/{choix_suite['id']}/executer", json={"api_id": choix_api["id"]})
            if r:
                cid = r.json()["campagne_id"]
                barre = st.progress(0.0, text="Campagne en attente")
                while True:
                    c = api("GET", f"/api/v1/campagnes/{cid}").json()
                    if c.get("progression"):
                        i, n = map(int, c["progression"].split("/"))
                        barre.progress(i / n, text=f"Scénario {i}/{n}")
                    if c["statut"] in ("terminee", "erreur"):
                        break
                    time.sleep(1)
                st.success(f"Campagne {cid} : {c['statut']} - {c['resume']}")

elif page == "Détail d'une campagne":
    st.header("Détail d'une campagne")
    cid = st.number_input("Id de la campagne", min_value=1, value=1)
    r = api("GET", f"/api/v1/rapports/{int(cid)}")
    if r:
        rep = r.json()
        res = pd.DataFrame(rep["resultats"])
        st.subheader("Résultats par endpoint")
        st.dataframe(pd.DataFrame(rep["par_endpoint"]), hide_index=True, use_container_width=True)
        echecs = res[~res["succes"]]
        st.subheader(f"Échecs ({len(echecs)})")
        for _, e in echecs.iterrows():
            with st.expander(f"✗ {e['scenario']} ({e['type']}, {e['categorie']})"):
                for m in e["echecs"]:
                    st.write("- " + m)
        st.subheader("Tous les scénarios")
        st.dataframe(res[["scenario", "type", "categorie", "succes", "code_http", "duree_ms"]],
                     hide_index=True, use_container_width=True)
        for _, ligne in res.iterrows():
            if ligne["type"] == "performance" and isinstance(ligne.get("durees_ms"), list):
                st.subheader("Latence par requête (scénario de performance)")
                st.line_chart(pd.DataFrame({"latence (ms)": ligne["durees_ms"]}))
                st.json(ligne["metriques"])
            if ligne["type"] == "ia" and isinstance(ligne.get("details_ia"), list):
                st.subheader("Jeu d'essai IA")
                st.dataframe(pd.DataFrame(ligne["details_ia"]), hide_index=True, use_container_width=True)
        c1, c2, c3 = st.columns(3)
        c1.download_button("Exporter en JSON", json.dumps(rep, ensure_ascii=False, indent=2), f"rapport_{cid}.json")
        csv_r = api("GET", f"/api/v1/rapports/{int(cid)}", params={"format": "csv"})
        html_r = api("GET", f"/api/v1/rapports/{int(cid)}", params={"format": "html"})
        if csv_r:
            c2.download_button("Exporter en CSV", csv_r.text, f"rapport_{cid}.csv")
        if html_r:
            c3.download_button("Exporter en HTML", html_r.text, f"rapport_{cid}.html")

elif page == "Historique des versions":
    st.header("Comparer les campagnes")
    r = api("GET", "/api/v1/historique")
    if r:
        h = r.json()
        if h["campagnes"]:
            df = pd.DataFrame([{"campagne": c["id"], "version": c["version_api"], **(c["resume"] or {})}
                               for c in h["campagnes"]]).drop(columns=["par_type"], errors="ignore")
            st.dataframe(df, hide_index=True, use_container_width=True)
            cols = [c for c in ("taux_succes", "taux_reussite_ia") if c in df]
            if cols:
                st.bar_chart(df.set_index("campagne")[cols])
            if "latence_p95_ms" in df:
                st.bar_chart(df.set_index("campagne")[["latence_moyenne_ms", "latence_p95_ms"]])
        if h["comparaison"]:
            st.subheader(f"Campagne {h['comparaison']['nouvelle']} comparée à {h['comparaison']['reference']}")
            st.table(pd.DataFrame(h["comparaison"]["ecarts"]).T)
            if h["comparaison"]["regressions"]:
                st.error("Régressions : " + ", ".join(h["comparaison"]["regressions"]))
            else:
                st.success("Aucune régression.")
        st.subheader("Validation par le responsable qualité")
        cid = st.number_input("Campagne à valider", min_value=1, value=1, key="val")
        decision = st.radio("Décision", ["acceptee", "refusee"], horizontal=True)
        commentaire = st.text_input("Commentaire")
        if st.button("Enregistrer la décision"):
            r = api("POST", f"/api/v1/campagnes/{int(cid)}/valider", json={"decision": decision, "commentaire": commentaire})
            if r:
                st.success(f"Décision enregistrée : {r.json()}")
