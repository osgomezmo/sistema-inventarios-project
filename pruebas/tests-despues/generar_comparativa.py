#!/usr/bin/env python3
"""Genera graficas y tablas comparativas Docker Compose (tests-antes) vs Kubernetes (tests-despues)."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns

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
        "legend.fontsize": 8.5,
        "figure.titlesize": 13.0,
        "figure.titleweight": "bold",
    }
)

COLOR_DOCKER = "#64748B"  # Gris azulado (tests-antes / Docker Compose)
COLOR_K8S = "#2563EB"     # Azul intenso (tests-despues / Kubernetes)
COLOR_SLO = "#DC2626"     # Rojo umbral SLO
COLOR_OK = "#16A34A"

RAIZ = Path(__file__).resolve().parent.parent
ANTES = json.loads((RAIZ / "tests-antes" / "metricas_consolidadas.json").read_text(encoding="utf-8"))
DESPUES = json.loads((RAIZ / "tests-despues" / "metricas_consolidadas.json").read_text(encoding="utf-8"))
OUT_GRAF = RAIZ / "tests-despues" / "graficas"


def pct_delta(old: float, new: float) -> str:
    if old == 0:
        return "0.0%" if new == 0 else "+∞"
    d = ((new - old) / old) * 100.0
    sign = "+" if d > 0 else ""
    return f"{sign}{d:.1f}%"


def plot_core_block(block: str, codes: list[str], out_png: Path) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.8))
    x = np.arange(len(codes))
    w = 0.36

    # Panel 1: p95 en Pico (50u)
    p95_a = [ANTES["core"][c]["P"]["p95_ms"] for c in codes]
    p95_d = [DESPUES["core"][c]["P"]["p95_ms"] for c in codes]
    b1 = axes[0].bar(x - w / 2, p95_a, w, label="Docker Compose (antes)", color=COLOR_DOCKER)
    b2 = axes[0].bar(x + w / 2, p95_d, w, label="Kubernetes (después)", color=COLOR_K8S)
    axes[0].axhline(2000, color=COLOR_SLO, linestyle="--", linewidth=1.2, label="SLO p95 (2000 ms)")
    axes[0].set_title(f"Bloque {block} — Latencia p95 en Pico (50u)")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(codes)
    axes[0].set_ylabel("p95 (ms)")
    axes[0].legend(loc="upper left")
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            axes[0].text(bar.get_x() + bar.get_width() / 2, h + 45, f"{int(round(h))}", ha="center", va="bottom", fontsize=7.5)

    # Panel 2: RPS promedio en Estrés (E)
    rps_a = [ANTES["core"][c]["E"]["rps"] for c in codes]
    rps_d = [DESPUES["core"][c]["E"]["rps"] for c in codes]
    b1 = axes[1].bar(x - w / 2, rps_a, w, label="Docker Compose (antes)", color=COLOR_DOCKER)
    b2 = axes[1].bar(x + w / 2, rps_d, w, label="Kubernetes (después)", color=COLOR_K8S)
    axes[1].set_title(f"Bloque {block} — Rendimiento RPS en Estrés (E)")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(codes)
    axes[1].set_ylabel("Peticiones / s (RPS)")
    axes[1].legend(loc="upper right")
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            axes[1].text(bar.get_x() + bar.get_width() / 2, h + 1.2, f"{h:.1f}", ha="center", va="bottom", fontsize=7.5)

    # Panel 3: Usuarios máximos alcanzados en Estrés (E)
    u_a = [ANTES["core"][c]["E"]["max_usuarios"] for c in codes]
    u_d = [DESPUES["core"][c]["E"]["max_usuarios"] for c in codes]
    b1 = axes[2].bar(x - w / 2, u_a, w, label="Docker Compose (antes)", color=COLOR_DOCKER)
    b2 = axes[2].bar(x + w / 2, u_d, w, label="Kubernetes (después)", color=COLOR_K8S)
    axes[2].set_title(f"Bloque {block} — Concurrencia alcanzada en Estrés")
    axes[2].set_xticks(x)
    axes[2].set_xticklabels(codes)
    axes[2].set_ylabel("Usuarios concurrentes (máx. 200)")
    axes[2].set_ylim(0, 230)
    axes[2].legend(loc="lower right")
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            axes[2].text(bar.get_x() + bar.get_width() / 2, h + 4, f"{int(h)}u", ha="center", va="bottom", fontsize=7.5)

    fig.suptitle(f"Comparativa Bloque {block}: Docker Compose (tests-antes) vs Kubernetes (tests-despues)")
    fig.tight_layout()
    fig.savefig(out_png, bbox_inches="tight")
    plt.close(fig)


def plot_pc(out_png: Path) -> None:
    codes = [f"P{i:02d}" for i in range(1, 16)]
    fig, axes = plt.subplots(2, 1, figsize=(15.5, 8.2))
    x = np.arange(len(codes))
    w = 0.38

    p95_a = [ANTES["proveedores_compras"][c]["p95_ms"] for c in codes]
    p95_d = [DESPUES["proveedores_compras"][c]["p95_ms"] for c in codes]
    b1 = axes[0].bar(x - w / 2, p95_a, w, label="Docker Compose (antes)", color=COLOR_DOCKER)
    b2 = axes[0].bar(x + w / 2, p95_d, w, label="Kubernetes (después)", color=COLOR_K8S)
    axes[0].set_title("MS-Proveedores (P01–P07) y MS-Compras (P08–P15) — Latencia p95 (escala logarítmica)")
    axes[0].set_yscale("log")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(codes)
    axes[0].set_ylabel("p95 (ms, log)")
    axes[0].axvline(6.5, color="#94A3B8", linestyle=":", linewidth=1.2)
    axes[0].legend(loc="upper left")
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            axes[0].text(bar.get_x() + bar.get_width() / 2, h * 1.07, f"{int(round(h))}", ha="center", va="bottom", fontsize=7.2)

    rps_a = [ANTES["proveedores_compras"][c]["rps"] for c in codes]
    rps_d = [DESPUES["proveedores_compras"][c]["rps"] for c in codes]
    b1 = axes[1].bar(x - w / 2, rps_a, w, label="Docker Compose (antes)", color=COLOR_DOCKER)
    b2 = axes[1].bar(x + w / 2, rps_d, w, label="Kubernetes (después)", color=COLOR_K8S)
    axes[1].set_title("MS-Proveedores (P01–P07) y MS-Compras (P08–P15) — Throughput promedio (RPS)")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(codes)
    axes[1].set_ylabel("RPS")
    axes[1].axvline(6.5, color="#94A3B8", linestyle=":", linewidth=1.2)
    axes[1].legend(loc="upper right")
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            axes[1].text(bar.get_x() + bar.get_width() / 2, h + 2.5, f"{h:.1f}", ha="center", va="bottom", fontsize=7.2)

    fig.suptitle("Comparativa Directa MS-Proveedores y MS-Compras: Docker Compose vs Kubernetes")
    fig.tight_layout()
    fig.savefig(out_png, bbox_inches="tight")
    plt.close(fig)


def summarize(data: dict) -> dict:
    total_reqs = 0
    total_fail = 0
    slo_total = 0
    slo_ok = 0
    stress_total = 0
    stress_200 = 0
    stress_0err = 0

    for code, escs in data["core"].items():
        for esc, r in escs.items():
            total_reqs += r["requests"]
            total_fail += r["failures"]
            if esc in ("N", "P"):
                slo_total += 1
                if r["cumple_slo"]:
                    slo_ok += 1
            else:
                stress_total += 1
                if r["max_usuarios"] >= 200:
                    stress_200 += 1
                if r["failures"] == 0:
                    stress_0err += 1

    for code, r in data["proveedores_compras"].items():
        total_reqs += r["requests"]
        total_fail += r["failures"]
        if code in ("P05", "P06", "P13", "P14"):
            stress_total += 1
            if r["max_usuarios"] >= (150 if code == "P06" else 200):
                stress_200 += 1
            if r["failures"] == 0:
                stress_0err += 1
        else:
            slo_total += 1
            if r["cumple_slo"]:
                slo_ok += 1

    return {
        "total_reqs": total_reqs,
        "total_fail": total_fail,
        "err_pct": (total_fail / total_reqs * 100.0) if total_reqs else 0.0,
        "slo_ok": slo_ok,
        "slo_total": slo_total,
        "slo_pct": (slo_ok / slo_total * 100.0) if slo_total else 0.0,
        "stress_200": stress_200,
        "stress_0err": stress_0err,
        "stress_total": stress_total,
    }


def plot_global(sa: dict, sd: dict, out_png: Path) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(15.0, 4.6))

    # Panel 1: Cumplimiento SLO (%)
    labels = ["Docker Compose\n(tests-antes)", "Kubernetes\n(tests-despues)"]
    vals = [sa["slo_pct"], sd["slo_pct"]]
    bars = axes[0].bar(labels, vals, width=0.5, color=[COLOR_DOCKER, COLOR_OK])
    axes[0].set_ylim(0, 112)
    axes[0].set_ylabel("Cumplimiento SLO (%)")
    axes[0].set_title("Cumplimiento global de SLO (37 pruebas)")
    for bar, ok, tot in zip(bars, [sa["slo_ok"], sd["slo_ok"]], [sa["slo_total"], sd["slo_total"]]):
        h = bar.get_height()
        axes[0].text(bar.get_x() + bar.get_width() / 2, h + 2, f"{ok}/{tot}\n({h:.1f}%)", ha="center", va="bottom", fontweight="bold")

    # Panel 2: Volumen total y tasa global de error
    reqs = [sa["total_reqs"] / 1000.0, sd["total_reqs"] / 1000.0]
    bars = axes[1].bar(labels, reqs, width=0.5, color=[COLOR_DOCKER, COLOR_K8S])
    axes[1].set_ylim(0, max(reqs) * 1.22)
    axes[1].set_ylabel("Miles de peticiones procesadas")
    axes[1].set_title("Volumen total y tasa global de error (54 corridas)")
    for bar, r_tot, f_tot, ep in zip(
        bars,
        [sa["total_reqs"], sd["total_reqs"]],
        [sa["total_fail"], sd["total_fail"]],
        [sa["err_pct"], sd["err_pct"]],
    ):
        h = bar.get_height()
        axes[1].text(bar.get_x() + bar.get_width() / 2, h + 12, f"{r_tot:,}\n({f_tot:,} err · {ep:.3f}%)", ha="center", va="bottom", fontsize=8.5, fontweight="bold")

    # Panel 3: Resistencia en Estrés (17 corridas)
    x = np.arange(2)
    w = 0.34
    b1 = axes[2].bar(x - w / 2, [sa["stress_200"], sa["stress_0err"]], w, label="Docker Compose (antes)", color=COLOR_DOCKER)
    b2 = axes[2].bar(x + w / 2, [sd["stress_200"], sd["stress_0err"]], w, label="Kubernetes (después)", color=COLOR_K8S)
    axes[2].set_xticks(x)
    axes[2].set_xticklabels(["Completaron rampa\nmáxima (150–200u)", "Cero errores\n(0.00% fallos)"])
    axes[2].set_ylim(0, 17)
    axes[2].set_ylabel("Corridas de estrés (de 17)")
    axes[2].set_title("Resistencia en pruebas de Estrés (17 corridas)")
    axes[2].legend(loc="upper right")
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            axes[2].text(bar.get_x() + bar.get_width() / 2, h + 0.3, f"{int(h)}/17", ha="center", va="bottom", fontweight="bold")

    fig.suptitle("Resumen Comparativo Global: Docker Compose (tests-antes) vs Kubernetes (tests-despues)")
    fig.tight_layout()
    fig.savefig(out_png, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    sa = summarize(ANTES)
    sd = summarize(DESPUES)

    plot_core_block("B", [f"B{i}" for i in range(1, 7)], OUT_GRAF / "comparativa_bloque_b_antes_despues.png")
    plot_core_block("C", [f"C{i}" for i in range(1, 8)], OUT_GRAF / "comparativa_bloque_c_antes_despues.png")
    plot_pc(OUT_GRAF / "comparativa_proveedores_compras_antes_despues.png")
    plot_global(sa, sd, OUT_GRAF / "comparativa_global_slo_antes_despues.png")

    print("=== RESUMEN GLOBAL ===")
    print("ANTES (Docker):  ", sa)
    print("DESPUES (K8s):   ", sd)

    print("\n=== DETALLE BLOQUE B (K8s y Delta vs Docker) ===")
    for i in range(1, 7):
        c = f"B{i}"
        for esc in ("N", "P", "E"):
            a = ANTES["core"][c][esc]
            d = DESPUES["core"][c][esc]
            q = d.get("quiebre")
            q_txt = f"{q.get('motivo')}@{q.get('usuarios')}u" if q else "sin quiebre"
            print(
                f"{c}-{esc}: reqs={d['requests']} rps={d['rps']}({pct_delta(a['rps'], d['rps'])}) "
                f"p50={d['p50_ms']:.0f} p95={d['p95_ms']:.0f}({pct_delta(a['p95_ms'], d['p95_ms'])}) "
                f"p99={d['p99_ms']:.0f} err={d['failures']}({d['error_pct']:.2f}%) "
                f"maxU={d['max_usuarios']} slo={d['estado_slo']} desglose={d['desglose_http']} q={q_txt}"
            )

    print("\n=== DETALLE BLOQUE C (K8s y Delta vs Docker) ===")
    for i in range(1, 8):
        c = f"C{i}"
        for esc in ("N", "P", "E"):
            a = ANTES["core"][c][esc]
            d = DESPUES["core"][c][esc]
            q = d.get("quiebre")
            q_txt = f"{q.get('motivo')}@{q.get('usuarios')}u" if q else "sin quiebre"
            print(
                f"{c}-{esc}: reqs={d['requests']} rps={d['rps']}({pct_delta(a['rps'], d['rps'])}) "
                f"p50={d['p50_ms']:.0f} p95={d['p95_ms']:.0f}({pct_delta(a['p95_ms'], d['p95_ms'])}) "
                f"p99={d['p99_ms']:.0f} err={d['failures']}({d['error_pct']:.2f}%) "
                f"maxU={d['max_usuarios']} slo={d['estado_slo']} desglose={d['desglose_http']} q={q_txt}"
            )

    print("\n=== DETALLE PROVEEDORES Y COMPRAS (K8s y Delta vs Docker) ===")
    for i in range(1, 16):
        c = f"P{i:02d}"
        a = ANTES["proveedores_compras"][c]
        d = DESPUES["proveedores_compras"][c]
        ds = d.get("deriva_soak")
        ds_txt = f"deriva_p95={ds.get('deriva_p95_pct')}% deriva_avg={ds.get('deriva_avg_pct')}%" if ds else ""
        print(
            f"{c}: reqs={d['requests']} rps={d['rps']}({pct_delta(a['rps'], d['rps'])}) "
            f"p50={d['p50_ms']:.0f} p95={d['p95_ms']:.0f}({pct_delta(a['p95_ms'], d['p95_ms'])}) "
            f"p99={d['p99_ms']:.0f} max={d['max_ms']:.1f} err={d['failures']}({d['error_pct']:.2f}%) "
            f"maxU={d['max_usuarios']} slo={d['estado_slo']} {ds_txt}"
        )


if __name__ == "__main__":
    main()
