#!/usr/bin/env python3
"""Generador de graficas y metricas consolidadas de rendimiento (Locust 2.47.0).

Procesa los resultados CSV generados en:
  - Bloque B (B1..B6 x N, P, E = 18 corridas) en <resultados_dir>/B*-*/
  - Bloque C (C1..C7 x N, P, E = 21 corridas) en <resultados_dir>/C*-*/
  - MS-Proveedores (P01..P07 = 7 corridas) en <resultados_dir>/proveedores_compras/P01..P07/
  - MS-Compras (P08..P15 = 8 corridas) en <resultados_dir>/proveedores_compras/P08..P15/
Total: 54 corridas esperadas, mas comparacion opcional contra linea base (pruebas/resultados/).

Uso recomendado:
  pruebas/locust/.venv/bin/python pruebas/tests-antes/generar_graficas.py
  pruebas/locust/.venv/bin/python pruebas/tests-antes/generar_graficas.py --test-dir pruebas/resultados
"""

from __future__ import annotations

import argparse
import json
import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
import pandas as pd
import seaborn as sns

# Configuracion estetica global
sns.set_theme(style="whitegrid", context="notebook")
plt.rcParams.update(
    {
        "figure.dpi": 150,
        "savefig.dpi": 150,
        "font.size": 9.5,
        "axes.titlesize": 10.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 9.0,
        "xtick.labelsize": 8.2,
        "ytick.labelsize": 8.2,
        "legend.fontsize": 8.0,
        "figure.titlesize": 13.0,
        "figure.titleweight": "bold",
        "axes.edgecolor": "#CBD5E1",
        "grid.color": "#E2E8F0",
        "grid.linestyle": "--",
        "grid.linewidth": 0.6,
    }
)

# Paleta sobria y legible
COLOR_P50 = "#2563EB"      # Azul
COLOR_P95 = "#D97706"      # Ambar
COLOR_P99 = "#7C3AED"      # Purpura
COLOR_SLO = "#DC2626"      # Rojo SLO / errores
COLOR_RPS = "#059669"      # Verde esmeralda
COLOR_USERS = "#64748B"    # Gris pizarra
COLOR_OK = "#16A34A"       # Verde cumplimiento
COLOR_WARN = "#EA580C"     # Naranja advertencia
COLOR_BASELINE = "#94A3B8" # Gris linea base

RAIZ_RESULTADOS_DEFECTO = Path(__file__).resolve().parent
BACKUP_DEFECTO = RAIZ_RESULTADOS_DEFECTO.parent / "resultados"
GRAFICAS_DEFECTO = RAIZ_RESULTADOS_DEFECTO / "graficas"
JSON_DEFECTO = RAIZ_RESULTADOS_DEFECTO / "metricas_consolidadas.json"


@dataclass(frozen=True)
class PruebaCoreDef:
    codigo: str
    bloque: str
    archivo_grafica: str
    titulo: str
    endpoint: str
    componentes: str
    slo_p95_ms: float = 2000.0
    slo_error_pct: float = 1.0


@dataclass(frozen=True)
class PruebaPCDef:
    codigo: str
    servicio: str
    archivo_grafica: str
    titulo: str
    tipo: str  # Carga | Estres | Capacidad (soak)
    modo: str  # Solo | Integrado
    slo_p95_ms: float | None
    slo_error_pct: float
    deriva_max_pct: float | None = None
    perfil: str = ""


CATALOGO_CORE: list[PruebaCoreDef] = [
    # Bloque B
    PruebaCoreDef("B1", "B", "B1_auth_me.png", "B1 — Autenticación actual (GET /api/auth/me)", "GET /api/auth/me", "Gateway"),
    PruebaCoreDef("B2", "B", "B2_productos.png", "B2 — Búsqueda de productos (GET /api/productos?q=)", "GET /api/productos?q=", "Gateway + ms-productos"),
    PruebaCoreDef("B3", "B", "B3_stock_sku.png", "B3 — Consulta de stock por SKU (GET /api/stock/{sku})", "GET /api/stock/{sku}", "Gateway + ms-inventario"),
    PruebaCoreDef("B4", "B", "B4_movimientos.png", "B4 — Salida de inventario (POST /api/movimientos)", "POST /api/movimientos", "Gateway + ms-inventario + ms-productos + RabbitMQ"),
    PruebaCoreDef("B5", "B", "B5_traslados.png", "B5 — Traslado entre bodegas (POST /api/traslados)", "POST /api/traslados", "Gateway + ms-inventario + ms-productos + RabbitMQ"),
    PruebaCoreDef("B6", "B", "B6_kardex.png", "B6 — Consulta de kardex diario (GET /api/kardex)", "GET /api/kardex", "Gateway + ms-inventario"),
    # Bloque C
    PruebaCoreDef("C1", "C", "C1_dashboard.png", "C1 — Dashboard consolidado (GET /api/dashboard)", "GET /api/dashboard", "Gateway + ms-reportes"),
    PruebaCoreDef("C2", "C", "C2_valorizacion_json.png", "C2 — Valorización de inventario JSON (GET /api/reportes/valorizacion)", "GET /api/reportes/valorizacion", "Gateway + ms-reportes"),
    PruebaCoreDef("C3", "C", "C3_valorizacion_csv.png", "C3 — Exportación de valorización CSV (formato=csv)", "GET /api/reportes/valorizacion?formato=csv", "Gateway + ms-reportes"),
    PruebaCoreDef("C4", "C", "C4_rotacion.png", "C4 — Reporte de rotación de inventario (GET /api/reportes/rotacion)", "GET /api/reportes/rotacion", "Gateway + ms-reportes"),
    PruebaCoreDef("C5", "C", "C5_stock_bajo.png", "C5 — Reporte de stock bajo umbral (GET /api/reportes/stock-bajo)", "GET /api/reportes/stock-bajo", "Gateway + ms-reportes"),
    PruebaCoreDef("C6", "C", "C6_dispositivos.png", "C6 — Registro de dispositivos FCM (POST /api/dispositivos)", "POST /api/dispositivos", "Gateway + ms-notificaciones"),
    PruebaCoreDef("C7", "C", "C7_notificaciones.png", "C7 — Historial de notificaciones (GET /api/notificaciones)", "GET /api/notificaciones", "Gateway + ms-notificaciones"),
]

CATALOGO_PC: list[PruebaPCDef] = [
    # MS-Proveedores (P01..P07)
    PruebaPCDef("P01", "MS-Proveedores", "P01_carga_lectura.png", "P01 — Carga nominal de lectura (MS-Proveedores)", "Carga", "Solo", 300.0, 1.0, perfil="25u, 5/s, 5m"),
    PruebaPCDef("P02", "MS-Proveedores", "P02_carga_mixta.png", "P02 — Carga mixta 82% GET / 18% POST-PUT (MS-Proveedores)", "Carga", "Solo", 500.0, 1.0, perfil="30u, 5/s, 5m"),
    PruebaPCDef("P03", "MS-Proveedores", "P03_carga_ciclo_vida.png", "P03 — Ciclo de vida completo proveedor y contactos (MS-Proveedores)", "Carga", "Solo", 600.0, 1.0, perfil="20u, 4/s, 5m"),
    PruebaPCDef("P04", "MS-Proveedores", "P04_carga_productos.png", "P04 — Catálogo de productos suministrados (MS-Proveedores)", "Carga", "Solo", 500.0, 1.0, perfil="25u, 5/s, 5m"),
    PruebaPCDef("P05", "MS-Proveedores", "P05_estres_lectura.png", "P05 — Estrés de lecturas y búsquedas LIKE/EXISTS (MS-Proveedores)", "Estres", "Solo", 2000.0, 5.0, perfil="20->200u (+20/30s)"),
    PruebaPCDef("P06", "MS-Proveedores", "P06_estres_escritura.png", "P06 — Estrés de escrituras transaccionales (MS-Proveedores)", "Estres", "Solo", 2000.0, 5.0, perfil="15->150u (+15/30s)"),
    PruebaPCDef("P07", "MS-Proveedores", "P07_capacidad_soak.png", "P07 — Capacidad / Soak sostenido mixto (MS-Proveedores)", "Capacidad (soak)", "Solo", 700.0, 1.0, deriva_max_pct=20.0, perfil="40u, 5/s, 15m/60m"),
    # MS-Compras (P08..P15)
    PruebaPCDef("P08", "MS-Compras", "P08_carga_ordenes.png", "P08 — Carga de lectura de órdenes de compra (MS-Compras)", "Carga", "Solo", 500.0, 1.0, perfil="20u, 5/s, 10m"),
    PruebaPCDef("P09", "MS-Compras", "P09_carga_devoluciones.png", "P09 — Carga de devoluciones y paginación 10 vs 100 (MS-Compras)", "Carga", "Solo", 600.0, 1.0, perfil="25u, 5/s, 10m"),
    PruebaPCDef("P10", "MS-Compras", "P10_carga_validacion.png", "P10 — Carga de rutas negativas y validación 401/403/404/409/422 (MS-Compras)", "Carga", "Solo", 300.0, 0.0, perfil="30u, 6/s, 5m"),
    PruebaPCDef("P11", "MS-Compras", "P11_carga_mixta.png", "P11 — Carga mixta 75% GET / 25% escrituras (MS-Compras)", "Carga", "Integrado", 1200.0, 1.0, perfil="20u, 4/s, 10m"),
    PruebaPCDef("P12", "MS-Compras", "P12_carga_ciclo_completo.png", "P12 — Ciclo transaccional completo con RabbitMQ (MS-Compras)", "Carga", "Integrado", 1500.0, 1.0, perfil="15u, 3/s, 10m"),
    PruebaPCDef("P13", "MS-Compras", "P13_estres_lecturas.png", "P13 — Estrés de lecturas con JOINs (MS-Compras)", "Estres", "Solo", 2000.0, 5.0, perfil="20->200u (+20/30s)"),
    PruebaPCDef("P14", "MS-Compras", "P14_estres_escrituras.png", "P14 — Estrés de escrituras FOR UPDATE + RabbitMQ (MS-Compras)", "Estres", "Integrado", 2000.0, 5.0, perfil="20->200u (+20/30s)"),
    PruebaPCDef("P15", "MS-Compras", "P15_capacidad_soak.png", "P15 — Capacidad / Soak sostenido (MS-Compras)", "Capacidad (soak)", "Solo", 1000.0, 0.5, deriva_max_pct=20.0, perfil="40u, 5/s, 60m"),
]

ESCENARIOS_CORE = [("N", "Normal (20u)"), ("P", "Pico (50u)"), ("E", "Estrés (20→200u)")]


def _safe_float(val: Any, default: float | None = None) -> float | None:
    if val is None:
        return default
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return default
        return f
    except (TypeError, ValueError):
        return default


def _safe_int(val: Any, default: int = 0) -> int:
    f = _safe_float(val)
    return int(round(f)) if f is not None else default


def leer_failures_csv(path: Path) -> list[dict[str, Any]]:
    if not path.exists() or path.stat().st_size == 0:
        return []
    try:
        df = pd.read_csv(path)
    except Exception:
        return []
    if df.empty:
        return []
    resultados = []
    for _, row in df.iterrows():
        err_text = str(row.get("Error", ""))
        codigo_http: int | None = None
        etiqueta_err = "Otro"
        if re.search(r"llego\s+0\b|HTTP\s+inesperado\s+0\b|HTTP\s+0\b", err_text, re.IGNORECASE):
            codigo_http = 0
            etiqueta_err = "HTTP 0 (Reset/Timeout)"
        elif "Consistencia" in err_text:
            etiqueta_err = "Validación consistencia"
        else:
            m = re.search(
                r"HTTPError\(['\"](\d{3})\b|HTTP\s+(\d{3})|status=(\d{3})|\b(400|401|403|404|409|422|500|502|503|504)\b",
                err_text,
            )
            if m:
                code_str = next((g for g in m.groups() if g is not None), None)
                if code_str:
                    codigo_http = int(code_str)
                    etiqueta_err = f"HTTP {codigo_http}"
        resultados.append(
            {
                "method": str(row.get("Method", "")),
                "name": str(row.get("Name", "")),
                "error": err_text,
                "http_code": codigo_http,
                "error_label": etiqueta_err,
                "occurrences": _safe_int(row.get("Occurrences"), 0),
                "first_seen": str(row.get("First Seen", "")),
                "last_seen": str(row.get("Last Seen", "")),
            }
        )
    return resultados


def leer_exceptions_csv(path: Path) -> list[dict[str, Any]]:
    if not path.exists() or path.stat().st_size == 0:
        return []
    try:
        df = pd.read_csv(path)
    except Exception:
        return []
    if df.empty:
        return []
    return [
        {
            "count": _safe_int(row.get("Count"), 0),
            "message": str(row.get("Message", "")),
        }
        for _, row in df.iterrows()
    ]


def analizar_stats_history(
    path: Path,
    slo_p95_ms: float | None = 2000.0,
    es_estres: bool = False,
    es_soak: bool = False,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Lee *_stats_history.csv, normaliza columnas y detecta quiebre / deriva."""
    meta: dict[str, Any] = {
        "duracion_s": 0.0,
        "max_usuarios": 0,
        "quiebre": None,
        "primer_error": None,
        "deriva_soak": None,
    }
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame(), meta

    try:
        df = pd.read_csv(path, na_values=["N/A", "nan", "NaN", ""])
    except Exception:
        return pd.DataFrame(), meta

    if df.empty or "Timestamp" not in df.columns:
        return pd.DataFrame(), meta

    if "Name" in df.columns:
        agg = df[df["Name"] == "Aggregated"].copy()
        if not agg.empty:
            df = agg
        else:
            df = df.copy()

    df["Timestamp"] = pd.to_numeric(df["Timestamp"], errors="coerce")
    df = df.dropna(subset=["Timestamp"]).sort_values("Timestamp").reset_index(drop=True)
    if df.empty:
        return pd.DataFrame(), meta

    num_cols = [
        "User Count",
        "Requests/s",
        "Failures/s",
        "50%",
        "95%",
        "99%",
        "Total Request Count",
        "Total Failure Count",
        "Total Median Response Time",
        "Total Average Response Time",
    ]
    for col in num_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    t0 = float(df["Timestamp"].iloc[0])
    df["elapsed_s"] = df["Timestamp"] - t0
    df["elapsed_min"] = df["elapsed_s"] / 60.0

    req_tot = df["Total Request Count"].fillna(0.0)
    fail_tot = df["Total Failure Count"].fillna(0.0)
    df["cum_error_pct"] = np.where(req_tot > 0, (fail_tot / req_tot) * 100.0, 0.0)

    # Tasa instantanea de error por ventana
    rps = df["Requests/s"].fillna(0.0)
    fps = df["Failures/s"].fillna(0.0)
    df["inst_error_pct"] = np.where(rps > 0, np.clip((fps / rps) * 100.0, 0.0, 100.0), 0.0)

    meta["duracion_s"] = float(df["elapsed_s"].iloc[-1])
    if "User Count" in df.columns and not df["User Count"].dropna().empty:
        meta["max_usuarios"] = int(df["User Count"].max())

    # Primer error observado
    con_errores = df[df["Total Failure Count"].fillna(0) > 0]
    if not con_errores.empty:
        fila_err = con_errores.iloc[0]
        meta["primer_error"] = {
            "usuarios": _safe_int(fila_err.get("User Count"), 0),
            "elapsed_s": round(float(fila_err["elapsed_s"]), 1),
            "fallos_acumulados": _safe_int(fila_err.get("Total Failure Count"), 0),
        }

    # Punto de quiebre en estres:
    # 1) primer escalon donde p95 supera slo_p95_ms (2000ms) durante 5 muestras seguidas, o
    # 2) primer punto donde errores acumulados superan 5% (con >= 20 peticiones)
    if es_estres:
        umbral_p95 = slo_p95_ms if slo_p95_ms is not None else 2000.0
        activos = df[df["Total Request Count"].fillna(0) >= 1].copy()

        quiebre_p95 = None
        if not activos.empty and "95%" in activos.columns:
            sobre = (activos["95%"].fillna(0.0) > umbral_p95).astype(int).tolist()
            consec = 0
            for idx_pos, val in enumerate(sobre):
                if val == 1:
                    consec += 1
                    if consec == 5:
                        fila_q = activos.iloc[idx_pos - 4]
                        quiebre_p95 = {
                            "razon": f"p95 > {int(umbral_p95)} ms sostenido (5 muestras)",
                            "tipo": "latencia",
                            "usuarios": _safe_int(fila_q.get("User Count"), 0),
                            "elapsed_s": round(float(fila_q["elapsed_s"]), 1),
                            "rps": round(float(fila_q.get("Requests/s") or 0.0), 2),
                            "p95_ms": round(float(fila_q.get("95%") or 0.0), 1),
                            "error_pct": round(float(fila_q["cum_error_pct"]), 2),
                        }
                        break
                else:
                    consec = 0

        quiebre_err = None
        sobre_err = df[(df["Total Request Count"].fillna(0) >= 20) & (df["cum_error_pct"] > 5.0)]
        if not sobre_err.empty:
            fila_e = sobre_err.iloc[0]
            quiebre_err = {
                "razon": "Errores acumulados > 5%",
                "tipo": "errores",
                "usuarios": _safe_int(fila_e.get("User Count"), 0),
                "elapsed_s": round(float(fila_e["elapsed_s"]), 1),
                "rps": round(float(fila_e.get("Requests/s") or 0.0), 2),
                "p95_ms": round(float(fila_e.get("95%") or 0.0), 1),
                "error_pct": round(float(fila_e["cum_error_pct"]), 2),
            }

        # Elegir el que ocurra primero cronologicamente
        candidatos = [q for q in (quiebre_p95, quiebre_err) if q is not None]
        if candidatos:
            candidatos.sort(key=lambda x: x["elapsed_s"])
            elegido = dict(candidatos[0])
            elegido["quiebre_latencia"] = quiebre_p95
            elegido["quiebre_errores"] = quiebre_err
            meta["quiebre"] = elegido

    # Deriva soak: primer 20% vs ultimo 20% de muestras validas
    if es_soak:
        validos = df[(df["Total Request Count"].fillna(0) > 0) & df["95%"].notna()].copy()
        if len(validos) >= 10:
            n20 = max(1, int(len(validos) * 0.20))
            inicio = validos.iloc[:n20]
            fin = validos.iloc[-n20:]
            p95_ini_mean = float(inicio["95%"].mean())
            p95_fin_mean = float(fin["95%"].mean())
            p95_ini_med = float(inicio["95%"].median())
            p95_fin_med = float(fin["95%"].median())
            deriva_pct = ((p95_fin_mean - p95_ini_mean) / p95_ini_mean * 100.0) if p95_ini_mean > 0 else 0.0
            deriva_med_pct = ((p95_fin_med - p95_ini_med) / p95_ini_med * 100.0) if p95_ini_med > 0 else 0.0
            avg_ini = float(inicio["Total Average Response Time"].mean()) if "Total Average Response Time" in inicio else 0.0
            avg_fin = float(fin["Total Average Response Time"].mean()) if "Total Average Response Time" in fin else 0.0
            deriva_avg_pct = ((avg_fin - avg_ini) / avg_ini * 100.0) if avg_ini > 0 else 0.0
            meta["deriva_soak"] = {
                "muestras_segmento": n20,
                "t_inicio_fin_s": round(float(inicio["elapsed_s"].iloc[-1]), 1),
                "t_ultimo_inicio_s": round(float(fin["elapsed_s"].iloc[0]), 1),
                "p95_primer_20_mean_ms": round(p95_ini_mean, 2),
                "p95_ultimo_20_mean_ms": round(p95_fin_mean, 2),
                "deriva_p95_pct": round(deriva_pct, 2),
                "p95_primer_20_med_ms": round(p95_ini_med, 2),
                "p95_ultimo_20_med_ms": round(p95_fin_med, 2),
                "deriva_p95_mediana_pct": round(deriva_med_pct, 2),
                "avg_primer_20_ms": round(avg_ini, 2),
                "avg_ultimo_20_ms": round(avg_fin, 2),
                "deriva_avg_pct": round(deriva_avg_pct, 2),
            }

    return df, meta


def cargar_corrida(
    carpeta: Path,
    prefijo: str,
    slo_p95_ms: float | None = 2000.0,
    slo_error_pct: float = 1.0,
    es_estres: bool = False,
    es_soak: bool = False,
    deriva_max_pct: float | None = None,
) -> dict[str, Any] | None:
    """Carga una corrida completa de Locust desde <carpeta>/<prefijo>_*.csv."""
    stats_path = carpeta / f"{prefijo}_stats.csv"
    history_path = carpeta / f"{prefijo}_stats_history.csv"
    failures_path = carpeta / f"{prefijo}_failures.csv"
    exceptions_path = carpeta / f"{prefijo}_exceptions.csv"

    if not stats_path.exists():
        return None

    try:
        df_stats = pd.read_csv(stats_path)
    except Exception:
        return None

    if df_stats.empty:
        return None

    agg_rows = df_stats[df_stats["Name"] == "Aggregated"]
    if agg_rows.empty:
        agg = df_stats.iloc[-1]
    else:
        agg = agg_rows.iloc[0]

    req_count = _safe_int(agg.get("Request Count"), 0)
    fail_count = _safe_int(agg.get("Failure Count"), 0)
    err_pct = (fail_count / req_count * 100.0) if req_count > 0 else 0.0
    p50 = _safe_float(agg.get("50%"), _safe_float(agg.get("Median Response Time"), 0.0)) or 0.0
    p95 = _safe_float(agg.get("95%"), 0.0) or 0.0
    p99 = _safe_float(agg.get("99%"), 0.0) or 0.0
    avg = _safe_float(agg.get("Average Response Time"), 0.0) or 0.0
    min_ms = _safe_float(agg.get("Min Response Time"), 0.0) or 0.0
    max_ms = _safe_float(agg.get("Max Response Time"), 0.0) or 0.0
    rps = _safe_float(agg.get("Requests/s"), 0.0) or 0.0
    fps = _safe_float(agg.get("Failures/s"), 0.0) or 0.0

    # Operaciones individuales (para P01..P15 y detalle)
    operaciones: list[dict[str, Any]] = []
    for _, row in df_stats[df_stats["Name"] != "Aggregated"].iterrows():
        rc = _safe_int(row.get("Request Count"), 0)
        fc = _safe_int(row.get("Failure Count"), 0)
        operaciones.append(
            {
                "method": str(row.get("Type", "")),
                "name": str(row.get("Name", "")),
                "requests": rc,
                "failures": fc,
                "error_pct": round((fc / rc * 100.0) if rc > 0 else 0.0, 2),
                "rps": round(_safe_float(row.get("Requests/s"), 0.0) or 0.0, 2),
                "avg_ms": round(_safe_float(row.get("Average Response Time"), 0.0) or 0.0, 2),
                "p50_ms": round(_safe_float(row.get("50%"), 0.0) or 0.0, 1),
                "p95_ms": round(_safe_float(row.get("95%"), 0.0) or 0.0, 1),
                "p99_ms": round(_safe_float(row.get("99%"), 0.0) or 0.0, 1),
                "max_ms": round(_safe_float(row.get("Max Response Time"), 0.0) or 0.0, 1),
            }
        )

    df_hist, hist_meta = analizar_stats_history(
        history_path,
        slo_p95_ms=slo_p95_ms,
        es_estres=es_estres,
        es_soak=es_soak,
    )
    failures = leer_failures_csv(failures_path)
    exceptions = leer_exceptions_csv(exceptions_path)

    # Desglose HTTP de errores
    desglose_http: dict[str, int] = {}
    for f in failures:
        clave = f.get("error_label") or (f"HTTP {f['http_code']}" if f["http_code"] is not None else "Otro")
        desglose_http[clave] = desglose_http.get(clave, 0) + f["occurrences"]

    # Evaluacion de cumplimiento SLO
    if es_estres:
        cumple_slo = None  # No aplica aprobacion N/P; se evalua punto de quiebre
        estado_slo = "ESTRÉS"
    else:
        ok_p95 = (p95 < slo_p95_ms) if slo_p95_ms is not None else True
        if slo_error_pct == 0.0:
            ok_err = err_pct == 0.0
        else:
            ok_err = err_pct < slo_error_pct
        ok_deriva = True
        if es_soak and deriva_max_pct is not None and hist_meta["deriva_soak"] is not None:
            ok_deriva = hist_meta["deriva_soak"]["deriva_p95_pct"] < deriva_max_pct
        cumple_slo = bool(ok_p95 and ok_err and ok_deriva and req_count > 0)
        estado_slo = "CUMPLE" if cumple_slo else "NO CUMPLE"

    return {
        "id": prefijo,
        "carpeta": str(carpeta),
        "requests": req_count,
        "failures": fail_count,
        "error_pct": round(err_pct, 2),
        "rps": round(rps, 2),
        "failures_per_s": round(fps, 3),
        "avg_ms": round(avg, 2),
        "min_ms": round(min_ms, 2),
        "p50_ms": round(p50, 1),
        "p95_ms": round(p95, 1),
        "p99_ms": round(p99, 1),
        "max_ms": round(max_ms, 1),
        "duracion_s": round(hist_meta["duracion_s"], 1),
        "max_usuarios": hist_meta["max_usuarios"],
        "slo_p95_ms": slo_p95_ms,
        "slo_error_pct": slo_error_pct,
        "cumple_slo": cumple_slo,
        "estado_slo": estado_slo,
        "quiebre": hist_meta["quiebre"],
        "primer_error": hist_meta["primer_error"],
        "deriva_soak": hist_meta["deriva_soak"],
        "desglose_http": desglose_http,
        "failures_detalle": failures,
        "exceptions_count": sum(e["count"] for e in exceptions),
        "operaciones": operaciones,
        "_history_df": df_hist,
    }


def _formatear_tiempo_eje(df_hist: pd.DataFrame) -> tuple[np.ndarray, str]:
    if df_hist.empty:
        return np.array([]), "Tiempo (s)"
    dur = float(df_hist["elapsed_s"].iloc[-1])
    if dur > 180.0:
        return df_hist["elapsed_min"].to_numpy(), "Tiempo transcurrido (min)"
    return df_hist["elapsed_s"].to_numpy(), "Tiempo transcurrido (s)"


def _dibujar_paneles_latencia_y_carga(
    ax_lat: plt.Axes,
    ax_carga: plt.Axes,
    corrida: dict[str, Any],
    slo_p95_ms: float | None,
    es_estres: bool = False,
    es_soak: bool = False,
    mostrar_leyenda: bool = True,
) -> None:
    df: pd.DataFrame = corrida["_history_df"]
    if df.empty:
        ax_lat.text(0.5, 0.5, "Sin serie temporal", ha="center", va="center", transform=ax_lat.transAxes)
        ax_carga.text(0.5, 0.5, "Sin serie temporal", ha="center", va="center", transform=ax_carga.transAxes)
        return

    t, xlabel = _formatear_tiempo_eje(df)
    dur_s = float(df["elapsed_s"].iloc[-1])
    factor_t = (1.0 / 60.0) if dur_s > 180.0 else 1.0

    # --- Panel Superior: Latencias p50 / p95 / p99 ---
    p50_s = df["50%"] if "50%" in df.columns else pd.Series(dtype=float)
    p95_s = df["95%"] if "95%" in df.columns else pd.Series(dtype=float)
    p99_s = df["99%"] if "99%" in df.columns else pd.Series(dtype=float)

    ax_lat.plot(t, p50_s, label="p50 (mediana)", color=COLOR_P50, linewidth=1.6)
    ax_lat.plot(t, p95_s, label="p95", color=COLOR_P95, linewidth=2.0)
    ax_lat.plot(t, p99_s, label="p99", color=COLOR_P99, linewidth=1.2, alpha=0.82, linestyle="-.")

    if slo_p95_ms is not None:
        etiqueta_slo = f"Ref. RNF06 ({int(slo_p95_ms)} ms)" if es_estres else f"SLO p95 ({int(slo_p95_ms)} ms)"
        ax_lat.axhline(slo_p95_ms, color=COLOR_SLO, linestyle="--", linewidth=1.4, label=etiqueta_slo)

    # Sombreado primer 20% vs ultimo 20% para Soak
    if es_soak and corrida.get("deriva_soak"):
        ds = corrida["deriva_soak"]
        t_ini_end = ds["t_inicio_fin_s"] * factor_t
        t_fin_start = ds["t_ultimo_inicio_s"] * factor_t
        ax_lat.axvspan(t[0], t_ini_end, color="#DBEAFE", alpha=0.45, label="Primer 20% (Soak)")
        ax_lat.axvspan(t_fin_start, t[-1], color="#FEF3C7", alpha=0.45, label="Último 20% (Soak)")

    # Marca de punto de quiebre en Estres
    if es_estres and corrida.get("quiebre"):
        q = corrida["quiebre"]
        tq = q["elapsed_s"] * factor_t
        ax_lat.axvline(tq, color=COLOR_SLO, linestyle=":", linewidth=1.6)
        ax_lat.annotate(
            f"Quiebre: {q['usuarios']}u\n({q['tipo']})",
            xy=(tq, ax_lat.get_ylim()[1] * 0.85 if ax_lat.get_ylim()[1] > 0 else 1000),
            xytext=(6, -4),
            textcoords="offset points",
            fontsize=7.6,
            fontweight="bold",
            color=COLOR_SLO,
            bbox=dict(boxstyle="round,pad=0.25", fc="#FEF2F2", ec=COLOR_SLO, lw=0.8),
        )

    ax_lat.set_ylabel("Latencia (ms)")
    vals_lat = [s.max() for s in (p50_s, p95_s, p99_s) if not s.empty and pd.notna(s.max())]
    max_lat = max(vals_lat + ([slo_p95_ms] if slo_p95_ms is not None else [0.0]) + [100.0])
    ax_lat.set_ylim(0, max_lat * 1.38)
    if mostrar_leyenda:
        ax_lat.legend(loc="upper left", frameon=True, framealpha=0.92, ncol=1, fontsize=7.4)

    # --- Panel Inferior: Usuarios, RPS y Errores ---
    usuarios = df["User Count"].fillna(0.0) if "User Count" in df.columns else pd.Series(0.0, index=df.index)
    rps = df["Requests/s"].fillna(0.0) if "Requests/s" in df.columns else pd.Series(0.0, index=df.index)
    err_pct = df["cum_error_pct"].fillna(0.0)

    l1 = ax_carga.fill_between(t, 0, usuarios, color=COLOR_USERS, alpha=0.20, label="Usuarios")
    l2, = ax_carga.plot(t, usuarios, color=COLOR_USERS, linewidth=1.1, linestyle="--", label="Usuarios (VU)")
    l3, = ax_carga.plot(t, rps, color=COLOR_RPS, linewidth=1.7, label="Throughput (RPS)")
    ax_carga.set_ylabel("Usuarios / RPS")
    ax_carga.set_ylim(bottom=0)
    ax_carga.set_xlabel(xlabel)

    ax_err = ax_carga.twinx()
    ax_err.grid(False)
    l4, = ax_err.plot(t, err_pct, color=COLOR_SLO, linewidth=1.6, label="Error acum. (%)")
    max_err = max(float(err_pct.max()), 1.5 if not es_estres else 6.0)
    ax_err.set_ylim(0, max_err * 1.18)
    ax_err.set_ylabel("Error acum. (%)", color=COLOR_SLO)
    ax_err.tick_params(axis="y", colors=COLOR_SLO)

    if es_estres:
        ax_err.axhline(5.0, color=COLOR_SLO, linestyle=":", linewidth=1.1, alpha=0.75)
        if corrida.get("quiebre"):
            tq = corrida["quiebre"]["elapsed_s"] * factor_t
            ax_carga.axvline(tq, color=COLOR_SLO, linestyle=":", linewidth=1.6)

    if mostrar_leyenda:
        handles = [l2, l3, l4]
        labels = [h.get_label() for h in handles]
        ax_carga.legend(handles, labels, loc="upper left", frameon=True, framealpha=0.9)


def graficar_prueba_core(
    prueba: PruebaCoreDef,
    corridas_esc: dict[str, dict[str, Any]],
    salida_png: Path,
) -> None:
    """Genera grafica 3 columnas (N, P, E) x 2 filas (Latencias, Carga/Errores) para B1..C7."""
    fig, axes = plt.subplots(2, 3, figsize=(16.5, 8.2), constrained_layout=True)

    for col_idx, (esc_cod, esc_nombre) in enumerate(ESCENARIOS_CORE):
        ax_lat = axes[0, col_idx]
        ax_carga = axes[1, col_idx]
        corrida = corridas_esc.get(esc_cod)

        if corrida is None:
            ax_lat.set_title(f"{esc_nombre} — Sin datos")
            ax_lat.text(0.5, 0.5, "Corrida no disponible", ha="center", va="center", transform=ax_lat.transAxes)
            ax_carga.text(0.5, 0.5, "Corrida no disponible", ha="center", va="center", transform=ax_carga.transAxes)
            continue

        es_estres = esc_cod == "E"
        _dibujar_paneles_latencia_y_carga(
            ax_lat=ax_lat,
            ax_carga=ax_carga,
            corrida=corrida,
            slo_p95_ms=prueba.slo_p95_ms,
            es_estres=es_estres,
            es_soak=False,
            mostrar_leyenda=(col_idx == 0),
        )

        # Titulo de columna con badge de estado y metricas clave
        if es_estres:
            if corrida.get("quiebre"):
                estado_txt = f"Quiebre: {corrida['quiebre']['usuarios']}u"
                color_tit = COLOR_WARN
            else:
                estado_txt = f"Sin quiebre ({corrida['max_usuarios']}u)"
                color_tit = COLOR_OK
        else:
            estado_txt = "CUMPLE SLO" if corrida["cumple_slo"] else "NO CUMPLE SLO"
            color_tit = COLOR_OK if corrida["cumple_slo"] else COLOR_SLO

        ax_lat.set_title(f"{esc_nombre} [{estado_txt}]", color=color_tit)

        resumen_txt = (
            f"Req: {corrida['requests']:,} | RPS: {corrida['rps']:.1f}\n"
            f"p50: {corrida['p50_ms']:.0f} ms | p95: {corrida['p95_ms']:.0f} ms | p99: {corrida['p99_ms']:.0f} ms\n"
            f"Errores: {corrida['failures']:,} ({corrida['error_pct']:.2f}%)"
        ).replace(",", ".")
        ax_lat.text(
            0.98,
            0.97,
            resumen_txt,
            transform=ax_lat.transAxes,
            ha="right",
            va="top",
            fontsize=7.6,
            bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="#CBD5E1", alpha=0.92),
        )

    fig.suptitle(f"{prueba.titulo}\nComponentes: {prueba.endpoint}  |  {prueba.componentes}")
    salida_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(salida_png, bbox_inches="tight")
    plt.close(fig)


def graficar_prueba_pc(
    prueba: PruebaPCDef,
    corrida: dict[str, Any],
    salida_png: Path,
) -> None:
    """Genera grafica de 2 paneles verticales (Latencias y Carga/Errores) para P01..P15."""
    fig, (ax_lat, ax_carga) = plt.subplots(2, 1, figsize=(12.0, 7.6), sharex=True, constrained_layout=True)

    es_estres = prueba.tipo == "Estres"
    es_soak = "Soak" in prueba.tipo or "soak" in prueba.tipo

    _dibujar_paneles_latencia_y_carga(
        ax_lat=ax_lat,
        ax_carga=ax_carga,
        corrida=corrida,
        slo_p95_ms=prueba.slo_p95_ms,
        es_estres=es_estres,
        es_soak=es_soak,
        mostrar_leyenda=True,
    )

    if es_estres:
        if corrida.get("quiebre"):
            badge = f"Quiebre en {corrida['quiebre']['usuarios']}u ({corrida['quiebre']['razon']})"
            color_badge = COLOR_WARN
        else:
            badge = f"Sin quiebre hasta {corrida['max_usuarios']}u"
            color_badge = COLOR_OK
    else:
        badge = "CUMPLE SLO" if corrida["cumple_slo"] else "NO CUMPLE SLO"
        color_badge = COLOR_OK if corrida["cumple_slo"] else COLOR_SLO

    lineas_caja = [
        f"Estado: {badge}",
        f"Peticiones: {corrida['requests']:,} | Fallos: {corrida['failures']:,} ({corrida['error_pct']:.2f}%) | RPS: {corrida['rps']:.2f}",
        f"Latencias -> p50: {corrida['p50_ms']:.0f} ms | p95: {corrida['p95_ms']:.0f} ms | p99: {corrida['p99_ms']:.0f} ms | Prom: {corrida['avg_ms']:.0f} ms",
    ]
    if es_soak and corrida.get("deriva_soak"):
        ds = corrida["deriva_soak"]
        lineas_caja.append(
            f"Deriva p95 (prim. 20% vs últ. 20%): {ds['deriva_p95_pct']:+.1f}% "
            f"({ds['p95_primer_20_mean_ms']:.0f} -> {ds['p95_ultimo_20_mean_ms']:.0f} ms | límite < 20%)"
        )

    ax_lat.text(
        0.985,
        0.97,
        "\n".join(lineas_caja),
        transform=ax_lat.transAxes,
        ha="right",
        va="top",
        fontsize=8.2,
        bbox=dict(boxstyle="round,pad=0.35", fc="white", ec=color_badge, lw=1.1, alpha=0.94),
    )

    ax_lat.set_title(f"Perfil: {prueba.perfil} | Tipo: {prueba.tipo} | Modo: {prueba.modo}", color="#334155")
    fig.suptitle(prueba.titulo)

    salida_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(salida_png, bbox_inches="tight")
    plt.close(fig)


def graficar_resumen_bloque_core(
    bloque: str,
    pruebas: list[PruebaCoreDef],
    datos_actuales: dict[str, dict[str, dict[str, Any]]],
    salida_png: Path,
    datos_baseline: dict[str, dict[str, dict[str, Any]]] | None = None,
) -> None:
    """Genera grafica ejecutiva comparativa para Bloque B o Bloque C (con antes/despues opcional)."""
    codigos = [p.codigo for p in pruebas]
    tiene_baseline = bool(datos_baseline and any(c in datos_baseline for c in codigos))

    ncols = 3 if tiene_baseline else 2
    fig, axes = plt.subplots(1, ncols, figsize=(18.0 if tiene_baseline else 14.5, 5.8), constrained_layout=True)
    ax_p95 = axes[0]
    ax_rps = axes[1]

    x = np.arange(len(codigos))
    ancho = 0.27

    # Panel 1: p95 N, P, E
    for idx, (esc, label, color) in enumerate([("N", "Normal (20u)", COLOR_P50), ("P", "Pico (50u)", COLOR_P95), ("E", "Estrés", COLOR_P99)]):
        vals = [datos_actuales.get(c, {}).get(esc, {}).get("p95_ms", 0.0) for c in codigos]
        bars = ax_p95.bar(x + (idx - 1) * ancho, vals, width=ancho, label=label, color=color, alpha=0.88)
        for b, v in zip(bars, vals):
            if v > 0:
                ax_p95.text(b.get_x() + b.get_width() / 2, v + 30, f"{v:.0f}", ha="center", va="bottom", fontsize=7.0, rotation=90)

    ax_p95.axhline(2000.0, color=COLOR_SLO, linestyle="--", linewidth=1.4, label="SLO p95 (2000 ms)")
    ax_p95.set_xticks(x)
    ax_p95.set_xticklabels(codigos)
    ax_p95.set_ylabel("Latencia p95 (ms)")
    ax_p95.set_title("Latencia p95 por escenario")
    ax_p95.set_ylim(bottom=0, top=max(ax_p95.get_ylim()[1] * 1.18, 2300))
    ax_p95.legend(loc="upper left", fontsize=7.8)

    # Panel 2: RPS N, P, E y anotacion de error %
    for idx, (esc, label, color) in enumerate([("N", "Normal (20u)", "#0EA5E9"), ("P", "Pico (50u)", COLOR_RPS), ("E", "Estrés", "#0F766E")]):
        vals = [datos_actuales.get(c, {}).get(esc, {}).get("rps", 0.0) for c in codigos]
        errs = [datos_actuales.get(c, {}).get(esc, {}).get("error_pct", 0.0) for c in codigos]
        bars = ax_rps.bar(x + (idx - 1) * ancho, vals, width=ancho, label=label, color=color, alpha=0.88)
        for b, v, err in zip(bars, vals, errs):
            if v > 0:
                txt = f"{v:.1f}" + (f" ({err:.1f}%e)" if err > 0 else "")
                ax_rps.text(b.get_x() + b.get_width() / 2, v + 1.2, txt, ha="center", va="bottom", fontsize=7.0, rotation=90)

    ax_rps.set_xticks(x)
    ax_rps.set_xticklabels(codigos)
    ax_rps.set_ylabel("Throughput (RPS)")
    ax_rps.set_title("Throughput (RPS) y tasa de error")
    ax_rps.set_ylim(bottom=0, top=max(ax_rps.get_ylim()[1] * 1.30, 12))
    ax_rps.legend(loc="upper left", fontsize=7.8)

    # Panel 3 (si aplica): Antes vs Despues en Pico (50u) respecto a pruebas/resultados/
    if tiene_baseline and datos_baseline is not None:
        ax_cmp = axes[2]
        p95_antes = [datos_baseline.get(c, {}).get("P", {}).get("p95_ms", 0.0) for c in codigos]
        p95_desp = [datos_actuales.get(c, {}).get("P", {}).get("p95_ms", 0.0) for c in codigos]
        w2 = 0.34
        b1 = ax_cmp.bar(x - w2 / 2, p95_antes, width=w2, label="Antes (21/11, commit 3b9f076)", color=COLOR_BASELINE)
        b2 = ax_cmp.bar(x + w2 / 2, p95_desp, width=w2, label="Actual (commit 9edfa48)", color=COLOR_P50)
        for b, v in list(zip(b1, p95_antes)) + list(zip(b2, p95_desp)):
            if v > 0:
                ax_cmp.text(b.get_x() + b.get_width() / 2, v + 30, f"{v:.0f}", ha="center", va="bottom", fontsize=7.0)
        ax_cmp.axhline(2000.0, color=COLOR_SLO, linestyle="--", linewidth=1.4, label="SLO p95 (2000 ms)")
        ax_cmp.set_xticks(x)
        ax_cmp.set_xticklabels(codigos)
        ax_cmp.set_ylabel("Latencia p95 en Pico (ms)")
        ax_cmp.set_title("Comparativa Antes vs Actual (Escenario Pico 50u)")
        ax_cmp.set_ylim(bottom=0, top=max(ax_cmp.get_ylim()[1] * 1.18, 2300))
        ax_cmp.legend(loc="upper left", fontsize=7.5)

    titulo = f"Resumen Ejecutivo — Bloque {bloque}"
    if bloque == "B" and tiene_baseline:
        titulo += " (incluye comparativa contra línea base 21/11/2026)"
    fig.suptitle(titulo)
    salida_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(salida_png, bbox_inches="tight")
    plt.close(fig)


def graficar_resumen_pc(
    servicio: str,
    pruebas: list[PruebaPCDef],
    datos: dict[str, dict[str, Any]],
    salida_png: Path,
) -> None:
    """Genera grafica ejecutiva comparativa para MS-Proveedores (P01..P07) o MS-Compras (P08..P15)."""
    presentes = [p for p in pruebas if p.codigo in datos]
    if not presentes:
        return

    codigos = [p.codigo for p in presentes]
    x = np.arange(len(codigos))

    fig, (ax_lat, ax_rps) = plt.subplots(1, 2, figsize=(15.0, 5.6), constrained_layout=True)

    p50_v = [datos[c]["p50_ms"] for c in codigos]
    p95_v = [datos[c]["p95_ms"] for c in codigos]
    p99_v = [datos[c]["p99_ms"] for c in codigos]
    slo_v = [p.slo_p95_ms for p in presentes]

    w = 0.25
    ax_lat.bar(x - w, p50_v, width=w, label="p50", color=COLOR_P50, alpha=0.88)
    bars95 = ax_lat.bar(x, p95_v, width=w, label="p95", color=COLOR_P95, alpha=0.90)
    ax_lat.bar(x + w, p99_v, width=w, label="p99", color=COLOR_P99, alpha=0.85)

    for idx_i, (b, v, slo) in enumerate(zip(bars95, p95_v, slo_v)):
        ax_lat.text(b.get_x() + b.get_width() / 2, v + 15, f"{v:.0f}", ha="center", va="bottom", fontsize=7.2, fontweight="bold")
        if slo is not None:
            ax_lat.plot([idx_i - 0.4, idx_i + 0.4], [slo, slo], color=COLOR_SLO, linestyle="--", linewidth=1.6, label="SLO p95" if idx_i == 0 else "")

    ax_lat.set_xticks(x)
    ax_lat.set_xticklabels(codigos)
    ax_lat.set_ylabel("Latencia (ms)")
    ax_lat.set_title("Percentiles de latencia vs SLO específico")
    ax_lat.set_ylim(bottom=0, top=max(ax_lat.get_ylim()[1] * 1.15, 500))
    ax_lat.legend(loc="upper left", fontsize=8.0)

    # Panel derecho: RPS y error %
    rps_v = [datos[c]["rps"] for c in codigos]
    err_v = [datos[c]["error_pct"] for c in codigos]
    colores_bar = []
    for p in presentes:
        c = datos[p.codigo]
        if p.tipo == "Estres":
            colores_bar.append(COLOR_WARN if c.get("quiebre") else COLOR_OK)
        else:
            colores_bar.append(COLOR_OK if c["cumple_slo"] else COLOR_SLO)

    bars_rps = ax_rps.bar(x, rps_v, width=0.48, color=colores_bar, alpha=0.85, label="RPS (color = estado)")
    for b, p in zip(bars_rps, presentes):
        c = datos[p.codigo]
        extra = ""
        if p.tipo == "Estres":
            extra = f"\nQ:{c['quiebre']['usuarios']}u" if c.get("quiebre") else f"\nMax:{c['max_usuarios']}u"
        elif c.get("deriva_soak"):
            extra = f"\nD:{c['deriva_soak']['deriva_p95_pct']:+.1f}%"
        ax_rps.text(
            b.get_x() + b.get_width() / 2,
            b.get_height() + 0.4,
            f"{c['rps']:.1f} rps\n{c['error_pct']:.2f}% err{extra}",
            ha="center",
            va="bottom",
            fontsize=7.1,
        )

    ax_rps.set_xticks(x)
    ax_rps.set_xticklabels(codigos)
    ax_rps.set_ylabel("Throughput (RPS)")
    ax_rps.set_title("Throughput, errores y estado SLO / Quiebre / Deriva")
    ax_rps.set_ylim(bottom=0, top=max(ax_rps.get_ylim()[1] * 1.36, 12))

    parches = [
        mpatches.Patch(color=COLOR_OK, label="Cumple SLO / Sin quiebre"),
        mpatches.Patch(color=COLOR_WARN, label="Estrés con punto de quiebre"),
        mpatches.Patch(color=COLOR_SLO, label="No cumple SLO"),
    ]
    ax_rps.legend(handles=parches, loc="upper right", fontsize=7.8)

    fig.suptitle(f"Resumen Ejecutivo — {servicio} ({presentes[0].codigo}..{presentes[-1].codigo})")
    salida_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(salida_png, bbox_inches="tight")
    plt.close(fig)


def graficar_resumen_global(
    core_actual: dict[str, dict[str, dict[str, Any]]],
    pc_actual: dict[str, dict[str, Any]],
    salida_png: Path,
) -> None:
    """Genera matriz de cumplimiento global de todas las corridas disponibles (hasta 54)."""
    registros: list[dict[str, Any]] = []

    for p in CATALOGO_CORE:
        for esc, _ in ESCENARIOS_CORE:
            c = core_actual.get(p.codigo, {}).get(esc)
            if c is None:
                continue
            ratio = (c["p95_ms"] / p.slo_p95_ms) if p.slo_p95_ms else 0.0
            registros.append(
                {
                    "id": f"{p.codigo}-{esc}",
                    "grupo": f"Bloque {p.bloque}",
                    "p95_ms": c["p95_ms"],
                    "slo_ms": p.slo_p95_ms,
                    "ratio": ratio,
                    "error_pct": c["error_pct"],
                    "rps": c["rps"],
                    "cumple": c["cumple_slo"],
                    "es_estres": (esc == "E"),
                    "estado": c["estado_slo"],
                    "quiebre_u": c["quiebre"]["usuarios"] if c.get("quiebre") else None,
                }
            )

    for p in CATALOGO_PC:
        c = pc_actual.get(p.codigo)
        if c is None:
            continue
        slo = p.slo_p95_ms or 2000.0
        registros.append(
            {
                "id": p.codigo,
                "grupo": p.servicio,
                "p95_ms": c["p95_ms"],
                "slo_ms": slo,
                "ratio": c["p95_ms"] / slo if slo else 0.0,
                "error_pct": c["error_pct"],
                "rps": c["rps"],
                "cumple": c["cumple_slo"],
                "es_estres": (p.tipo == "Estres"),
                "estado": c["estado_slo"],
                "quiebre_u": c["quiebre"]["usuarios"] if c.get("quiebre") else None,
            }
        )

    if not registros:
        return

    df_reg = pd.DataFrame(registros)
    n_total = len(df_reg)
    no_estres = df_reg[~df_reg["es_estres"]]
    n_cumple = int((no_estres["cumple"] == True).sum())  # noqa: E712
    n_no_cumple = int((no_estres["cumple"] == False).sum())  # noqa: E712
    n_estres = int(df_reg["es_estres"].sum())

    fig, (ax_bar, ax_pie) = plt.subplots(
        1,
        2,
        figsize=(16.5, max(6.5, 0.23 * n_total)),
        gridspec_kw={"width_ratios": [3.2, 1.1]},
        constrained_layout=True,
    )

    y = np.arange(n_total)
    colores = []
    for _, r in df_reg.iterrows():
        if r["es_estres"]:
            colores.append(COLOR_WARN if pd.notna(r["quiebre_u"]) else COLOR_P99)
        elif r["cumple"]:
            colores.append(COLOR_OK)
        else:
            colores.append(COLOR_SLO)

    ax_bar.barh(y, df_reg["ratio"], color=colores, alpha=0.88, height=0.72)
    ax_bar.axvline(1.0, color=COLOR_SLO, linestyle="--", linewidth=1.5, label="Límite SLO (Ratio p95/SLO = 1.0)")
    ax_bar.set_yticks(y)
    ax_bar.set_yticklabels(df_reg["id"], fontsize=8.0)
    ax_bar.invert_yaxis()
    ax_bar.set_xlabel("Razón p95 / SLO (menor a 1.0 cumple latencia)")
    ax_bar.set_title(f"Panorama global de corridas ejecutadas ({n_total} corridas)")

    for yi, (_, r) in enumerate(df_reg.iterrows()):
        etiqueta = f"p95={r['p95_ms']:.0f}ms / SLO {r['slo_ms']:.0f}ms | {r['error_pct']:.1f}% err | {r['rps']:.1f} rps"
        if r["es_estres"] and pd.notna(r["quiebre_u"]):
            etiqueta += f" | Quiebre: {int(r['quiebre_u'])}u"
        ax_bar.text(r["ratio"] + 0.03, yi, etiqueta, va="center", fontsize=7.2)

    ax_bar.set_xlim(0, max(float(df_reg["ratio"].max()) * 1.48, 1.6))
    parches = [
        mpatches.Patch(color=COLOR_OK, label=f"Cumple SLO ({n_cumple})"),
        mpatches.Patch(color=COLOR_SLO, label=f"No cumple SLO ({n_no_cumple})"),
        mpatches.Patch(color=COLOR_WARN, label="Estrés con quiebre"),
        mpatches.Patch(color=COLOR_P99, label="Estrés sin quiebre"),
    ]
    ax_bar.legend(handles=parches, loc="lower right", fontsize=8.0)

    # Panel derecho: distribucion de cumplimiento y total peticiones
    vals_pie = [n_cumple, n_no_cumple, n_estres]
    lbl_pie = [f"Cumplen SLO\n({n_cumple})", f"No cumplen SLO\n({n_no_cumple})", f"Estrés (límites)\n({n_estres})"]
    cols_pie = [COLOR_OK, COLOR_SLO, COLOR_P99]
    filtrados = [(v, l, c) for v, l, c in zip(vals_pie, lbl_pie, cols_pie) if v > 0]
    if filtrados:
        ax_pie.pie(
            [v for v, _, _ in filtrados],
            labels=[l for _, l, _ in filtrados],
            colors=[c for _, _, c in filtrados],
            autopct="%1.1f%%",
            startangle=140,
            textprops={"fontsize": 8.8},
        )
    ax_pie.set_title("Distribución de resultados")

    fig.suptitle("Resumen Global de Rendimiento y Cumplimiento de SLOs")
    salida_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(salida_png, bbox_inches="tight")
    plt.close(fig)


def recolectar_resultados(
    resultados_dir: Path,
    solo_core_desde_raiz: bool = False,
) -> tuple[dict[str, dict[str, dict[str, Any]]], dict[str, dict[str, Any]]]:
    """Recorre resultados_dir y carga Bloque B, Bloque C, MS-Proveedores y MS-Compras."""
    core: dict[str, dict[str, dict[str, Any]]] = {}
    for p in CATALOGO_CORE:
        for esc, _ in ESCENARIOS_CORE:
            run_id = f"{p.codigo}-{esc}"
            carpeta = resultados_dir / run_id
            corrida = cargar_corrida(
                carpeta=carpeta,
                prefijo=run_id,
                slo_p95_ms=p.slo_p95_ms,
                slo_error_pct=p.slo_error_pct,
                es_estres=(esc == "E"),
                es_soak=False,
            )
            if corrida is not None:
                core.setdefault(p.codigo, {})[esc] = corrida

    pc: dict[str, dict[str, Any]] = {}
    if not solo_core_desde_raiz:
        pc_base = resultados_dir / "proveedores_compras"
        for p in CATALOGO_PC:
            carpeta = pc_base / p.codigo
            corrida = cargar_corrida(
                carpeta=carpeta,
                prefijo=p.codigo,
                slo_p95_ms=p.slo_p95_ms,
                slo_error_pct=p.slo_error_pct,
                es_estres=(p.tipo == "Estres"),
                es_soak=("soak" in p.tipo.lower()),
                deriva_max_pct=p.deriva_max_pct,
            )
            if corrida is not None:
                pc[p.codigo] = corrida

    return core, pc


def _limpiar_para_json(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _limpiar_para_json(v) for k, v in obj.items() if k != "_history_df"}
    if isinstance(obj, list):
        return [_limpiar_para_json(v) for v in obj]
    return obj


def generar_todo(
    resultados_dir: Path,
    backup_dir: Path | None,
    salida_graficas: Path,
    salida_json: Path,
) -> dict[str, Any]:
    salida_graficas.mkdir(parents=True, exist_ok=True)
    salida_json.parent.mkdir(parents=True, exist_ok=True)

    core_actual, pc_actual = recolectar_resultados(resultados_dir)
    core_baseline: dict[str, dict[str, dict[str, Any]]] = {}
    if backup_dir and backup_dir.exists() and backup_dir.resolve() != resultados_dir.resolve():
        core_baseline, _ = recolectar_resultados(backup_dir, solo_core_desde_raiz=True)

    graficas_generadas: list[str] = []

    # 1. Graficas Bloque B y Bloque C (13 posibles)
    for p in CATALOGO_CORE:
        if p.codigo in core_actual:
            out_png = salida_graficas / p.archivo_grafica
            graficar_prueba_core(p, core_actual[p.codigo], out_png)
            graficas_generadas.append(out_png.name)

    # 2. Graficas MS-Proveedores y MS-Compras (15 posibles)
    for p in CATALOGO_PC:
        if p.codigo in pc_actual:
            out_png = salida_graficas / p.archivo_grafica
            graficar_prueba_pc(p, pc_actual[p.codigo], out_png)
            graficas_generadas.append(out_png.name)

    # 3. Graficas ejecutivas (5 posibles)
    pruebas_b = [p for p in CATALOGO_CORE if p.bloque == "B"]
    if any(p.codigo in core_actual for p in pruebas_b):
        out_b = salida_graficas / "resumen_bloque_b.png"
        graficar_resumen_bloque_core("B", pruebas_b, core_actual, out_b, datos_baseline=core_baseline)
        graficas_generadas.append(out_b.name)

    pruebas_c = [p for p in CATALOGO_CORE if p.bloque == "C"]
    if any(p.codigo in core_actual for p in pruebas_c):
        out_c = salida_graficas / "resumen_bloque_c.png"
        graficar_resumen_bloque_core("C", pruebas_c, core_actual, out_c)
        graficas_generadas.append(out_c.name)

    pruebas_prov = [p for p in CATALOGO_PC if p.servicio == "MS-Proveedores"]
    if any(p.codigo in pc_actual for p in pruebas_prov):
        out_prov = salida_graficas / "resumen_proveedores.png"
        graficar_resumen_pc("MS-Proveedores", pruebas_prov, pc_actual, out_prov)
        graficas_generadas.append(out_prov.name)

    pruebas_comp = [p for p in CATALOGO_PC if p.servicio == "MS-Compras"]
    if any(p.codigo in pc_actual for p in pruebas_comp):
        out_comp = salida_graficas / "resumen_compras.png"
        graficar_resumen_pc("MS-Compras", pruebas_comp, pc_actual, out_comp)
        graficas_generadas.append(out_comp.name)

    if core_actual or pc_actual:
        out_global = salida_graficas / "resumen_global_slo.png"
        graficar_resumen_global(core_actual, pc_actual, out_global)
        graficas_generadas.append(out_global.name)

    total_core = sum(len(v) for v in core_actual.values())
    total_pc = len(pc_actual)
    consolidado = {
        "generado_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "resultados_dir": str(resultados_dir),
        "backup_dir": str(backup_dir) if backup_dir else None,
        "conteo_corridas": {
            "bloque_b": sum(len(core_actual.get(f"B{i}", {})) for i in range(1, 7)),
            "bloque_c": sum(len(core_actual.get(f"C{i}", {})) for i in range(1, 8)),
            "ms_proveedores": sum(1 for i in range(1, 8) if f"P0{i}" in pc_actual),
            "ms_compras": sum(1 for i in range(8, 16) if f"P{i:02d}" in pc_actual),
            "total": total_core + total_pc,
            "esperado": 54,
        },
        "graficas_generadas": graficas_generadas,
        "core": _limpiar_para_json(core_actual),
        "proveedores_compras": _limpiar_para_json(pc_actual),
        "baseline_2026_11_21": _limpiar_para_json(core_baseline),
    }

    salida_json.write_text(json.dumps(consolidado, indent=2, ensure_ascii=False), encoding="utf-8")
    return consolidado


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Genera gráficas de rendimiento y métricas consolidadas desde los CSV de Locust."
    )
    parser.add_argument(
        "--resultados-dir",
        type=Path,
        default=RAIZ_RESULTADOS_DEFECTO,
        help="Carpeta raíz de resultados (por defecto pruebas/tests-antes/).",
    )
    parser.add_argument(
        "--backup-dir",
        type=Path,
        default=BACKUP_DEFECTO,
        help="Carpeta con resultados línea base de Bloque B para comparar antes/después (por defecto pruebas/resultados/).",
    )
    parser.add_argument(
        "--salida-graficas",
        type=Path,
        default=GRAFICAS_DEFECTO,
        help="Carpeta de salida para archivos PNG.",
    )
    parser.add_argument(
        "--salida-json",
        type=Path,
        default=JSON_DEFECTO,
        help="Ruta del archivo JSON consolidado de métricas.",
    )
    parser.add_argument(
        "--test-dir",
        type=Path,
        default=None,
        help="Modo prueba: lee CSVs desde DIR y guarda PNGs/JSON en /tmp/test_graficas/ (salvo --salida-graficas).",
    )
    args = parser.parse_args()

    resultados_dir = args.resultados_dir
    salida_graficas = args.salida_graficas
    salida_json = args.salida_json
    backup_dir: Path | None = args.backup_dir

    if args.test_dir is not None:
        resultados_dir = args.test_dir
        if args.salida_graficas == GRAFICAS_DEFECTO:
            salida_graficas = Path("/tmp/test_graficas")
        if args.salida_json == JSON_DEFECTO:
            salida_json = salida_graficas / "metricas_consolidadas.json"
        backup_dir = None

    consolidado = generar_todo(
        resultados_dir=resultados_dir,
        backup_dir=backup_dir,
        salida_graficas=salida_graficas,
        salida_json=salida_json,
    )
    c = consolidado["conteo_corridas"]
    print(
        f"Corridas procesadas: {c['total']}/{c['esperado']} "
        f"(Bloque B={c['bloque_b']}, Bloque C={c['bloque_c']}, "
        f"Proveedores={c['ms_proveedores']}, Compras={c['ms_compras']})"
    )
    print(f"Gráficas generadas ({len(consolidado['graficas_generadas'])}): {salida_graficas}")
    print(f"Métricas consolidadas: {salida_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
