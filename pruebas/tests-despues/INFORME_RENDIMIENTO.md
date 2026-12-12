# Informe Final de Rendimiento en Kubernetes y Comparativa Antes/Después (`tests-antes` vs `tests-despues`)

**Fecha del informe:** 12 de diciembre de 2026  
**Entorno evaluado (`tests-despues`):** Kubernetes (`Minikube v1.37.0` / `containerd 2.3.4`), namespace `sistema-inventarios`, rama `k8s` (`infra/k8s/deployment.yaml` y `infra/k8s/service.yaml`)  
**Línea base comparada (`tests-antes`):** Docker Compose `v5.7.0` (17 contenedores, 1 instancia por microservicio, commit `9edfa48`, [`../tests-antes/INFORME_RENDIMIENTO.md`](../tests-antes/INFORME_RENDIMIENTO.md))  
**Herramienta:** Locust `2.47.0` (`--headless`) · Python `3.14.4` · `metrics-server` (`kubectl top pods`)  
**Cobertura total:** **54 corridas secuenciales** (`Bloque B`: 18, `Bloque C`: 21, `MS-Proveedores`: 7, `MS-Compras`: 8) · **633,181 peticiones HTTP procesadas** · **37 gráficas** en [`./graficas/`](./graficas/)

---

## 1. Resumen Ejecutivo y Comparativa Global

Se ejecutó la campaña completa e idéntica de **54 pruebas secuenciales de rendimiento** sobre el Sistema de Gestión de Inventarios orquestado en **Kubernetes** (`sistema-inventarios`, **17 Deployments / 24 Pods / 15 Services / 8 PVCs**) entre `2026-12-12T00:18:29-05:00` y `2026-12-12T06:26:21-05:00` (`~6h 08m`), conservando exactamente el mismo orden, perfiles de concurrencia, datos `LT` y duraciones (incluyendo `P07` soak de 15 min y `P15` soak de 60 min) usados en Docker Compose (`tests-antes`).

### 1.1 Indicadores globales comparados

| Indicador | Docker Compose (`tests-antes`) | Kubernetes (`tests-despues`) | Diferencia / Mejora |
|---|---:|---:|---|
| **Corridas completadas** | `54 / 54` | **`54 / 54`** | 100% reproducible |
| **Volumen total de peticiones** | `574,924` | **`633,181`** | **`+58,257` (`+10.1%` más carga atendida)** |
| **Fallos totales / Tasa global de error** | `1,706 (0.297%)` | **`1,336 (0.211%)`** | **`-370` fallos (`-21.7%` menos errores)** |
| **Cumplimiento SLO (Carga / N / P / Soak)** | `34 / 37 (91.9%)` | **`36 / 37 (97.3%)`** | **`+2` pruebas aprobadas (`B4-P` y `C3-P`)** |
| **Incumplimientos de SLO restantes** | 3 (`B4-P`, `B5-P`, `C3-P`) | **1 (`B5-P`)** | `B5-P` redujo `p95` en `-22.7%` y errores `< 1%` |
| **Pruebas de estrés que alcanzan 150–200u** | `7 / 17` | **`10 / 17`** | **`+3`** (`B2-E`, `B3-E`, `B6-E` ya llegan a `200u`) |
| **Pruebas de estrés con 0.00% errores** | `7 / 17` | **`9 / 17`** | **`+2`** (`B2-E` y `B3-E` con `0` errores a `200u`) |
| **Estabilidad Soak (`P07` 15m / `P15` 60m)** | `+1.45%` / `-5.60%` | **`+0.47%` / `-4.60%`** | Sin fugas de memoria ni deriva (`< 20%`) |
| **Salud y estabilidad de Pods** | 17 contenedores (`0` caídas) | **24 / 24 Pods `Running` (`0` reinicios en `6h 11m`)** | 9/9 servicios `HTTP 200`, colas principales en `0` |

![Resumen Comparativo Global Docker vs Kubernetes](./graficas/comparativa_global_slo_antes_despues.png)

![Resumen Global de Rendimiento y Cumplimiento de SLOs en Kubernetes](./graficas/resumen_global_slo.png)

---

## 2. Arquitectura Evaluada y Decisiones Técnicas Aplicadas para la Campaña

### 2.1 Diferencias arquitectónicas entre `tests-antes` (Docker) y `tests-despues` (Kubernetes)

| Aspecto | Docker Compose (`tests-antes`) | Kubernetes (`tests-despues`) |
|---|---|---|
| **Orquestación y aislamiento** | 17 contenedores en red bridge `redapi` | 17 Deployments (24 Pods) en namespace `sistema-inventarios` |
| **Réplicas en servicios stateless** | `1` contenedor por servicio (`front-end`, `api-gateway`, `ms-productos`, `ms-proveedores`, `ms-inventario`, `ms-compras`, `ms-reportes`) | **`2` réplicas** balanceadas por Service (`kube-proxy`) en los 7 servicios stateless; `1` réplica en bases MySQL, RabbitMQ, `ms-notificaciones` (PVC RWO) y workers AMQP |
| **Conexiones MySQL** | `--max-connections=50` en las 6 bases | `gateway-mysql`: **`--max-connections=150`**; `proveedores-mysql`: **`--max-connections=100`**; demás bases: `50` |
| **Límites de recursos por Pod** | Sin límite de CPU ni memoria individual (`6.9 GiB` compartidos) | `requests` (`880m` CPU / `1984Mi` RAM totales) y `limits` explícitos por Pod dimensionados empíricamente contra los picos de `tests-antes` (`api-gateway` `1000m/512Mi`, `ms-compras` `1500m/384Mi`, `rabbitmq` `1500m/768Mi`, microservicios `1000m/384Mi`, MySQL `1000m/512Mi`) |
| **Exposición durante pruebas** | Puertos `:8000` y `:5001–:5006` expuestos en host | `api-gateway` en `NodePort :30081`; `NodePort` temporales (`30501–30506`, `31567`) aplicados solo durante la campaña y **restaurados a `ClusterIP`** vía `kubectl apply -f infra/k8s/service.yaml` al finalizar |

### 2.2 Decisiones técnicas tomadas antes y durante la ejecución

1. **Ampliación del tope de memoria del contenedor `minikube` (`3.0 GiB → 4.5 GiB`):** al auditar `docker stats minikube` antes de iniciar, los 24 Pods en reposo ya ocupaban `2.82 / 3.00 GiB (94%)`. Ampliar el cgroup en vivo (`docker update --memory=4608m --memory-swap=6656m minikube`) evitó caídas por OOMKiller; durante las `6h 11m` de prueba el uso osciló entre `3.20` y `3.55 GiB` (`71%–79%`) con **0 reinicios**.
2. **Dimensionamiento empírico de `limits` en `infra/k8s/deployment.yaml`:** los límites iniciales (`250m–400m` CPU y `256Mi–384Mi` RAM) habrían inducido *throttling* CFS artificial y OOM en `api-gateway` (`303 MiB / 789m` medidos en Bloque C), `rabbitmq` y `ms-compras`. Ajustarlos manteniendo cotas estrictas por Pod permitió evaluar el escalado real de Kubernetes sin distorsiones.
3. **Telemetría nativa con `metrics-server`:** se habilitó el complemento `metrics-server` en Minikube para registrar `kubectl top pods`, `kubectl top nodes`, `kubectl get pods -o wide` y `docker stats minikube` a mitad y al cierre de cada una de las 54 corridas (`<ID>_k8s_stats.txt`).
4. **Drenaje controlado de RabbitMQ y limpieza `LT`:** tras `preparar_datos.py`, `B4`, `B5`, `P11`, `P12` y `P14` se verificó el drenaje de `q.inventario`, `q.reportes` y `q.notificaciones`. Al concluir el Bloque B se ejecutó la limpieza exacta de `limpiar_datos.py` dentro de los Pods `inventario-mysql`, `productos-mysql` y `gateway-mysql`, confirmando **`0` filas residuales** en las tres bases.
5. **Reversión estricta de red al terminar:** finalizada la verificación de los 9 servicios en `estado_final_servicios.txt`, se aplicó `kubectl apply -f infra/k8s/service.yaml`, devolviendo los 6 microservicios y RabbitMQ a `ClusterIP` (exposición externa restringida únicamente a `front-end:30080` y `api-gateway:30081`).

---

## 3. Resultados Bloque B — Operaciones Core e Inventario (`B1`–`B6`, 18 corridas)

### 3.1 Tabla consolidada Bloque B en Kubernetes (`tests-despues`)

| ID | Endpoint | Esc. | Usu. | Peticiones | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Errores | Desglose / Observación | Cumple |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| **B1-N** | `GET /api/auth/me` | N | 20 | 2,959 | 9.89 | 12 | 26 | 30 | 0 (0.00%) | — | **Sí** |
| **B1-P** | `GET /api/auth/me` | P | 50 | 7,390 | 24.69 | 13 | 22 | 31 | 0 (0.00%) | — | **Sí** |
| **B1-E** | `GET /api/auth/me` | E | 200 | 28,913 | 96.29 | 20 | 590 | 890 | 0 (0.00%) | Sin quiebre hasta 200u | N/A |
| **B2-N** | `GET /api/productos?q=` | N | 20 | 2,926 | 9.78 | 36 | 54 | 70 | 0 (0.00%) | — | **Sí** |
| **B2-P** | `GET /api/productos?q=` | P | 50 | 7,300 | 24.39 | 38 | 67 | 95 | 0 (0.00%) | — | **Sí** |
| **B2-E** | `GET /api/productos?q=` | E | 200 | 19,709 | 65.62 | 560 | 1,700 | 2,100 | 0 (0.00%) | **Sin quiebre hasta 200u (0% err)** | N/A |
| **B3-N** | `GET /api/stock/{sku}` | N | 20 | 2,941 | 9.84 | 34 | 51 | 66 | 0 (0.00%) | — | **Sí** |
| **B3-P** | `GET /api/stock/{sku}` | P | 50 | 7,310 | 24.42 | 36 | 59 | 76 | 0 (0.00%) | — | **Sí** |
| **B3-E** | `GET /api/stock/{sku}` | E | 200 | 21,075 | 70.17 | 300 | 1,900 | 2,100 | 0 (0.00%) | **Sin quiebre hasta 200u (0% err)** | N/A |
| **B4-N** | `POST /api/movimientos` | N | 20 | 2,774 | 9.28 | 85 | 210 | 2,200 | 0 (0.00%) | — | **Sí** |
| **B4-P** | `POST /api/movimientos` | P | 50 | 6,245 | 20.84 | 210 | 1,500 | 3,600 | 0 (0.00%) | **Pasa a CUMPLE** (`p95 < 2000 ms`) | **Sí** |
| **B4-E** | `POST /api/movimientos` | E | 120 | 3,565 | 22.47 | 1,500 | 5,000 | 5,000 | 181 (5.08%) | 181× `HTTP 503`; p95>2s en 60u; corte 120u | N/A |
| **B5-N** | `POST /api/traslados` | N | 20 | 2,648 | 8.85 | 120 | 610 | 2,600 | 0 (0.00%) | — | **Sí** |
| **B5-P** | `POST /api/traslados` | P | 50 | 4,688 | 15.67 | 940 | 3,400 | 5,000 | 38 (0.81%) | 38× `HTTP 503`; err `< 1%`, `p95 > 2000 ms` | **No** |
| **B5-E** | `POST /api/traslados` | E | 80 | 1,726 | 16.27 | 1,300 | 5,000 | 5,000 | 93 (5.39%) | 93× `HTTP 503`; p95>2s en 40u; corte 80u | N/A |
| **B6-N** | `GET /api/kardex` | N | 20 | 2,933 | 9.81 | 42 | 64 | 82 | 0 (0.00%) | — | **Sí** |
| **B6-P** | `GET /api/kardex` | P | 50 | 7,236 | 24.18 | 45 | 82 | 120 | 0 (0.00%) | — | **Sí** |
| **B6-E** | `GET /api/kardex` | E | 200 | 16,675 | 55.51 | 510 | 3,700 | 4,200 | 92 (0.55%) | Completó 200u (`92× HTTP 500`, `0.55%` err; p95>2s en 160u) | N/A |

### 3.2 Comparativa Bloque B: Docker Compose (`tests-antes`) vs Kubernetes (`tests-despues`)

| Prueba | p95 N (Docker → K8s) | p95 P (Docker → K8s) | RPS E (Docker → K8s) | Concurrencia / Corte E (Docker → K8s) | Cambio SLO (N/P) |
|---|---|---|---|---|---|
| **B1** | `26 → 26 ms` (0.0%) | `23 → 22 ms` (-4.3%) | `99.22 → 96.29` (-3.0%) | `200u (0%) → 200u (0%)` | Sí → **Sí** |
| **B2** | `56 → 54 ms` (-3.6%) | `80 → 67 ms` (-16.2%) | `43.20 → 65.62` (**+51.9%**) | `Corte 120u (5.29% 500) → 200u (0.00%)` | Sí → **Sí** |
| **B3** | `49 → 51 ms` (+4.1%) | `68 → 59 ms` (-13.2%) | `46.87 → 70.17` (**+49.7%**) | `Corte 120u (5.17% 500) → 200u (0.00%)` | Sí → **Sí** |
| **B4** | `230 → 210 ms` (-8.7%) | **`2,500 → 1,500 ms` (-40.0%)** | `15.64 → 22.47` (**+43.7%**) | `Corte 80u → Corte 120u (+40u)` | No (P) → **Sí (N y P)** |
| **B5** | `1,200 → 610 ms` (**-49.2%**) | `4,400 → 3,400 ms` (-22.7%) | `11.34 → 16.27` (**+43.5%**) | `Corte 60u → Corte 80u (+20u)` | No (P) → No (P, err `<1%`) |
| **B6** | `62 → 64 ms` (+3.2%) | `98 → 82 ms` (-16.3%) | `38.83 → 55.51` (**+43.0%**) | `Corte 120u (5.18% 500) → 200u (0.55%)` | Sí → **Sí** |

![Comparativa Bloque B Docker vs Kubernetes](./graficas/comparativa_bloque_b_antes_despues.png)

![Resumen Ejecutivo Bloque B en Kubernetes](./graficas/resumen_bloque_b.png)

**Análisis clave Bloque B:**
- Duplicar a **2 réplicas** `ms-productos`, `ms-inventario` y `api-gateway` (más `--max-connections=150` en `gateway-mysql`) **eliminó el colapso de lectura en `120u`**: `B2-E` y `B3-E` completaron los 300 s hasta `200u` con **`0.00%` errores** y `+50%` más RPS; `B6-E` también completó hasta `200u` (`0.55%` errores frente al corte de `5.18%` en Docker).
- En escrituras de inventario (`B4-P`), el balanceo en 2 Pods de `ms-inventario` y `ms-productos` redujo `p95` de `2,500 ms` a **`1,500 ms`**, logrando el cumplimiento del SLO con `+34.1%` RPS (`6,245` vs `4,651` movimientos en 5 min).
- En `B5-P` (`POST /api/traslados`), aunque el throughput creció `+45.9%` (`10.74 → 15.67 RPS`) y los errores bajaron de `1.56%` a `0.81%`, el `p95` (`3,400 ms`) sigue superando el umbral de `2,000 ms` porque todos los traslados compiten por bloqueos `FOR UPDATE` sobre dos filas en una sola instancia `inventario-mysql` para los mismos 50 `SKUS_GRANDES`.

---

## 4. Resultados Bloque C — Reportes y Notificaciones (`C1`–`C7`, 21 corridas)

### 4.1 Tabla consolidada Bloque C en Kubernetes (`tests-despues`)

| ID | Endpoint | Esc. | Usu. | Peticiones | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Errores | Desglose / Observación | Cumple |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| **C1-N** | `GET /api/dashboard` | N | 20 | 2,816 | 9.40 | 94 | 190 | 260 | 0 (0.00%) | — | **Sí** |
| **C1-P** | `GET /api/dashboard` | P | 50 | 6,606 | 22.03 | 240 | 580 | 730 | 0 (0.00%) | — | **Sí** |
| **C1-E** | `GET /api/dashboard` | E | 120 | 3,742 | 23.21 | 1,500 | 5,000 | 5,000 | 192 (5.13%) | 192× `HTTP 503`; p95>2s en 80u; corte 120u | N/A |
| **C2-N** | `GET /api/reportes/valorizacion` | N | 20 | 2,819 | 9.41 | 100 | 180 | 230 | 0 (0.00%) | — | **Sí** |
| **C2-P** | `GET /api/reportes/valorizacion` | P | 50 | 6,754 | 22.53 | 180 | 510 | 700 | 0 (0.00%) | — | **Sí** |
| **C2-E** | `GET /api/reportes/valorizacion` | E | 120 | 4,296 | 24.66 | 1,500 | 5,000 | 5,000 | 220 (5.12%) | 220× `HTTP 503`; p95>2s en 80u; corte 120u | N/A |
| **C3-N** | `GET /api/reportes/valorizacion?formato=csv` | N | 20 | 2,778 | 9.27 | 130 | 270 | 350 | 0 (0.00%) | — | **Sí** |
| **C3-P** | `GET /api/reportes/valorizacion?formato=csv` | P | 50 | 5,633 | 18.79 | 590 | 1,300 | 1,600 | 0 (0.00%) | **Pasa a CUMPLE** (`p95 < 2000 ms`) | **Sí** |
| **C3-E** | `GET /api/reportes/valorizacion?formato=csv` | E | 100 | 2,582 | 18.82 | 1,900 | 5,000 | 5,000 | 137 (5.31%) | 137× `HTTP 503`; p95>2s en 60u; corte 100u | N/A |
| **C4-N** | `GET /api/reportes/rotacion` | N | 20 | 2,836 | 9.46 | 100 | 220 | 290 | 0 (0.00%) | — | **Sí** |
| **C4-P** | `GET /api/reportes/rotacion` | P | 50 | 6,342 | 21.15 | 320 | 730 | 920 | 0 (0.00%) | — | **Sí** |
| **C4-E** | `GET /api/reportes/rotacion` | E | 100 | 2,758 | 21.03 | 990 | 5,000 | 5,000 | 151 (5.47%) | 151× `HTTP 503`; p95>2s en 60u; corte 100u | N/A |
| **C5-N** | `GET /api/reportes/stock-bajo` | N | 20 | 2,845 | 9.49 | 88 | 160 | 230 | 0 (0.00%) | — | **Sí** |
| **C5-P** | `GET /api/reportes/stock-bajo` | P | 50 | 6,701 | 22.35 | 200 | 520 | 700 | 0 (0.00%) | — | **Sí** |
| **C5-E** | `GET /api/reportes/stock-bajo` | E | 120 | 4,278 | 24.14 | 1,600 | 4,900 | 5,000 | 217 (5.07%) | 217× `HTTP 503`; p95>2s en 60u; corte 120u | N/A |
| **C6-N** | `POST /api/dispositivos` | N | 20 | 2,979 | 9.94 | 15 | 28 | 34 | 0 (0.00%) | — | **Sí** |
| **C6-P** | `POST /api/dispositivos` | P | 50 | 7,392 | 24.66 | 16 | 23 | 33 | 0 (0.00%) | — | **Sí** |
| **C6-E** | `POST /api/dispositivos` | E | 200 | 26,504 | 88.23 | 100 | 860 | 1,200 | 0 (0.00%) | Sin quiebre hasta 200u | N/A |
| **C7-N** | `GET /api/notificaciones?per_page=20` | N | 20 | 2,968 | 9.90 | 14 | 28 | 32 | 0 (0.00%) | — | **Sí** |
| **C7-P** | `GET /api/notificaciones?per_page=20` | P | 50 | 7,390 | 24.65 | 15 | 24 | 32 | 0 (0.00%) | — | **Sí** |
| **C7-E** | `GET /api/notificaciones?per_page=20` | E | 200 | 26,799 | 89.21 | 40 | 920 | 1,400 | 0 (0.00%) | Sin quiebre hasta 200u | N/A |

### 4.2 Comparativa Bloque C: Docker Compose (`tests-antes`) vs Kubernetes (`tests-despues`)

| Prueba | p95 N (Docker → K8s) | p95 P (Docker → K8s) | RPS P (Docker → K8s) | RPS E (Docker → K8s) | Corte E (Docker → K8s) |
|---|---|---|---|---|---|
| **C1** | `230 → 190 ms` (-17.4%) | **`1,500 → 580 ms` (-61.3%)** | `15.59 → 22.03` (+41.3%) | `16.59 → 23.21` (+39.9%) | `80u (500) → 120u (503)` |
| **C2** | `240 → 180 ms` (-25.0%) | **`1,400 → 510 ms` (-63.6%)** | `16.51 → 22.53` (+36.5%) | `17.29 → 24.66` (+42.6%) | `80u (500) → 120u (503)` |
| **C3** | `380 → 270 ms` (-28.9%) | **`2,600 (No) → 1,300 ms (Sí)` (-50.0%)** | `11.60 → 18.79` (**+62.0%**) | `12.23 → 18.82` (**+53.9%**) | `80u (500) → 100u (503)` |
| **C4** | `280 → 220 ms` (-21.4%) | **`1,800 → 730 ms` (-59.4%)** | `14.02 → 21.15` (+50.9%) | `14.90 → 21.03` (+41.1%) | `80u (500) → 100u (503)` |
| **C5** | `200 → 160 ms` (-20.0%) | **`1,200 → 520 ms` (-56.7%)** | `16.88 → 22.35` (+32.4%) | `17.72 → 24.14` (+36.2%) | `80u (500) → 120u (503)` |
| **C6** | `27 → 28 ms` (+3.7%) | `21 → 23 ms` (+9.5%) | `24.64 → 24.66` (+0.1%) | `99.30 → 88.23` (-11.1%) | `200u (0%) → 200u (0%)` |
| **C7** | `27 → 28 ms` (+3.7%) | `25 → 24 ms` (-4.0%) | `24.68 → 24.65` (-0.1%) | `99.31 → 89.21` (-10.2%) | `200u (0%) → 200u (0%)` |

![Comparativa Bloque C Docker vs Kubernetes](./graficas/comparativa_bloque_c_antes_despues.png)

![Resumen Ejecutivo Bloque C en Kubernetes](./graficas/resumen_bloque_c.png)

**Análisis clave Bloque C:**
- **100% de cumplimiento SLO (`14 / 14`)**: las 2 réplicas de `ms-reportes` y `ms-productos` recortaron la latencia `p95` en escenario Pico entre **`-50.0%` y `-63.6%`** en los 5 reportes (`C1–C5`), resolviendo por completo el fallo de `C3-P` (`2,600 → 1,300 ms`) e incrementando el RPS entre `+32%` y `+62%`.
- En estrés (`C1-E..C5-E`), además de ganar entre `+20u` y `+40u` de margen (`80u → 100u–120u`), desaparecieron por completo los errores `HTTP 500` de saturación de `gateway-mysql`: el límite pasa a manifestarse limpiamente como `HTTP 503` (timeout controlado de 5 s del Gateway hacia `ms-reportes`).
- En `C6-E` y `C7-E` (`ms-notificaciones`, 1 réplica con PVC local), el servicio mantuvo `0.00%` errores hasta `200u`, evidenciando en `p95` (`860–920 ms` vs `23 ms` en Docker) el costo de conmutación del plano de red Kubernetes (`kube-proxy`/`kindnet`) y las cotas de CPU en un nodo único bajo ~90 RPS sostenidos.

---

## 5. Resultados `MS-Proveedores` (`P01`–`P07`) y `MS-Compras` (`P08`–`P15`)

### 5.1 Tabla consolidada `MS-Proveedores` (`:30503` temporal, 2 réplicas)

| ID | Tipo / Modo | Perfil | Peticiones | RPS (Delta vs Docker) | p50 (ms) | p95 (ms) (Delta) | p99 (ms) | Max (ms) | Errores | Cumple |
|---|---|---|---:|---|---:|---|---:|---:|---:|---|
| **P01** | Carga (Solo) | 25u, 5/s, 5m | 3,755 | `12.55` (+1.2%) | 3 | `4` (+33.3%) | 5 | 62.6 | 0 (0.00%) | **Sí** |
| **P02** | Carga (Solo) | 30u, 5/s, 5m | 4,447 | `14.86` (-0.2%) | 3 | `15` (-6.2%) | 19 | 51.3 | 0 (0.00%) | **Sí** |
| **P03** | Carga (Solo) | 20u, 4/s, 5m | 3,387 | `11.32` (+0.1%) | 8 | `16` (0.0%) | 21 | 80.4 | 0 (0.00%) | **Sí** |
| **P04** | Carga (Solo) | 25u, 5/s, 5m | 5,269 | `17.61` (0.0%) | 3 | `15` (0.0%) | 18 | 67.2 | 0 (0.00%) | **Sí** |
| **P05** | Estrés (Solo) | 20→200u, 5m | 50,564 | `168.34` (-0.2%) | 3 | `5` (+25.0%) | 9 | 106.2 | 0 (0.00%) | N/A (0% err) |
| **P06** | Estrés (Solo) | 15→150u, 5m | 45,283 | `150.74` (-0.4%) | 13 | `52` (0.0%) | 1,200 | 3,762.2 | 0 (0.00%) | N/A (0% err) |
| **P07** | Soak (Solo) | 40u, 5/s, 15m | 21,557 | `23.98` (-0.4%) | 5 | `47` (+4.4%) | 55 | 127.1 | 0 (0.00%) | **Sí** (deriva `+0.47%`) |

### 5.2 Tabla consolidada `MS-Compras` (`:30504` temporal, 2 réplicas)

| ID | Tipo / Modo | Perfil | Peticiones | RPS (Delta vs Docker) | p50 (ms) | p95 (ms) (Delta) | p99 (ms) | Max (ms) | Errores | Cumple |
|---|---|---|---:|---|---:|---|---:|---:|---:|---|
| **P08** | Carga (Solo) | 20u, 5/s, 10m | 5,957 | `9.94` (0.0%) | 4 | `5` (0.0%) | 7 | 64.5 | 0 (0.00%) | **Sí** |
| **P09** | Carga (Solo) | 25u, 5/s, 10m | 8,500 | `14.18` (-0.6%) | 4 | `5` (0.0%) | 6 | 63.0 | 7 (0.08%) | **Sí** |
| **P10** | Carga (Solo) | 30u, 6/s, 5m | 8,880 | `29.67` (0.0%) | 2 | `4` (0.0%) | 5 | 63.8 | 0 (0.00%) | **Sí** |
| **P11** | Carga (Integrado) | 20u, 4/s, 10m | 8,766 | `14.62` (-0.3%) | 10 | `51` (+21.4%) | 100 | 2,394.1 | 1 (0.01%) | **Sí** |
| **P12** | Carga (Integrado) | 15u, 3/s, 10m | 4,968 | `8.28` (-0.1%) | 34 | `79` (+31.7%) | 660 | 2,691.4 | 5 (0.10%) | **Sí** |
| **P13** | Estrés (Solo) | 20→200u, 5m | 50,570 | `168.35` (-0.1%) | 5 | `7` (0.0%) | 14 | 116.8 | 0 (0.00%) | N/A (0% err) |
| **P14** | Estrés (Integrado) | 20→200u, 5m | **35,290** | **`117.39` (+10.7%)** | **320** (-30.4%) | **`1,400` (-6.7%)** | **3,100** | 4,880.7 | 0 (0.00%) | N/A (0% err) |
| **P15** | Soak (Solo) | 40u, 5/s, 60m | 89,157 | `24.77` (-0.1%) | 5 | `13` (+8.3%) | 17 | 116.5 | 2 (0.00%) | **Sí** (deriva `-4.60%`) |

![Comparativa Directa MS-Proveedores y MS-Compras Docker vs Kubernetes](./graficas/comparativa_proveedores_compras_antes_despues.png)

![Resumen MS-Proveedores en Kubernetes](./graficas/resumen_proveedores.png)

![Resumen MS-Compras en Kubernetes](./graficas/resumen_compras.png)

**Análisis clave `MS-Proveedores` y `MS-Compras`:**
- **`MS-Proveedores` (`5/5` SLO, `0.00%` errores en las `134,262` peticiones):** paridad virtual de latencia con Docker (`3–16 ms` en carga y `5 ms` en estrés de `200u`), confirmando que el paso por `NodePort` + `kube-proxy` agrega `< 1 ms` en régimen nominal. En `P07` (soak 15 min) la deriva de `p95` bajó incluso de `+1.45%` a **`+0.47%`**.
- **`MS-Compras` (`6/6` SLO, `212,088` peticiones):** el mayor salto ocurre en **`P14`** (estrés integrado con `FOR UPDATE` + HTTP a `ms-proveedores` + publicación `confirm_delivery` en RabbitMQ), donde las 2 réplicas de `ms-compras` y `ms-proveedores` elevaron las peticiones procesadas de `31,919` a **`35,290` (`+10.6%`)**, el throughput de `106.04` a **`117.39 RPS` (`+10.7%`)** y bajaron `p50` de `460` a **`320 ms` (`-30.4%`)** con **`0.00%` errores**. En **`P15`** (soak de 60 min) se mantuvieron `89,157` peticiones con `p95 = 13 ms`, deriva longitudinal de **`-4.60%`** y `0` fugas de memoria.

---

## 6. Telemetría de Recursos en Kubernetes y Salud Final (`estado_final_servicios.txt`)

- **Estabilidad de los 24 Pods tras `6h 11m`:** **0 reinicios (`RESTARTS = 0`)** en todos los Pods; uso del nodo `minikube` al cierre: `3.497 GiB / 4.5 GiB (77.7%)`.
- **Memoria estable post-corrida (`kubectl top pods`):**
  - `api-gateway`: `65 Mi` / `67 Mi` por réplica (pico `303 Mi` / `238 Mi` en Bloque C, muy debajo del límite `512 Mi`).
  - `ms-productos`: `45 Mi` / `46 Mi`; `ms-inventario`: `52 Mi` / `52 Mi`; `ms-reportes`: `58 Mi` / `60 Mi`; `ms-compras`: `98 Mi` / `100 Mi`; `ms-proveedores`: `48 Mi` / `40 Mi`; `ms-notificaciones`: `35 Mi`; `front-end`: `6 Mi` / `7 Mi`.
  - Bases MySQL 8.4: `188–256 Mi` (muy debajo del límite `512 Mi`); `rabbitmq`: `203 Mi` (límite `768 Mi`).
- **Colas RabbitMQ al cierre:** `q.inventario`, `q.reportes` y `q.notificaciones` en **`0` mensajes** con `1` consumidor activo cada una; `q.inventario.errores = 10,320` mensajes (SKUs sintéticos `LT-OC-*` de `P12` y `P14` enviados a DLX tras 3 intentos, superior a los `9,548` de Docker por el mayor volumen de órdenes procesado en `P14`).
- **Red restaurada:** `kubectl apply -f infra/k8s/service.yaml` devolvió los 6 microservicios y RabbitMQ a `ClusterIP`, conservando solo `front-end (:30080)` y `api-gateway (:30081)` como `NodePort`.

---

## 7. Conclusiones Comparativas (Docker Compose vs Kubernetes)

1. **Escalado horizontal efectivo sin tocar código de negocio:** desplegar en Kubernetes con `2` réplicas en los servicios stateless y `--max-connections=150` en `gateway-mysql` resolvió **2 de los 3 incumplimientos de SLO de Docker (`B4-P` y `C3-P`)**, elevando el cumplimiento global del **91.9% al 97.3%**, aumentando el volumen procesado en **`+10.1%`**, reduciendo los fallos en **`-21.7%`** y permitiendo que **`B2-E`, `B3-E` y `B6-E`** completaran la rampa hasta `200u`.
2. **Degradación controlada frente a fallos en cascada:** en los escenarios de estrés más pesados (`B4-E`, `C1-E..C5-E`), Kubernetes eliminó los errores internos `HTTP 500` por agotamiento del pool de `gateway-mysql`, absorbió entre `+36%` y `+54%` más RPS y respondió con `HTTP 503` controlado al superar el timeout de 5 s.
3. **Límites reales restantes:** el único SLO pendiente (`B5-P`, `p95=3,400 ms`) responde a la contención de bloqueos de fila (`FOR UPDATE`) sobre una sola base `inventario-mysql` y a la validación síncrona de SKUs contra `ms-productos`; para bajarlo bajo `2,000 ms` se requiere caché de metadatos de SKU en `ms-inventario` y/o particionamiento/optimización del bloqueo en traslados. Asimismo, en un clúster Kubernetes multi-nodo (producción) se elimina la competencia de CPU entre el plano de control y las cargas de trabajo que afectó el `p95` de `B1-E`/`C6-E`/`C7-E` a `200u` en Minikube de un solo nodo.

---

## 8. Índice de Artefactos (`pruebas/tests-despues/`)

- **Resumen ejecutivo:** [`pruebas/tests-despues/resumen.md`](./resumen.md)
- **Métricas consolidadas:** [`pruebas/tests-despues/metricas_consolidadas.json`](./metricas_consolidadas.json)
- **Scripts de gráficas:** [`generar_graficas.py`](./generar_graficas.py) · [`generar_comparativa.py`](./generar_comparativa.py)
- **Entorno y salud final:** [`entorno_ejecucion.json`](./entorno_ejecucion.json) · [`proveedores_compras/estado_final_servicios.txt`](./proveedores_compras/estado_final_servicios.txt)
- **Gráficas comparativas Docker vs K8s (4):** `graficas/comparativa_global_slo_antes_despues.png`, `graficas/comparativa_bloque_b_antes_despues.png`, `graficas/comparativa_bloque_c_antes_despues.png`, `graficas/comparativa_proveedores_compras_antes_despues.png`
- **Gráficas ejecutivas y por prueba en K8s (33):** `graficas/resumen_*.png`, `graficas/B1..B6_*.png`, `graficas/C1..C7_*.png`, `graficas/P01..P15_*.png`
- **Artefactos crudos por corrida (54 carpetas):** CSV (`_stats`, `_stats_history`, `_failures`, `_exceptions`), HTML interactivo de Locust, `_console.log` y `_k8s_stats.txt`.
