# Resumen Ejecutivo de Pruebas de Rendimiento en Kubernetes (`tests-despues`, 54 Corridas)

- **Informe completo y comparativa Docker vs K8s:** [`INFORME_RENDIMIENTO.md`](./INFORME_RENDIMIENTO.md)
- **Métricas consolidadas (JSON):** [`metricas_consolidadas.json`](./metricas_consolidadas.json)
- **Scripts de generación de gráficas:** [`generar_graficas.py`](./generar_graficas.py) · [`generar_comparativa.py`](./generar_comparativa.py)
- **Gráficas (37 PNG: 33 de suite + 4 comparativas):** [`./graficas/`](./graficas/)
- **Entorno y salud final:** [`entorno_ejecucion.json`](./entorno_ejecucion.json) · [`proveedores_compras/estado_final_servicios.txt`](./proveedores_compras/estado_final_servicios.txt)
- **Línea base Docker Compose (sin K8s):** [`../tests-antes/resumen.md`](../tests-antes/resumen.md)

## Datos generales de la campaña (`tests-despues`)

| Dato | Valor |
|---|---|
| **Ventana de ejecución** | `2026-12-12T00:18:29-05:00` a `2026-12-12T06:26:21-05:00` (`~6h 08m` secuenciales) |
| **Entorno desplegado** | Kubernetes (`Minikube v1.37.0` / `containerd 2.3.4`), namespace `sistema-inventarios` (`17` Deployments, `24` Pods, `15` Services, `8` PVCs) |
| **Rama y código evaluado** | Rama `k8s` (basada en `7f9d23c`, manifiestos `infra/k8s/deployment.yaml` y `infra/k8s/service.yaml`) |
| **Equipo y herramientas** | Intel Core i3-N305 (8 núcleos), 6.9 GiB RAM (Minikube cgroup `4.5 GiB`), Locust `2.47.0` (`--headless`), Python `3.14.4` |
| **Totales globales** | **54 / 54 corridas** · **633,181 peticiones** · **1,336 fallos (`0.211%`)** · **0 reinicios de Pods** |

## Comparativa global: Docker Compose (`tests-antes`) vs Kubernetes (`tests-despues`)

| Indicador | Docker Compose (`tests-antes`) | Kubernetes (`tests-despues`) | Variación |
|---|---:|---:|---:|
| **Corridas completadas** | `54 / 54` | **`54 / 54`** | Igual (100%) |
| **Peticiones totales procesadas** | `574,924` | **`633,181`** | **`+58,257 (+10.1%)`** |
| **Fallos totales / Tasa global** | `1,706 (0.297%)` | **`1,336 (0.211%)`** | **`-370 fallos (-21.7%)`** |
| **Cumplimiento SLO (37 pruebas)** | `34 / 37 (91.9%)` | **`36 / 37 (97.3%)`** | **`+2 pruebas (+5.4 pp)`** |
| **Estrés que completaron 150–200u** | `7 / 17` | **`10 / 17`** | **`+3 pruebas`** (`B2-E`, `B3-E`, `B6-E`) |
| **Estrés con 0.00% errores** | `7 / 17` | **`9 / 17`** | **`+2 pruebas`** (`B2-E`, `B3-E`) |
| **Deriva Soak (`P07` 15m / `P15` 60m)** | `+1.45%` / `-5.60%` | **`+0.47%` / `-4.60%`** | Estable (`< 20%`, 0 fugas) |
| **Reinicios / Caídas de contenedores** | `0` | **`0` (24/24 Pods `6h 11m`)** | Estabilidad total |

## Cumplimiento por suite en Kubernetes (`tests-despues`)

| Suite | Corridas | Pruebas con SLO | Cumplen SLO (Docker → K8s) | Estrés: comportamiento en K8s | Gráfica comparativa |
|---|---:|---:|---|---|---|
| **Bloque B** (`B1–B6` × N/P/E) | 18 | 12 | `10/12` → **`11/12` (91.7%)** | `B1-E, B2-E, B3-E` sin error hasta `200u`; `B6-E` llega a `200u` (`0.55%` err); `B4-E` sube a `120u`; `B5-E` a `80u` | [`comparativa_bloque_b_antes_despues.png`](./graficas/comparativa_bloque_b_antes_despues.png) |
| **Bloque C** (`C1–C7` × N/P/E) | 21 | 14 | `13/14` → **`14/14` (100%)** | `C6-E, C7-E` sin error hasta `200u`; `C1,C2,C5` suben a `120u`; `C3,C4` a `100u` (`+36% a +54%` RPS) | [`comparativa_bloque_c_antes_despues.png`](./graficas/comparativa_bloque_c_antes_despues.png) |
| **`MS-Proveedores`** (`P01–P07`) | 7 | 5 | `5/5` → **`5/5` (100%)** | `P05` (`200u`, `p95=5ms`) y `P06` (`150u`, `p95=52ms`) con **`0.00%` errores**; `P07` deriva `+0.47%` | [`comparativa_proveedores_compras_antes_despues.png`](./graficas/comparativa_proveedores_compras_antes_despues.png) |
| **`MS-Compras`** (`P08–P15`) | 8 | 6 | `6/6` → **`6/6` (100%)** | `P13` (`200u`, `p95=7ms`) y `P14` (`200u`, **`117.39 RPS` `+10.7%`**, `p50=320ms` `-30.4%`) con `0%` err; `P15` deriva `-4.60%` | [`comparativa_proveedores_compras_antes_despues.png`](./graficas/comparativa_proveedores_compras_antes_despues.png) |
| **Global** | **54** | **37** | `34/37` → **`36/37` (97.3%)** | **10/17 completan rampa máxima (`150–200u`), 9/17 con 0% errores** | [`comparativa_global_slo_antes_despues.png`](./graficas/comparativa_global_slo_antes_despues.png) |

## Hallazgos principales del paso a Kubernetes

1. **Dos de los tres incumplimientos de Docker quedaron resueltos:** `B4-P` (`POST /api/movimientos`) bajó de `p95=2,500 ms` a **`1,500 ms` (`-40.0%`, `+34.1%` RPS)** y `C3-P` (`valorizacion?formato=csv`) bajó de `p95=2,600 ms` a **`1,300 ms` (`-50.0%`, `+62.0%` RPS)**, ambos con `0.00%` errores.
2. **Único incumplimiento residual (`1 / 37`):** `B5-P` (`POST /api/traslados`, 50u), que aun así mejoró significativamente (`p95`: `4,400 → 3,400 ms` `-22.7%`; errores `1.56% → 0.81%`, ya por debajo del `1%`; RPS `+45.9%`), limitado por la contención de bloqueos transaccionales dobles (`FOR UPDATE`) en `inventario-mysql` sobre 50 SKUs compartidos.
3. **Eliminación de caídas `HTTP 500` en cascada:** las 2 réplicas en servicios stateless + `gateway-mysql` con `--max-connections=150` permitieron que `B2-E`, `B3-E` y `B6-E` alcanzaran `200` usuarios sin colapsar en `120u`, y que `C1-E..C5-E` y `B4-E` escalaran hasta `100u–120u` con degradación controlada (`HTTP 503` por timeout de 5 s) en lugar de errores internos `HTTP 500`.
4. **Sobrecosto medido de red K8s en endpoints ultrarrápidos a 200u:** en `B1-E`, `C6-E` y `C7-E` (`< 25 ms` en Docker directo), Kubernetes mantuvo `0.00%` errores hasta `200u` pero elevó `p95` a `590–920 ms` debido a los saltos `NodePort`/`kube-proxy`/`CNI` y la contención de CPU compartida en un nodo único Minikube.
5. **Restauración limpia de seguridad de red:** los `NodePort` temporales (`30501–30506`, `31567`) fueron revertidos a `ClusterIP` aplicando `infra/k8s/service.yaml` inmediatamente al cerrar las pruebas.
