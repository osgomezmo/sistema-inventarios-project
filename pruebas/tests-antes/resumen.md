# Resumen Ejecutivo de Pruebas de Rendimiento (54 Corridas)

- **Informe completo detallado:** [`INFORME_RENDIMIENTO.md`](./INFORME_RENDIMIENTO.md)
- **Métricas consolidadas (JSON):** [`metricas_consolidadas.json`](./metricas_consolidadas.json)
- **Script de generación de gráficas:** [`generar_graficas.py`](./generar_graficas.py)
- **Gráficas (33 PNG):** [`./graficas/`](./graficas/)
- **Entorno y salud final:** [`entorno_ejecucion.json`](./entorno_ejecucion.json) · [`proveedores_compras/estado_final_servicios.txt`](./proveedores_compras/estado_final_servicios.txt)
- **Línea base histórica Bloque B intacta (21/11/2026):** [`pruebas/resultados/resumen.md`](../resultados/resumen.md)

## Datos generales de la campaña

| Dato | Valor |
|---|---|
| **Ventana de ejecución** | `2026-12-10T21:53:09-05:00` a `2026-12-11T03:47:44-05:00` |
| **Versión evaluada** | Commit `9edfa48` (`Merge pull request #18 from osgomezmo/daniel`) |
| **Equipo y stack** | Intel Core i3-N305 (8 núcleos, hasta 3.8 GHz), 6.9 GiB RAM, Ubuntu Linux, Docker `29.9.3` / Compose `v5.7.0` |
| **Herramienta** | Locust `2.47.0` (`--headless`), ejecución estrictamente secuencial |
| **Totales globales** | **54 / 54 corridas** · **574,924 peticiones** · **1,706 fallos (0.297%)** |

## Cumplimiento por suite

| Suite | Corridas | Pruebas con SLO (Carga/N/P/Soak) | Cumplen SLO | Pruebas de Estrés | Sin quiebre / Quiebre | Gráfica resumen |
|---|---:|---:|---:|---:|---|---|
| **Bloque B** (`B1–B6` × N/P/E) | 18 | 12 | **10 / 12** (83.3%) | 6 | `B1-E` sin quiebre (200u); `B2,B3,B6` en 120u; `B4` en 20u/80u; `B5` en 20u/60u | [`resumen_bloque_b.png`](./graficas/resumen_bloque_b.png) |
| **Bloque C** (`C1–C7` × N/P/E) | 21 | 14 | **13 / 14** (92.9%) | 7 | `C6-E, C7-E` sin quiebre (200u); `C3-E` en 40u; `C1,C2,C4,C5` en 60u (corte 80u) | [`resumen_bloque_c.png`](./graficas/resumen_bloque_c.png) |
| **`MS-Proveedores`** (`P01–P07`) | 7 | 5 | **5 / 5** (100%) | 2 | `P05` sin quiebre (200u); `P06` 0% err hasta 150u (`p99=1200ms`); `P07` deriva `+1.45%` | [`resumen_proveedores.png`](./graficas/resumen_proveedores.png) |
| **`MS-Compras`** (`P08–P15`) | 8 | 6 | **6 / 6** (100%) | 2 | `P13` sin quiebre (200u); `P14` 0% err (meseta 100–120u); `P15` soak 60m deriva `-5.60%` | [`resumen_compras.png`](./graficas/resumen_compras.png) |
| **Global** | **54** | **37** | **34 / 37 (91.9%)** | **17** | **7 sin quiebre · 10 con punto de quiebre** | [`resumen_global_slo.png`](./graficas/resumen_global_slo.png) |

## Incumplimientos de SLO (3 / 37) y hallazgos clave

1. **Incumplimientos puntuales en escenario Pico (`50u`):** `B4-P` (`POST /api/movimientos`, `p95=2,500 ms`), `B5-P` (`POST /api/traslados`, `p95=4,400 ms` y `1.56%` `HTTP 503`) y `C3-P` (`GET /api/reportes/valorizacion?formato=csv`, `p95=2,600 ms`).
2. **Cuello de botella principal:** Gunicorn con **1 solo worker** en `ms-productos`, `ms-inventario` y `ms-reportes`, que al saturarse retiene peticiones en `api-gateway` y agota `--max-connections=50` de `api-gateway-mysql` provocando `HTTP 500` en cascada en `B2-E`, `B3-E`, `B6-E` y `C1-E..C5-E`.
3. **Servicios asíncronos / multi-worker:** `MS-Proveedores` (Node.js/Express), `MS-Notificaciones` (`C6/C7`, Node.js/Express) y `MS-Compras` (`--workers 2 --threads 4`) sostuvieron hasta `200` usuarios con `0%` de errores en estrés y deriva soak muy inferior al límite de `20%` (`P07`: `+1.45%`, `P15`: `-5.60%`).
