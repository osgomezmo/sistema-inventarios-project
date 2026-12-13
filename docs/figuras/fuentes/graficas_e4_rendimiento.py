"""Entrega 4 - gráficas de las pruebas de rendimiento (matplotlib).

Lee los resultados versionados del repositorio:
  pruebas/tests-antes/metricas_consolidadas.json     (Docker Compose, 1 instancia por servicio)
  pruebas/tests-despues/metricas_consolidadas.json   (Kubernetes, 2 réplicas en servicios sin estado)
  pruebas/tests-*/<ID>/<ID>_stats_history.csv        (series de tiempo de Locust)
  pruebas/tests-despues/**/<ID>_k8s_stats.txt        (kubectl top pods durante cada corrida)

Uso: python graficas_e4_rendimiento.py <carpeta_salida>
"""
import csv
import glob
import json
import os
import re
import sys
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
OUT = sys.argv[1] if len(sys.argv) > 1 else "."
ANTES = os.path.join(RAIZ, "pruebas", "tests-antes")
DESP = os.path.join(RAIZ, "pruebas", "tests-despues")

# Paleta validada (scripts/validate_palette.js): slot 1 azul y slot 2 naranja.
C_DESP = "#257de0"   # Kubernetes (después)
C_ANTES = "#f47230"  # Docker Compose (antes)
INK = "#191919"
INK2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
L_DESP = "Kubernetes (después)"
L_ANTES = "Docker Compose (antes)"

plt.rcParams.update({
    "font.family": "Arial",
    "font.size": 8.5,
    "axes.edgecolor": AXIS,
    "axes.labelcolor": INK2,
    "axes.titlesize": 9.5,
    "axes.titleweight": "bold",
    "axes.titlecolor": INK,
    "xtick.color": INK2,
    "ytick.color": INK2,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "legend.frameon": False,
    "figure.dpi": 300,
    "savefig.dpi": 300,
})

A = json.load(open(os.path.join(ANTES, "metricas_consolidadas.json"), encoding="utf-8"))
D = json.load(open(os.path.join(DESP, "metricas_consolidadas.json"), encoding="utf-8"))
B_IDS = ["B1", "B2", "B3", "B4", "B5", "B6"]
C_IDS = ["C1", "C2", "C3", "C4", "C5", "C6", "C7"]
P_IDS = [f"P{i:02d}" for i in range(1, 16)]
miles = FuncFormatter(lambda v, _: f"{v:,.0f}".replace(",", "."))


def grid_y(ax):
    ax.yaxis.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def grid_x(ax):
    ax.xaxis.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def barras_pareadas(ax, ids, antes, desp, etiqueta_min=None, fmt="{:,.0f}", solo_despues=False):
    import numpy as np
    x = np.arange(len(ids))
    w = 0.38
    ba = ax.bar(x - w / 2 - 0.01, antes, w, color=C_ANTES, label=L_ANTES, zorder=3)
    bd = ax.bar(x + w / 2 + 0.01, desp, w, color=C_DESP, label=L_DESP, zorder=3)
    ax.set_xticks(x)
    ax.set_xticklabels(ids)
    ax.tick_params(axis="x", length=0)
    if etiqueta_min is not None:
        for bars in ((bd,) if solo_despues else (ba, bd)):
            for b in bars:
                h = b.get_height()
                if h >= etiqueta_min:
                    ax.text(b.get_x() + b.get_width() / 2, h, fmt.format(h).replace(",", "."),
                            ha="center", va="bottom", fontsize=6.8, color=INK, zorder=4)
    return ba, bd


def guardar(fig, nombre):
    path = os.path.join(OUT, nombre)
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("ok", path)


# ---------------------------------------------------------------------------------------
# 1. p95 en el escenario pico (50 usuarios) - bloques B y C
# ---------------------------------------------------------------------------------------
def fig_p95_pico():
    fig, axes = plt.subplots(1, 2, figsize=(6.4, 2.9), sharey=True,
                             gridspec_kw={"width_ratios": [6, 7]})
    for ax, ids, titulo in ((axes[0], B_IDS, "Bloque B (Daniel)"),
                            (axes[1], C_IDS, "Bloque C (Óscar)")):
        antes = [A["core"][k]["P"]["p95_ms"] for k in ids]
        desp = [D["core"][k]["P"]["p95_ms"] for k in ids]
        barras_pareadas(ax, ids, antes, desp, etiqueta_min=500)
        ax.axhline(2000, color=INK, linestyle=(0, (4, 3)), linewidth=0.9, zorder=2)
        ax.set_title(titulo, loc="left")
        grid_y(ax)
        ax.yaxis.set_major_formatter(miles)
    axes[0].set_ylabel("p95 (ms)")
    axes[1].text(6.45, 2060, "SLO: p95 < 2.000 ms", ha="right", va="bottom", fontsize=7, color=INK)
    axes[0].set_ylim(0, 4800)
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 1.06))
    fig.tight_layout()
    guardar(fig, "e4_p95_pico.png")


# ---------------------------------------------------------------------------------------
# 2. Estrés: usuarios alcanzados y throughput
# ---------------------------------------------------------------------------------------
def fig_estres():
    ids = B_IDS + C_IDS
    fig, axes = plt.subplots(2, 1, figsize=(6.4, 4.6), sharex=True)
    u_a = [A["core"][k]["E"]["max_usuarios"] for k in ids]
    u_d = [D["core"][k]["E"]["max_usuarios"] for k in ids]
    r_a = [A["core"][k]["E"]["rps"] for k in ids]
    r_d = [D["core"][k]["E"]["rps"] for k in ids]
    barras_pareadas(axes[0], ids, u_a, u_d, etiqueta_min=0, solo_despues=True)
    axes[0].set_title("Usuarios concurrentes alcanzados (rampa de 20 a 200; corte con más de 5 % de errores)", loc="left")
    axes[0].set_ylabel("usuarios")
    axes[0].set_ylim(0, 235)
    grid_y(axes[0])
    barras_pareadas(axes[1], ids, r_a, r_d, etiqueta_min=0, fmt="{:,.0f}", solo_despues=True)
    axes[1].set_title("Throughput medio durante la prueba de estrés", loc="left")
    axes[1].set_ylabel("peticiones / s")
    axes[1].set_ylim(0, 115)
    grid_y(axes[1])
    for ax in axes:
        ax.axvline(5.5, color=AXIS, linewidth=0.8)
    axes[1].text(2.5, -24, "Bloque B (Daniel)", ha="center", fontsize=8, color=INK2)
    axes[1].text(9.0, -24, "Bloque C (Óscar)", ha="center", fontsize=8, color=INK2)
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 1.03))
    fig.tight_layout()
    guardar(fig, "e4_estres.png")


# ---------------------------------------------------------------------------------------
# 3. P01-P15: p95 antes y después frente al SLO de cada prueba (escala log)
# ---------------------------------------------------------------------------------------
TIPO_P = {"P01": "carga", "P02": "carga", "P03": "carga", "P04": "carga", "P05": "estrés", "P06": "estrés",
          "P07": "soak 15 min", "P08": "carga", "P09": "carga", "P10": "carga", "P11": "carga integrada",
          "P12": "carga integrada", "P13": "estrés", "P14": "estrés integrada", "P15": "soak 60 min"}


def fig_p01_p15():
    fig, ax = plt.subplots(figsize=(6.4, 4.3))
    ids = P_IDS[::-1]
    for i, k in enumerate(ids):
        a = A["proveedores_compras"][k]
        d = D["proveedores_compras"][k]
        ax.plot([a["p95_ms"], d["p95_ms"]], [i, i], color=AXIS, linewidth=1.2, zorder=2)
        ax.scatter(a["p95_ms"], i, s=34, color=C_ANTES, zorder=3, edgecolor="white", linewidth=0.8,
                   label=L_ANTES if i == 0 else None)
        ax.scatter(d["p95_ms"], i, s=34, color=C_DESP, zorder=4, edgecolor="white", linewidth=0.8,
                   label=L_DESP if i == 0 else None)
        if d["estado_slo"] != "ESTRÉS":
            ax.scatter(d["slo_p95_ms"], i, marker="|", s=140, color=INK, linewidth=1.4, zorder=3,
                       label="SLO de p95 de la prueba" if k == "P15" else None)
        ax.text(max(a["p95_ms"], d["p95_ms"]) * 1.18, i, f"{d['p95_ms']:,.0f} ms".replace(",", "."),
                va="center", fontsize=6.8, color=INK)
    ax.set_xscale("log")
    ax.set_xlim(2, 4000)
    ax.set_yticks(range(len(ids)))
    ax.set_yticklabels([f"{k} · {TIPO_P[k]}" for k in ids])
    ax.tick_params(axis="y", length=0)
    ax.axhline(7.5, color=AXIS, linewidth=0.8)
    ax.text(3900, 7.62, "ms-proveedores", ha="right", va="bottom", fontsize=7.5, color=INK2)
    ax.text(3900, 7.38, "ms-compras", ha="right", va="top", fontsize=7.5, color=INK2)
    ax.set_xlabel("p95 (ms, escala logarítmica) · la etiqueta muestra el valor en Kubernetes")
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}".replace(",", ".")))
    grid_x(ax)
    ax.legend(loc="upper center", ncol=3, bbox_to_anchor=(0.45, 1.09))
    fig.tight_layout()
    guardar(fig, "e4_p01_p15.png")


# ---------------------------------------------------------------------------------------
# Series de tiempo
# ---------------------------------------------------------------------------------------
def serie(carpeta, idt):
    path = os.path.join(carpeta, f"{idt}_stats_history.csv")
    t0 = None
    xs, p95, rps, users = [], [], [], []
    with open(path, encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row["Name"] != "Aggregated" or row["95%"] in ("N/A", ""):
                continue
            t = int(row["Timestamp"])
            t0 = t if t0 is None else t0
            xs.append((t - t0) / 60.0)
            p95.append(float(row["95%"]))
            rps.append(float(row["Requests/s"]))
            users.append(int(row["User Count"]))
    return xs, p95, rps, users


def suavizar(v, n):
    out = []
    for i in range(len(v)):
        ventana = sorted(v[max(0, i - n + 1): i + 1])
        out.append(ventana[len(ventana) // 2])
    return out


def fig_series_pico():
    fig, axes = plt.subplots(1, 2, figsize=(6.4, 2.7), sharey=True)
    casos = [("B4-P", "B4-P · POST /api/movimientos (50 usuarios)"),
             ("C3-P", "C3-P · valorización en CSV (50 usuarios)")]
    for ax, (idt, titulo) in zip(axes, casos):
        xa, pa, _, _ = serie(os.path.join(ANTES, idt), idt)
        xd, pd_, _, _ = serie(os.path.join(DESP, idt), idt)
        ax.plot(xa, suavizar(pa, 10), color=C_ANTES, linewidth=1.6, label=L_ANTES)
        ax.plot(xd, suavizar(pd_, 10), color=C_DESP, linewidth=1.6, label=L_DESP)
        ax.axhline(2000, color=INK, linestyle=(0, (4, 3)), linewidth=0.9)
        ax.set_title(titulo, loc="left")
        ax.set_xlabel("minutos")
        ax.set_xlim(0, 5)
        grid_y(ax)
        ax.yaxis.set_major_formatter(miles)
    axes[0].set_ylabel("p95 (ms)")
    axes[0].set_ylim(0, 4200)
    axes[1].text(4.95, 2060, "SLO 2.000 ms", ha="right", va="bottom", fontsize=7, color=INK)
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 1.07))
    fig.tight_layout()
    guardar(fig, "e4_series_pico.png")


def fig_soak():
    fig, axes = plt.subplots(1, 2, figsize=(6.4, 2.7), gridspec_kw={"width_ratios": [1, 2]})
    casos = [("P07", "P07 · ms-proveedores (15 min)", 15),
             ("P15", "P15 · ms-compras (60 min)", 60)]
    for ax, (idt, titulo, mins) in zip(axes, casos):
        xa, pa, _, _ = serie(os.path.join(ANTES, "proveedores_compras", idt), idt)
        xd, pd_, _, _ = serie(os.path.join(DESP, "proveedores_compras", idt), idt)
        ax.plot(xa, suavizar(pa, 30), color=C_ANTES, linewidth=1.3, label=L_ANTES)
        ax.plot(xd, suavizar(pd_, 30), color=C_DESP, linewidth=1.3, label=L_DESP)
        ax.set_title(titulo, loc="left")
        ax.set_xlabel("minutos")
        ax.set_xlim(0, mins)
        ax.set_ylim(0, 70)
        grid_y(ax)
    axes[0].set_ylabel("p95 (ms)")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 1.07))
    fig.tight_layout()
    guardar(fig, "e4_soak.png")


# ---------------------------------------------------------------------------------------
# 4. Recursos por Deployment (kubectl top pods durante las 54 corridas)
# ---------------------------------------------------------------------------------------
LIMITES = {  # deployment.yaml (requests/limits por contenedor)
    "front-end": (500, 128), "api-gateway": (1000, 512), "ms-productos": (1000, 384),
    "ms-proveedores": (1000, 384), "ms-inventario": (1000, 384), "ms-compras": (1500, 384),
    "ms-reportes": (1000, 384), "ms-notificaciones": (500, 384), "ms-inventario-consumidor": (1000, 384),
    "ms-reportes-consumidor": (1000, 384), "rabbitmq": (1500, 768), "gateway-mysql": (1000, 512),
    "productos-mysql": (1000, 512), "proveedores-mysql": (1000, 512), "inventario-mysql": (1000, 512),
    "compras-mysql": (1000, 512), "reportes-mysql": (1000, 512),
}


def deployment_de(pod):
    return re.sub(r"-[a-z0-9]{8,10}-[a-z0-9]{5}$", "", pod)


def picos_pods():
    cpu = defaultdict(int)
    mem = defaultdict(int)
    archivos = glob.glob(os.path.join(DESP, "**", "*_k8s_stats.txt"), recursive=True)
    for f in archivos:
        seccion = None
        for line in open(f, encoding="utf-8"):
            if line.startswith("-- "):
                seccion = line.strip()
                continue
            if seccion and "kubectl top pods" in seccion:
                m = re.match(r"^(\S+)\s+(\d+)m\s+(\d+)Mi", line)
                if m:
                    dep = deployment_de(m.group(1))
                    cpu[dep] = max(cpu[dep], int(m.group(2)))
                    mem[dep] = max(mem[dep], int(m.group(3)))
    return cpu, mem, len(archivos)


def fig_recursos():
    cpu, mem, n = picos_pods()
    orden = ["front-end", "api-gateway", "ms-productos", "ms-inventario", "ms-proveedores", "ms-compras",
             "ms-reportes", "ms-notificaciones", "ms-inventario-consumidor", "ms-reportes-consumidor",
             "rabbitmq", "gateway-mysql", "productos-mysql", "inventario-mysql", "proveedores-mysql",
             "compras-mysql", "reportes-mysql"]
    orden = orden[::-1]
    fig, axes = plt.subplots(1, 2, figsize=(6.4, 4.4), sharey=True)
    y = range(len(orden))
    for ax, datos, idx, titulo, unidad in ((axes[0], cpu, 0, "CPU máxima por pod", "milinúcleos (m)"),
                                           (axes[1], mem, 1, "Memoria máxima por pod", "MiB")):
        vals = [datos[k] for k in orden]
        lims = [LIMITES[k][idx] for k in orden]
        ax.barh(list(y), vals, height=0.62, color=C_DESP, zorder=3, label="pico medido")
        ax.scatter(lims, list(y), marker="|", s=90, color=INK, linewidth=1.4, zorder=4, label="límite (limits)")
        for yi, v in zip(y, vals):
            ax.text(v + (max(lims) * 0.015), yi, f"{v}", va="center", fontsize=6.6, color=INK)
        ax.set_title(titulo, loc="left")
        ax.set_xlabel(unidad)
        grid_x(ax)
        ax.tick_params(axis="y", length=0)
        ax.xaxis.set_major_formatter(miles)
    axes[0].set_yticks(list(y))
    axes[0].set_yticklabels(orden)
    axes[0].set_xlim(0, 1650)
    axes[1].set_xlim(0, 820)
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h[::-1], l[::-1], loc="upper center", ncol=2, bbox_to_anchor=(0.55, 1.04))
    fig.tight_layout()
    guardar(fig, "e4_recursos_pods.png")
    print("archivos k8s_stats leídos:", n)
    for k in orden[::-1]:
        print(f"  {k:26} cpu={cpu[k]:5}m  mem={mem[k]:4}Mi  lim={LIMITES[k]}")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    fig_p95_pico()
    fig_estres()
    fig_p01_p15()
    fig_series_pico()
    fig_soak()
    fig_recursos()
