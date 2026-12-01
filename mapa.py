#!/usr/bin/env python3
"""Mapa de liquidaciones del dia, a partir del indice de la calificadora.

Por cada moneda con posiciones en el universo calificado:
  - nocional largo y corto total, y el neto (quien domina el mercado)
  - cuanto nocional se liquidaria si el precio se moviera X% (de -30% a +30%,
    en escalones de 2.5%): las liquidaciones de largos quedan abajo del precio,
    las de cortos arriba. Es donde el precio "tiene combustible".

Solo usa posiciones con precio de liquidacion reportado por Hyperliquid. Las
cuentas de portfolio margin no lo reportan; se cuentan aparte en `sin_liq`.

No cambia ninguna calificacion. Uso:
    python3 mapa.py                  # indice de hoy
    python3 mapa.py indice_20261201.json
"""
import json, sys, urllib.request
from collections import defaultdict
from datetime import datetime, timezone

API = "https://api.hyperliquid.xyz/info"
PASO = 0.025
RANGO = 0.30


def precios():
    req = urllib.request.Request(API, data=json.dumps({"type": "allMids"}).encode(),
                                 headers={"Content-Type": "application/json"})
    return {k: float(v) for k, v in json.load(urllib.request.urlopen(req, timeout=20)).items()}


def tramo(d):
    """Distancia relativa al precio -> etiqueta del escalon, p.ej. -0.05."""
    k = round(d / PASO) * PASO
    return f"{k:+.3f}"


def construir(indice):
    px = precios()
    monedas = defaultdict(lambda: {"largo": 0.0, "corto": 0.0, "cuentas": 0, "sin_liq": 0.0,
                                   "liq_largos": defaultdict(float), "liq_cortos": defaultdict(float)})
    for w in indice["wallets"]:
        for c, lado, valor, marca, liq, aislada, apal in w.get("posiciones") or []:
            m = monedas[c]
            m["cuentas"] += 1
            m["largo" if lado == "L" else "corto"] += valor
            p = px.get(c) or marca
            if not liq or not p:
                m["sin_liq"] += valor
                continue
            d = liq / p - 1
            if abs(d) > RANGO:
                continue
            (m["liq_largos"] if lado == "L" else m["liq_cortos"])[tramo(d)] += valor
    salida = {}
    for c, m in monedas.items():
        if m["largo"] + m["corto"] < 100_000:
            continue
        salida[c] = {
            "precio": px.get(c),
            "largo": round(m["largo"]), "corto": round(m["corto"]),
            "neto": round(m["largo"] - m["corto"]),
            "ratio_largo_corto": round(m["largo"] / m["corto"], 3) if m["corto"] else None,
            "cuentas": m["cuentas"], "sin_precio_liquidacion": round(m["sin_liq"]),
            "liquidaciones_largos": {k: round(v) for k, v in sorted(m["liq_largos"].items())},
            "liquidaciones_cortos": {k: round(v) for k, v in sorted(m["liq_cortos"].items())},
        }
    return dict(fecha=datetime.now(timezone.utc).isoformat(), fuente=indice.get("fecha"),
                cuentas=len(indice["wallets"]), paso=PASO, rango=RANGO,
                monedas=dict(sorted(salida.items(), key=lambda x: -(x[1]["largo"] + x[1]["corto"]))))


if __name__ == "__main__":
    f = sys.argv[1] if len(sys.argv) > 1 else f"indice_{datetime.now(timezone.utc):%Y%m%d}.json"
    mapa = construir(json.load(open(f)))
    out = f.replace("indice_", "mapa_")
    json.dump(mapa, open(out, "w"), indent=1)
    print(f"mapa -> {out}: {len(mapa['monedas'])} monedas")
    for c, m in list(mapa["monedas"].items())[:8]:
        cerca_l = sum(v for k, v in m["liquidaciones_largos"].items() if -0.10 <= float(k) < 0)
        cerca_c = sum(v for k, v in m["liquidaciones_cortos"].items() if 0 < float(k) <= 0.10)
        print(f"  {c:8s} largo ${m['largo']:>14,} corto ${m['corto']:>14,} | "
              f"largos que se liquidan si cae 10%: ${cerca_l:>12,} | cortos si sube 10%: ${cerca_c:>12,}")
