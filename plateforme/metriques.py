"""Calcul des métriques de performance à partir d'une liste de durées (ms)."""
import statistics


def percentile(valeurs, p):
    """Percentile par interpolation linéaire (même méthode que numpy par défaut)."""
    if not valeurs:
        return None
    v = sorted(valeurs)
    if len(v) == 1:
        return v[0]
    rang = (len(v) - 1) * p / 100
    bas = int(rang)
    haut = min(bas + 1, len(v) - 1)
    return v[bas] + (v[haut] - v[bas]) * (rang - bas)


def resumer(durees_ms, duree_totale_s=None):
    if not durees_ms:
        return {"n": 0}
    res = {
        "n": len(durees_ms),
        "moyenne_ms": round(statistics.mean(durees_ms), 2),
        "mediane_ms": round(statistics.median(durees_ms), 2),
        "p95_ms": round(percentile(durees_ms, 95), 2),
        "min_ms": round(min(durees_ms), 2),
        "max_ms": round(max(durees_ms), 2),
    }
    if duree_totale_s:
        res["debit_rps"] = round(len(durees_ms) / duree_totale_s, 2)
    return res
