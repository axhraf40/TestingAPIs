"""Génération des rapports de campagne (JSON, CSV et HTML autonome)."""
import csv
import html
import io


def vers_csv(resultats):
    sortie = io.StringIO()
    w = csv.writer(sortie, delimiter=";")
    w.writerow(["scenario", "type", "categorie", "methode", "chemin", "succes",
                "code_http", "duree_ms", "echecs"])
    for r in resultats:
        w.writerow([r["scenario"], r["type"], r["categorie"], r["methode"], r["chemin"],
                    "oui" if r["succes"] else "non", r.get("code_http") or "",
                    r.get("duree_ms") or "", " | ".join(r.get("echecs", []))])
    return sortie.getvalue()


def par_endpoint(resultats):
    agg = {}
    for r in resultats:
        cle = f"{r['methode']} {r['chemin']}"
        a = agg.setdefault(cle, {"endpoint": cle, "total": 0, "succes": 0, "durees": []})
        a["total"] += 1
        a["succes"] += int(r["succes"])
        if r.get("duree_ms") is not None:
            a["durees"].append(r["duree_ms"])
    for a in agg.values():
        d = a.pop("durees")
        a["duree_moyenne_ms"] = round(sum(d) / len(d), 2) if d else None
    return list(agg.values())


def vers_html(campagne, resultats):
    e = html.escape
    resume = campagne.get("resume") or {}
    lignes = "".join(
        f"<tr class='{'ok' if r['succes'] else 'ko'}'><td>{e(r['scenario'])}</td><td>{e(r['type'])}</td>"
        f"<td>{e(r['categorie'])}</td><td>{e(r['methode'])} {e(r['chemin'])}</td>"
        f"<td>{'Succès' if r['succes'] else 'Échec'}</td><td>{r.get('code_http') or '-'}</td>"
        f"<td>{r.get('duree_ms') or '-'}</td><td>{e(' | '.join(r.get('echecs', [])))}</td></tr>"
        for r in resultats)
    endpoints = "".join(
        f"<tr><td>{e(a['endpoint'])}</td><td>{a['succes']}/{a['total']}</td>"
        f"<td>{a['duree_moyenne_ms'] or '-'}</td></tr>" for a in par_endpoint(resultats))
    return f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<title>Rapport de campagne {campagne['id']}</title>
<style>body{{font-family:Arial,sans-serif;margin:32px;color:#1f2d3d}}h1{{color:#1F3864}}
table{{border-collapse:collapse;width:100%;margin:12px 0}}th,td{{border:1px solid #8c8c8c;padding:5px 8px;font-size:13px;text-align:left}}
th{{background:#DCE4EE}}tr.ko td{{background:#fbe9e7}}.kpi{{display:inline-block;margin-right:28px}}</style></head><body>
<h1>Rapport de campagne n° {campagne['id']}</h1>
<p>API : {e(str(campagne.get('api_nom', '')))} — version {e(campagne['version_api'])} — suite {campagne['suite_id']}<br>
Lancée par {e(campagne['lance_par'])} le {e(str(campagne.get('debut')))} ; statut : {e(campagne['statut'])}</p>
<p><span class="kpi"><b>{resume.get('succes', 0)}/{resume.get('total', 0)}</b> scénarios réussis</span>
<span class="kpi">Taux de réussite IA : <b>{resume.get('taux_reussite_ia', '-')}</b></span>
<span class="kpi">Latence p95 : <b>{resume.get('latence_p95_ms', '-')} ms</b></span></p>
<h2>Par endpoint</h2><table><tr><th>Endpoint</th><th>Succès</th><th>Durée moyenne (ms)</th></tr>{endpoints}</table>
<h2>Par scénario</h2><table><tr><th>Scénario</th><th>Type</th><th>Catégorie</th><th>Endpoint</th><th>Résultat</th>
<th>Code</th><th>Durée (ms)</th><th>Échecs</th></tr>{lignes}</table></body></html>"""
