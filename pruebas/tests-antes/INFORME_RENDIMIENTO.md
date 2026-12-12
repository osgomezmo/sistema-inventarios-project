# Informe Final de Rendimiento — Sistema de Gestión de Inventarios (Microservicios)

**Fecha del informe:** 11 de diciembre de 2026  
**Versión evaluada:** Commit `9edfa48` (`Merge pull request #18 from osgomezmo/daniel`)  
**Herramienta:** Locust `2.47.0` (`--headless`) · Python `3.14.4` · Docker Compose `v5.7.0`  
**Cobertura total:** **54 corridas secuenciales** (`Bloque B`: 18, `Bloque C`: 21, `MS-Proveedores`: 7, `MS-Compras`: 8) · **574,924 peticiones HTTP procesadas** · **33 gráficas generadas** en [`./graficas/`](./graficas/)

---

## 1. Resumen Ejecutivo

Se ejecutó la campaña completa de evaluación de rendimiento sobre la pila de **8 módulos aplicacionales + RabbitMQ + 6 bases MySQL 8.4** desplegada en `192.168.11.186` mediante Docker Compose. Las **54 corridas** se ejecutaron de manera estrictamente secuencial entre el `2026-12-10T21:53:09-05:00` y el `2026-12-11T03:47:44-05:00`, respetando íntegramente los perfiles de concurrencia y duraciones por defecto (incluyendo la prueba soak de 15 min `P07` y la de 60 min `P15`).

### Indicadores globales de la campaña

| Indicador | Resultado observado |
|---|---|
| **Corridas ejecutadas** | **54 / 54** (100% completadas con artefactos CSV, HTML, consola y `docker stats`) |
| **Volumen total de peticiones** | **574,924** peticiones (`1,706` fallos totales = **0.297%** tasa global de error) |
| **Cumplimiento en pruebas de Carga / Normal / Pico / Soak** | **34 / 37 (91.9%) CUMPLE SLO** (`B1..B6` N/P: 10/12, `C1..C7` N/P: 13/14, `MS-Proveedores`: 5/5, `MS-Compras`: 6/6) |
| **Incumplimientos de SLO identificados (3 / 37)** | `B4-P` (`POST /api/movimientos`, p95 `2500 ms`), `B5-P` (`POST /api/traslados`, p95 `4400 ms` y `1.56%` `HTTP 503`) y `C3-P` (`GET /api/reportes/valorizacion?formato=csv`, p95 `2600 ms`) |
| **Resistencia en Estrés (17 corridas)** | **7/17 sin quiebre** hasta 150–200u (`B1-E`, `C6-E`, `C7-E`, `P05`, `P06`, `P13`, `P14`); **10/17 alcanzaron punto de quiebre** (`C3-E` en 40u; `C1,C2,C4,C5` en 60u; `B4,B5` latencia >2s en 20u y corte HTTP 5xx en 60–80u; `B2,B3,B6` en 120u por `HTTP 500`) |
| **Estabilidad Soak (`P07` 15m y `P15` 60m)** | **0% de fuga de memoria**; deriva de p95 primer 20% vs último 20%: **+1.45%** en `P07` y **-5.60%** en `P15` (límite `< 20%`) |
| **Salud final de servicios** | **9 / 9 servicios HTTP 200** tras las 54 corridas; colas principales RabbitMQ en `0` mensajes (`q.inventario.errores = 9,548` por SKUs sintéticos `LT-OC-*` rechazados intencionalmente tras 3 intentos en `P12+P14`) |

![Resumen Global de Rendimiento y Cumplimiento de SLOs](./graficas/resumen_global_slo.png)

---

## 2. Revisión Documental (`docs/`), Requisitos No Funcionales (SLOs) y Discrepancias Verificadas

### 2.1 Revisión de entregas en `docs/`

| Documento | Alcance y contenido verificado | Criterios aplicables a rendimiento y Entrega 4 |
|---|---|---|
| `docs/Proyecto_ISW2_Sistema_Gestion_Inventarios_Microservicios-2.docx` | Enunciado oficial del proyecto (4 entregas: E1 28/sep 20%, E2 26/oct 20%, E3 23/nov 25%, E4 12/dic 35%). | Sección 5.5 y Tabla 9: exige **≥ 15 pruebas de rendimiento por integrante**, registro de `p50`, `p95`, `p99`, RPS y tasa de error, **comparación antes/después de optimizaciones**, arquitectura final, manual de instalación, documentación de API y bitácoras de IA. |
| `docs/Entrega_1_Proyecto_ISW2_Sistema_Gestion_Inventarios.docx` | Análisis comparativo (Odoo, ERPNext, Zoho), caso de estudio (supermercado mediano; excluye POS, facturación, contabilidad y lotes), **14 RF (`RF01–RF14`)**, **20 RNF (`RNF01–RNF20`)** y justificación DDD (6 microservicios + API Gateway propio en Laravel). | Establece `RNF07` (`p95 < 2 s` bajo carga normal/pico), tolerancia a fallos mediante mensajería asíncrona y requisitos de observabilidad. |
| `docs/Entrega_2_Proyecto_ISW2_Sistema_Gestion_Inventarios.docx` y `docs/Entrega_2_borrador.md` | Arquitectura lógica, contratos API en tablas, modelos ER (Chen), y arquitectura de eventos RabbitMQ (exchange topic `inventario.eventos`, 5 eventos, idempotencia, colas quorum `x-delivery-limit: 3` y DLX). | El borrador conserva el **Paso 5** (Docker/Kubernetes) y el **Paso 6** (plan de pruebas Locust con escenarios Normal, Pico y Estrés, `p95 < 2 s` y `< 1%` de error). |
| `pruebas/locust/proveedores_compras/README.md` (taller `locust_test.pdf`) | Suite específica de `MS-Proveedores` (`P01–P07`) y `MS-Compras` (`P08–P15`) en las tres tipologías de `locust_test.pdf`: Carga, Estrés y Capacidad (Soak). | Define SLOs específicos por prueba directa (sin gateway): `p95` entre `300 ms` y `1500 ms`, deriva soak `< 20%` y tasa de error `< 1%` (`< 0.5%` en `P15`, `0%` desviación en `P10`). |

### 2.2 Umbrales de rendimiento y criterios de aprobación (SLOs)

1. **Bloques Core por API Gateway (`Bloque B`: `B1–B6` y `Bloque C`: `C1–C7`, 39 corridas):**
   - **Normal (`N`)**: `20` usuarios, rampa `5 u/s`, duración `5 min`, pausa `1–3 s`. **SLO:** `p95 < 2000 ms` y error `< 1.0 %` (cualquier respuesta distinta a la esperada, incluido `409`, cuenta como error).
   - **Pico (`P`)**: `50` usuarios, rampa `10 u/s`, duración `5 min`, pausa `1–3 s`. **SLO:** `p95 < 2000 ms` y error `< 1.0 %`.
   - **Estrés (`E`)**: rampa escalonada (`forma_estres.py`, `LoadTestShape`) de `20` a `200` usuarios (`+20` cada `30 s`), pausa `0.5–1.5 s`, corte automático al completar 200 usuarios o cuando los errores acumulados superan `5.0 %`. Se reporta el **punto de quiebre** (primer nivel donde `p95 > 2000 ms` durante 5 muestras consecutivas o errores acumulados `> 5.0 %`).

2. **Suites directas (`MS-Proveedores`: `P01–P07` y `MS-Compras`: `P08–P15`, 15 corridas):**
   - **`MS-Proveedores` (`:5003`):** `P01` (`p95 < 300 ms`), `P02` (`p95 < 500 ms`), `P03` (`p95 < 600 ms`), `P04` (`p95 < 500 ms`), `P07` soak (`p95 < 700 ms`, deriva `< 20 %`, error `< 1 %`); `P05` y `P06` estrés con corte `> 5 %` errores.
   - **`MS-Compras` (`:5004`):** `P08` (`p95 < 500 ms`), `P09` (`p95 < 600 ms`), `P10` (`p95 < 300 ms`, `0 %` desviación), `P11` (`p95 < 1200 ms`), `P12` (`p95 < 1500 ms`), `P15` soak (`p95 < 1000 ms`, deriva `< 20 %`, error `< 0.5 %`); `P13` y `P14` estrés con corte `> 5 %` errores.

### 2.3 Discrepancias verificadas entre `docs/` y la implementación real

1. **Recuperación de contraseña (`RF08` / Tabla 5 de Entrega 2):** los endpoints `POST /api/auth/password/recuperar` y `POST /api/auth/password/restablecer` y la entidad `RecuperacionContraseña` **no existen** en `gateway/routes/api.php` ni `AuthController.php` (confirmado explícitamente por comentario en `front-end/src/paginas/Ingreso.tsx`).
2. **Organización real de las pruebas Locust:** `docs/Entrega_2_borrador.md` (Paso 6) proponía `Bloque A (A1–A5)`, `Bloque B (B1–B5)` y `Bloque C (C1–C5)` con 3 repeticiones por escenario. En el código real: **no existe `bloque_a.py`**; `bloque_b.py` implementa `B1–B6` (incluyendo `B1=auth/me` y `B2=productos`); `bloque_c.py` implementa `C1–C7` (reportes y notificaciones); y `proveedores` + `compras` tienen su suite dedicada `P01–P15` contra puertos directos `:5003` y `:5004`, incluyendo pruebas Soak (`P07`, `P15`), ejecutando una corrida formal por escenario (25 min–60 min en Soak).
3. **Persistencia de `MS-Notificaciones`:** `Entrega 2` (Tabla 1 y sección 3.2) especifica `Firebase (Firestore)`, pero en `docker-compose.yml` el servicio corre por defecto con `STORAGE_DRIVER=local` (archivo `/app/.data/db.json` en volumen `ms_notificaciones_data`) y `PUSH_DRIVER=console`.
4. **Orquestación Kubernetes (`RNF04` / `RNF06`):** aunque el enunciado exige Kubernetes, `infra/k8s/` contiene únicamente manifiestos parciales (`rabbitmq.yaml`, `db-reportes.yaml`, `ms-reportes.yaml`, `ms-notificaciones.yaml`, `kustomization.yaml`), operando la pila completa en `docker-compose.yml`.
5. **Paginación de catálogo en `MS-Reportes`:** `productos_client.py` consulta únicamente `GET /productos?per_page=100` (página 1), dejando sin enriquecimiento de nombre/categoría los SKUs que superen los primeros 100 registros (caso observado sobre los 2000 SKUs `LT-0001..LT-2000`).
6. **Exposición de puertos y configuración de workers:** en `192.168.11.186` los microservicios están accesibles en `:5001..:5006` para pruebas directas. Además, `MS-Productos`, `MS-Inventario` y `MS-Reportes` ejecutan Gunicorn con **1 solo worker**, `api-gateway-mysql` y `ms-proveedores-mysql` fijan `--max-connections=50`, mientras `MS-Compras` corre con `--workers 2 --threads 4`.
7. **Perfil efectivo de `P14`:** tanto el docstring de `p14_estres_escrituras.py` como `README.md` indican `15->120u (+15/30s)`, pero la clase `FormaEstresEscalonada` heredada de `common.py` aplicó el perfil por defecto `20->200u (+20/30s)` durante la corrida real (registrado y verificado en `P14_stats_history.csv`).

---

## 3. Arquitectura Verificada del Sistema (8 Módulos + RabbitMQ)

| Módulo / Contenedor | Stack y servidor web | Puerto (`192.168.11.186`) | Persistencia / BD | Endpoints clave | Dependencias síncronas y mensajería RabbitMQ |
|---|---|---|---|---|---|
| **`front-end`** (`front-end-app`) | React 19 + TypeScript + Vite + Three.js, Nginx | `:80` | N/A | `GET /salud`, proxy `/api/` -> Gateway | Proxy HTTP síncrono hacia `api-gateway`. |
| **`gateway`** (`api-gateway-app`) | PHP 8.3 + Laravel 13 + Apache + Sanctum | `:8000` | MySQL 8.4 (`api-gateway-mysql`, `--max-connections=50`) | `GET /up`, `POST /api/auth/login` (`5/min`), `GET /api/auth/me`, CRUD `/usuarios`, `/roles`, enrutamiento `/api/*`, composición `GET /api/productos?id_proveedor=` | Valida Sanctum y RBAC (`admin`, `jefe_bodega`, `compras`, `gerente`); inyecta `SERVICE_TOKEN`, `X-User-Id`, `X-User-Role`, `X-Correlation-Id`. |
| **`MS-Productos`** (`ms-productos-app`) | Python 3.12 + Flask 3.1 + Gunicorn (**1 worker**) | `:5001` -> `:5000` | MySQL 8.4 (`ms-productos-mysql`, `ms_productos`) | `GET /health`, `/categorias`, `/productos` (filtros `q`, `id_categoria`, `estado`, `precio_min/max`, `skus`), `/productos/sku/{sku}` | Solo `SERVICE_TOKEN`. Sin RabbitMQ ni llamadas salientes. |
| **`MS-Inventario`** (`ms-inventario-app` + `ms-inventario-consumidor`) | Python 3.12 + Flask 3.1 + Gunicorn (**1 worker**) + `pika` | `:5002` -> `:5000` | MySQL 8.4 (`ms-inventario-mysql`, `ms_inventario`) | `GET /health`, `/bodegas`, `/stock`, `/stock/{sku}`, `POST /movimientos`, `GET /kardex` (máx 5000), `POST /traslados`, `/devoluciones-cliente` | Síncrono a `ms-productos` (`/productos/sku/{sku}`). **Publica** `MovimientoRegistrado` y `StockBajoUmbral`. **Consume** `q.inventario` (`MercanciaRecibida`, `DevolucionProveedorRegistrada`) con idempotencia en `eventos_procesados` y DLX tras `x-acquired-count >= 3`. |
| **`MS-Proveedores`** (`ms-proveedores-app`) | Node.js 24 + Express 4.21 (`mysql2` pool `10`) | `:5003` -> `:3001` | MySQL 8.4 (`ms-proveedores-mysql`, `proveedores`, `--max-connections=50`) | `GET /health`, `/health/ready`, `/proveedores` (NIT DIAN único), `/{id}/contactos`, `/{id}/productos`, `/{id}/activar`, `/{id}/inactivar` | Valida `SERVICE_TOKEN` + RBAC por `X-User-Role`. Sin RabbitMQ. |
| **`MS-Compras`** (`ms-compras-app`) | Python 3.12 + Flask 3.1 + Gunicorn (**2 workers, 4 threads**) + `pika` | `:5004` -> `:5000` | MySQL 8.4 (`ms-compras-mysql`, `mscompras`, `DB_POOL_SIZE=5`) | `GET /health`, `/health/ready`, `/ordenes-compra` (CRUD, `/aprobar`, `/anular`, `/recepciones`, `/devoluciones`), `/devoluciones-proveedor` | Síncrono a `ms-proveedores` (`GET /proveedores/{id}`). **Publica dentro de transacción** (`confirm_delivery=True`, devuelve `503` si RabbitMQ falla): `OrdenCompraActualizada`, `MercanciaRecibida`, `DevolucionProveedorRegistrada`. |
| **`MS-Reportes`** (`ms-reportes-app` + `ms-reportes-consumidor`) | Python 3.12 + Flask 3.1 + Gunicorn (**1 worker**) + `reportlab` + `pika` | `:5005` -> `:5000` | MySQL 8.4 (`db_reportes`, `ms_reportes`) | `GET /health`, `/dashboard`, `/reportes/valorizacion` (`json`/`csv`/`pdf`), `/reportes/rotacion`, `/reportes/stock-bajo` | Síncrono a `ms-productos` (`/categorias?per_page=100`, `/productos?per_page=100`). **Consume** `q.reportes` (`MovimientoRegistrado`, `OrdenCompraActualizada`, `StockBajoUmbral`) con idempotencia en `evento_procesado`. |
| **`MS-Notificaciones`** (`ms-notificaciones-app`) | Node.js 24 + Express 4.21 + `amqplib` + `firebase-admin` | `:5006` -> `:5006` | JSON local (`/app/.data/db.json`) por defecto (`STORAGE_DRIVER=local`) | `GET /health`, `POST /dispositivos`, `DELETE /dispositivos/{id}`, `GET /notificaciones`, `POST /notificaciones/{id}/leida` | **Consume** `StockBajoUmbral` de `q.notificaciones` en el mismo proceso, deduplica por `(rol, sku, bodega)` e idempotencia en `eventos_procesados`, notificando a `compras` y `jefe_bodega`. |
| **`RabbitMQ`** (`rabbitmq-inventario`) | RabbitMQ 4 Management | `:5672`, `:15672` | Colas quorum durables | Exchange topic `inventario.eventos`, direct `inventario.errores` | Colas `q.inventario`, `q.reportes`, `q.notificaciones` (`x-delivery-limit: 3`) con DLX hacia `q.<servicio>.errores`. |

---

## 4. Metodología y Entorno de Ejecución

### 4.1 Hardware, software y estado inicial (`entorno_ejecucion.json`)

| Componente | Especificación verificada |
|---|---|
| **Inicio / Fin de campaña** | `2026-12-10T21:53:09-05:00` — `2026-12-11T03:47:44-05:00` (~5h 54m secuenciales) |
| **Versión de código** | Commit `9edfa48e5ac370080dd4a7a1388e755fc5740c73` (`9edfa48`, `2026-11-22 18:24:03 -0500`) |
| **Host y SO** | Linux `hernandezandres` `7.0.0-43-generic` (Ubuntu x86_64) |
| **CPU** | Intel Core i3-N305 (8 núcleos, 1 hilo/núcleo, hasta 3800 MHz) |
| **Memoria** | 6.9 GiB RAM (2.4 GiB disponibles en línea base) + 4.0 GiB Swap |
| **Contenedores** | Docker `29.9.3` / Compose `v5.7.0` — 17 contenedores activos (`Up 6 hours` al finalizar, 0 caídas/reinicios) |
| **Stack de pruebas** | Locust `2.47.0`, Python `3.14.4`, `requests 2.34.2`, `pandas 3.1.2`, `matplotlib 3.11.2`, `seaborn 0.13.2` |
| **Datos de prueba Core** | `preparar_datos.py`: usuario `lt.jefe@ejemplo.invalid` (`jefe_bodega`, token único), 20 categorías, 2000 productos `LT-0001..LT-2000`, 3 bodegas `LT-B1..LT-B3`, 2050 saldos. Limpiados al concluir Bloque B con `limpiar_datos.py` (`0` filas residuales). |

### 4.2 Orden secuencial y limpieza entre bloques

1. **Bloque C (`C1..C7`, 21 corridas):** ejecutado primero sobre estado limpio de reportes/notificaciones (`C6` revoca dispositivos en `test_stop`).
2. **Bloque B (`B1..B6`, 18 corridas):** lecturas (`B1, B2, B3`) primero, luego escrituras (`B4, B5`) y `B6` al final (verificando `200` movimientos en kardex `LT-0001`, muy por debajo del tope de 5000). Limpieza completa con `limpiar_datos.py`.
3. **`MS-Proveedores` (`P01..P07`, 7 corridas):** `P01 -> P05 -> P02 -> P03 -> P04 -> P06 -> P07`. Al finalizar, las 4 semillas `1..4` permanecieron `ACTIVO` (`16,158` proveedores totales en BD).
4. **`MS-Compras` (`P08..P15`, 8 corridas):** `P08 -> P09 -> P10 -> P13` (Solo) `-> P11 -> P12 -> P14` (Integrado) `-> P15` (Soak 60 min por defecto en modo Solo `LT_INCLUIR_ESCRITURAS=0`).

### 4.3 Estado final de servicios y colas (`estado_final_servicios.txt`)

Al concluir las 54 corridas (`2026-12-11T03:47:44-05:00`), los **9 servicios** respondieron **HTTP 200** (`/salud`, `/up`, `/health`, `/health/ready`, `:15672/api/queues`). En RabbitMQ las colas operativas (`q.inventario`, `q.notificaciones`, `q.reportes`) cerraron con **`msgs=0`** y `consumers=1` cada una; las colas de error `q.notificaciones.errores` y `q.reportes.errores` cerraron en **`0`**, mientras `q.inventario.errores` acumuló **`9,548` mensajes** correspondientes a eventos de `P12` y `P14` cuyos SKUs sintéticos (`LT-OC-*`) no existían en `ms-productos` y fueron correctamente enviados al DLX tras agotar `x-delivery-limit: 3`.

---

## 5. Resultados Bloque B — Operaciones Core e Inventario (`B1`–`B6`, 18 corridas)

### 5.1 Tabla consolidada Bloque B (criterio N y P: `p95 < 2000 ms`, error `< 1.0 %`)

| ID | Endpoint | Esc. | Usu. | Peticiones | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Errores | Desglose / Quiebre | Cumple |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| **B1-N** | `GET /api/auth/me` | N | 20 | 2,968 | 9.92 | 12 | 26 | 30 | 0 (0.00%) | — | **Sí** |
| **B1-P** | `GET /api/auth/me` | P | 50 | 7,382 | 24.67 | 12 | 23 | 30 | 0 (0.00%) | — | **Sí** |
| **B1-E** | `GET /api/auth/me` | E | 200 | 29,804 | 99.22 | 13 | 19 | 36 | 0 (0.00%) | Sin quiebre hasta 200u | N/A |
| **B2-N** | `GET /api/productos?q=` | N | 20 | 2,922 | 9.77 | 33 | 56 | 73 | 0 (0.00%) | — | **Sí** |
| **B2-P** | `GET /api/productos?q=` | P | 50 | 7,240 | 24.19 | 38 | 80 | 120 | 0 (0.00%) | — | **Sí** |
| **B2-E** | `GET /api/productos?q=` | E | 120 | 6,919 | 43.20 | 350 | 1,000 | 1,100 | 366 (5.29%) | 366× `HTTP 500`; 1er err 100u; quiebre 120u | N/A |
| **B3-N** | `GET /api/stock/{sku}` | N | 20 | 2,943 | 9.83 | 31 | 49 | 63 | 0 (0.00%) | — | **Sí** |
| **B3-P** | `GET /api/stock/{sku}` | P | 50 | 7,238 | 24.18 | 34 | 68 | 100 | 0 (0.00%) | — | **Sí** |
| **B3-E** | `GET /api/stock/{sku}` | E | 120 | 8,071 | 46.87 | 420 | 940 | 1,000 | 417 (5.17%) | 417× `HTTP 500`; 1er err 100u; quiebre 120u | N/A |
| **B4-N** | `POST /api/movimientos` | N | 20 | 2,812 | 9.39 | 91 | 230 | 970 | 0 (0.00%) | — | **Sí** |
| **B4-P** | `POST /api/movimientos` | P | 50 | 4,651 | 15.54 | 1,000 | 2,500 | 3,100 | 0 (0.00%) | `p95 > 2000 ms` | **No** |
| **B4-E** | `POST /api/movimientos` | E | 80 | 1,424 | 15.64 | 1,400 | 3,700 | 5,000 | 78 (5.48%) | 67× `500`, 11× `503`; p95>2s desde 20u; corte 80u | N/A |
| **B5-N** | `POST /api/traslados` | N | 20 | 2,592 | 8.66 | 170 | 1,200 | 2,400 | 0 (0.00%) | — | **Sí** |
| **B5-P** | `POST /api/traslados` | P | 50 | 3,215 | 10.74 | 2,300 | 4,400 | 5,000 | 50 (1.56%) | 50× `HTTP 503`; `p95 > 2000 ms` y `err > 1%` | **No** |
| **B5-E** | `POST /api/traslados` | E | 60 | 862 | 11.34 | 2,200 | 5,000 | 6,400 | 55 (6.38%) | 40× `503`, 15× `500`; p95>2s desde 20u; corte 60u | N/A |
| **B6-N** | `GET /api/kardex` | N | 20 | 2,935 | 9.81 | 36 | 62 | 83 | 0 (0.00%) | — | **Sí** |
| **B6-P** | `GET /api/kardex` | P | 50 | 7,198 | 24.05 | 45 | 98 | 150 | 0 (0.00%) | — | **Sí** |
| **B6-E** | `GET /api/kardex` | E | 120 | 5,872 | 38.83 | 420 | 1,200 | 1,300 | 304 (5.18%) | 304× `HTTP 500`; 1er err 100u; quiebre 120u | N/A |

### 5.2 Comparativa Bloque B actual (`9edfa48`) vs línea base (`pruebas/resultados/`, `3b9f076`)

| Prueba | p95 N (21/11 -> Actual) | p95 P (21/11 -> Actual) | Err P (21/11 -> Actual) | Quiebre E (21/11 -> Actual) |
|---|---|---|---|---|
| **B1** | `41 -> 26 ms` (-36.6%) | `39 -> 23 ms` (-41.0%) | `0.00% -> 0.00%` | Sin quiebre (`200u -> 200u`) |
| **B2** | `150 -> 56 ms` (-62.7%) | `510 -> 80 ms` (-84.3%) | `0.00% -> 0.00%` | `120u -> 120u` (1er err `80u -> 100u`) |
| **B3** | `130 -> 49 ms` (-62.3%) | `360 -> 68 ms` (-81.1%) | `0.00% -> 0.00%` | `100u -> 120u` (+20u margen) |
| **B4** | `770 -> 230 ms` (-70.1%) | `5,000 -> 2,500 ms` (-50.0%) | `8.21% -> 0.00%` | Corte `80u -> 80u` (latencia >2s en 20u) |
| **B5** | `2,200 (No) -> 1,200 ms (Sí)` | `2,300 -> 4,400 ms` (+91.3%) | `1.68% -> 1.56%` | `60u -> 60u` |
| **B6** | `69 -> 62 ms` (-10.1%) | `100 -> 98 ms` (-2.0%) | `0.00% -> 0.00%` | `120u -> 120u` |

Las mejoras de latencia en `B1–B4` y el paso de `B5-N` a **CUMPLE** elevaron la tasa de aprobación de **9/12 (75.0%)** el 21/11 a **10/12 (83.3%)** en la corrida actual (cabe notar que entre `3b9f076` y `9edfa48` el código de los servicios no cambió; la diferencia responde al mayor IPC mononúcleo del `i3-N305` hasta `3.8 GHz` frente al `Ryzen 7 5700U`, mientras `B5-P` acentuó la contención de locks InnoDB en traslados concurrentes).

![Resumen Ejecutivo Bloque B](./graficas/resumen_bloque_b.png)

### 5.3 Análisis individual por prueba (`B1`–`B6`)

#### `B1` — Autenticación actual (`GET /api/auth/me`)
![B1 Auth Me](./graficas/B1_auth_me.png)
- **Comportamiento:** `B1` ejercita exclusivamente `api-gateway-app` (Laravel + Sanctum + `api-gateway-mysql`). Cumple el SLO con amplio margen en `N` (`p95=26 ms`, `9.92 RPS`) y `P` (`p95=23 ms`, `24.67 RPS`), y en `E` escala linealmente hasta **200 usuarios** (`99.22 RPS`, `p95=19 ms`, `0.00%` errores). Consumo pico en `B1-E`: `api-gateway-app` `69.2% CPU / 181.5 MiB` (subiendo a `379.8 MiB` post-run con 150 PIDs Apache) y `api-gateway-mysql` `10.4% CPU / 246.9 MiB`. El `max_ms` de `29,939 ms` corresponde a una cola puntual en la rampa de 200u sin provocar errores.

#### `B2` — Búsqueda de productos (`GET /api/productos?q=`)
![B2 Productos](./graficas/B2_productos.png)
- **Comportamiento:** Atraviesa `api-gateway` -> `ms-productos` (Gunicorn 1 worker) -> `ms-productos-mysql` (consultas `LIKE` sobre 2000 SKUs). En `N` (`p95=56 ms`) y `P` (`p95=80 ms`) cumple con `0%` errores. En `E`, las primeras fallas `HTTP 500` aparecen a los **100 usuarios** y se detiene a los **120 usuarios** (`366` errores `HTTP 500`, `5.29%`), con `ms-productos-app` al `69.8% CPU` y `api-gateway-app` al `57.7% CPU`. Al saturarse el único worker de `ms-productos`, Laravel retiene conexiones hacia `gateway-mysql` (`--max-connections=50`) hasta provocar `HTTP 500`.

#### `B3` — Consulta de stock por SKU (`GET /api/stock/{sku}`)
![B3 Stock SKU](./graficas/B3_stock_sku.png)
- **Comportamiento:** Consulta agregada por SKU sobre `api-gateway` -> `ms-inventario` (Gunicorn 1 worker) -> `ms-inventario-mysql`. En `N` (`p95=49 ms`, `9.83 RPS`) y `P` (`p95=68 ms`, `24.18 RPS`) responde con excelente holgura. En `E`, `ms-inventario-app` alcanza `75.7% CPU` (`ms-inventario-mysql` `25.3% CPU`), produciendo primeros errores a `100u` y corte en `120u` con `417` errores `HTTP 500` (`5.17%`), patrón idéntico al cuello de botella de worker único observado en `B2`.

#### `B4` — Salida de inventario (`POST /api/movimientos`)
![B4 Movimientos](./graficas/B4_movimientos.png)
- **Comportamiento:** Operación más compleja del flujo de escritura: `api-gateway` -> `ms-inventario` -> llamada HTTP síncrona `GET /productos/sku/{sku}` a `ms-productos` -> transacción MySQL `FOR UPDATE` sobre `SKUS_GRANDES` (`LT-0001..0050`) -> publicación RabbitMQ (`MovimientoRegistrado`, `StockBajoUmbral`). Cumple en `N` (`p95=230 ms`, `0%` err), pero **NO cumple en `P`** (`p95=2,500 ms` > `2,000 ms`, `15.54 RPS`, `0%` err). En `E`, la latencia supera `2,000 ms` desde **20 usuarios** (`19s`) y corta en **80 usuarios** (`5.48%` errores: `67× HTTP 500` + `11× HTTP 503`), limitado por la serialización en el único worker de `ms-inventario` + espera síncrona a `ms-productos`.

#### `B5` — Traslado entre bodegas (`POST /api/traslados`)
![B5 Traslados](./graficas/B5_traslados.png)
- **Comportamiento:** Ejecuta validación síncrona contra `ms-productos` y bloqueo transaccional doble (origen y destino alternando `LT-B1<->LT-B2`) en `ms-inventario-mysql`, más publicación en RabbitMQ. En `N` cumple (`p95=1,200 ms`, `8.66 RPS`, `0%` err), pero **NO cumple en `P`** (`p95=4,400 ms`, `10.74 RPS`, **`1.56%` errores: `50× HTTP 503`** por timeouts internos Gateway -> `ms-inventario`). En `E` quiebra desde el primer escalón (**20 usuarios** por latencia >2s a los `3s`) y corta en **60 usuarios** (`6.38%` errores: `40× HTTP 503` + `15× HTTP 500`), con `ms-reportes-consumidor` consumiendo `37.9% CPU` en paralelo al procesar los eventos publicados.

#### `B6` — Consulta de kardex diario (`GET /api/kardex`)
![B6 Kardex](./graficas/B6_kardex.png)
- **Comportamiento:** Lectura filtrada por rango de fecha y SKU `LT-0001` en `LT-B1` (ejecutada tras `B4+B5`, con ~200 movimientos del día, muy inferior al límite de 5000). En `N` (`p95=62 ms`) y `P` (`p95=98 ms`, `24.05 RPS`) exhibe excelente desempeño sin errores. En `E` mantiene `p95=1,200 ms` hasta saturar el único worker de `ms-inventario` (`78.1% CPU`) y `api-gateway-mysql` (`13.4% CPU`), cortando en **120 usuarios** con `304× HTTP 500` (`5.18%`).

---

## 6. Resultados Bloque C — Reportes y Notificaciones (`C1`–`C7`, 21 corridas)

### 6.1 Tabla consolidada Bloque C (criterio N y P: `p95 < 2000 ms`, error `< 1.0 %`)

| ID | Endpoint | Esc. | Usu. | Peticiones | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Errores | Desglose / Quiebre | Cumple |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| **C1-N** | `GET /api/dashboard` | N | 20 | 2,820 | 9.41 | 97 | 230 | 340 | 0 (0.00%) | — | **Sí** |
| **C1-P** | `GET /api/dashboard` | P | 50 | 4,675 | 15.59 | 1,200 | 1,500 | 1,700 | 0 (0.00%) | — | **Sí** |
| **C1-E** | `GET /api/dashboard` | E | 80 | 1,577 | 16.59 | 1,500 | 3,000 | 3,900 | 83 (5.26%) | 83× `HTTP 500`; p95>2s en 60u; corte 80u | N/A |
| **C2-N** | `GET /api/reportes/valorizacion` | N | 20 | 2,867 | 9.57 | 100 | 240 | 330 | 0 (0.00%) | — | **Sí** |
| **C2-P** | `GET /api/reportes/valorizacion` | P | 50 | 4,950 | 16.51 | 1,000 | 1,400 | 1,600 | 0 (0.00%) | — | **Sí** |
| **C2-E** | `GET /api/reportes/valorizacion` | E | 80 | 1,662 | 17.29 | 1,400 | 2,900 | 3,600 | 91 (5.48%) | 91× `HTTP 500`; p95>2s en 60u; corte 80u | N/A |
| **C3-N** | `GET /api/reportes/valorizacion?formato=csv` | N | 20 | 2,714 | 9.05 | 170 | 380 | 470 | 0 (0.00%) | — | **Sí** |
| **C3-P** | `GET /api/reportes/valorizacion?formato=csv` | P | 50 | 3,477 | 11.60 | 2,300 | 2,600 | 2,800 | 0 (0.00%) | `p95 > 2000 ms` | **No** |
| **C3-E** | `GET /api/reportes/valorizacion?formato=csv` | E | 80 | 1,126 | 12.23 | 2,400 | 4,200 | 5,500 | 62 (5.51%) | 62× `HTTP 500`; p95>2s en 40u; 1er err 60u; corte 80u | N/A |
| **C4-N** | `GET /api/reportes/rotacion` | N | 20 | 2,816 | 9.39 | 120 | 280 | 370 | 0 (0.00%) | — | **Sí** |
| **C4-P** | `GET /api/reportes/rotacion` | P | 50 | 4,205 | 14.02 | 1,600 | 1,800 | 2,000 | 0 (0.00%) | — | **Sí** |
| **C4-E** | `GET /api/reportes/rotacion` | E | 80 | 1,402 | 14.90 | 1,800 | 3,400 | 5,100 | 83 (5.92%) | 83× `HTTP 500`; p95>2s en 60u; 1er err 60u; corte 80u | N/A |
| **C5-N** | `GET /api/reportes/stock-bajo` | N | 20 | 2,851 | 9.51 | 87 | 200 | 270 | 0 (0.00%) | — | **Sí** |
| **C5-P** | `GET /api/reportes/stock-bajo` | P | 50 | 5,060 | 16.88 | 930 | 1,200 | 1,400 | 0 (0.00%) | — | **Sí** |
| **C5-E** | `GET /api/reportes/stock-bajo` | E | 80 | 1,720 | 17.72 | 1,300 | 2,900 | 3,700 | 98 (5.70%) | 98× `HTTP 500`; p95>2s en 60u; corte 80u | N/A |
| **C6-N** | `POST /api/dispositivos` | N | 20 | 2,992 | 9.99 | 14 | 27 | 33 | 0 (0.00%) | — | **Sí** |
| **C6-P** | `POST /api/dispositivos` | P | 50 | 7,388 | 24.64 | 14 | 21 | 31 | 0 (0.00%) | — | **Sí** |
| **C6-E** | `POST /api/dispositivos` | E | 200 | 29,823 | 99.30 | 16 | 23 | 41 | 0 (0.00%) | Sin quiebre hasta 200u | N/A |
| **C7-N** | `GET /api/notificaciones?per_page=20` | N | 20 | 2,980 | 9.94 | 13 | 27 | 32 | 0 (0.00%) | — | **Sí** |
| **C7-P** | `GET /api/notificaciones?per_page=20` | P | 50 | 7,400 | 24.68 | 13 | 25 | 33 | 0 (0.00%) | — | **Sí** |
| **C7-E** | `GET /api/notificaciones?per_page=20` | E | 200 | 29,828 | 99.31 | 15 | 23 | 40 | 0 (0.00%) | Sin quiebre hasta 200u | N/A |

![Resumen Ejecutivo Bloque C](./graficas/resumen_bloque_c.png)

### 6.2 Análisis individual por prueba (`C1`–`C7`)

#### `C1` — Dashboard consolidado (`GET /api/dashboard`)
![C1 Dashboard](./graficas/C1_dashboard.png)
- **Comportamiento:** Agrega saldos e indicadores de `db_reportes` junto con llamada síncrona a `ms-productos` (`/categorias` y `/productos?per_page=100`). Cumple en `N` (`p95=230 ms`) y en `P` (`p95=1,500 ms`, ya cerca del límite por saturación del único worker de `ms-reportes` al `54.9% CPU` + `ms-productos` `44.7% CPU`). En `E`, el rendimiento toca techo en `~16.6 RPS`, quiebra por latencia a los **60u** (`p95 > 2000 ms`) y corta a los **80u** con `83× HTTP 500` (`5.26%`).

#### `C2` — Valorización de inventario JSON (`GET /api/reportes/valorizacion`)
![C2 Valorizacion JSON](./graficas/C2_valorizacion_json.png)
- **Comportamiento:** Alterna agrupamiento por `producto`, `categoria` y `bodega` sobre los 2,050 saldos `LT`. Cumple en `N` (`p95=240 ms`) y `P` (`p95=1,400 ms`, `16.51 RPS`). En `E` muestra el mismo límite arquitectónico de `C1`: `ms-reportes-app` (`45.4% CPU`) y `ms-productos-app` (`32.1% CPU`) saturan Gunicorn 1-worker, quebrando por latencia en **60u** y cortando en **80u** (`91× HTTP 500`, `5.48%`).

#### `C3` — Exportación de valorización CSV (`GET /api/reportes/valorizacion?formato=csv`)
![C3 Valorizacion CSV](./graficas/C3_valorizacion_csv.png)
- **Comportamiento:** Serializa y transmite la tabla completa en CSV (~2,000+ filas por petición; `2.54 GB` de red en `C3-E`). Cumple en `N` (`p95=380 ms`), pero **NO cumple en `P`** (`p95=2,600 ms`, `11.60 RPS`, `0%` err) debido al costo de CPU en la serialización CSV síncrona dentro de un único worker (`ms-reportes-app` al `75.2% CPU` en `C3-P`). En `E`, quiebra temprano en **40u** (`36s`) por latencia sostenida `> 2000 ms` y corta en **80u** (`62× HTTP 500`, `5.51%`).

#### `C4` — Reporte de rotación de inventario (`GET /api/reportes/rotacion`)
![C4 Rotacion](./graficas/C4_rotacion.png)
- **Comportamiento:** Ejecuta agregaciones de rotación sobre `db_reportes` más enriquecimiento síncrono en `ms-productos`. Cumple en `N` (`p95=280 ms`) y ajusta dentro del límite en `P` (`p95=1,800 ms`, `p99=2,000 ms`, `14.02 RPS`). En `E` quiebra en **60u** (tanto por latencia `> 2000 ms` como aparición del primer `HTTP 500`) y corta en **80u** (`83× HTTP 500`, `5.92%`).

#### `C5` — Reporte de stock bajo umbral (`GET /api/reportes/stock-bajo`)
![C5 Stock Bajo](./graficas/C5_stock_bajo.png)
- **Comportamiento:** Es la consulta más ligera de `ms-reportes` (filtra solo saldos bajo umbral), cumpliendo con soltura en `N` (`p95=200 ms`) y `P` (`p95=1,200 ms`, `16.88 RPS`). No obstante, al compartir la dependencia síncrona con `ms-productos` (`48.9% CPU` en `C5-E`) y el worker único de `ms-reportes`, vuelve a quebrar por latencia en **60u** y cortar en **80u** (`98× HTTP 500`, `5.70%`).

#### `C6` — Registro de dispositivos FCM (`POST /api/dispositivos`)
![C6 Dispositivos](./graficas/C6_dispositivos.png)
- **Comportamiento:** `api-gateway` -> `ms-notificaciones` (Node.js + Express, `STORAGE_DRIVER=local` JSON en memoria/disco). Exhibe latencias sub-30 ms en todos los escenarios: `N` (`p95=27 ms`), `P` (`p95=21 ms`) y `E` (**`p95=23 ms`, `99.30 RPS`, `0.00%` errores hasta 200 usuarios**), con apenas `7.0% CPU / 71 MiB` en `ms-notificaciones-app` y `73.9% CPU` en `api-gateway-app`. Al no depender de MySQL externo ni bloquear hilos Python, no retiene conexiones en el gateway.

#### `C7` — Historial de notificaciones (`GET /api/notificaciones?per_page=20`)
![C7 Notificaciones](./graficas/C7_notificaciones.png)
- **Comportamiento:** Lectura paginada desde `ms-notificaciones` (`STORAGE_DRIVER=local`). Replica el comportamiento sobresaliente de `C6`: `N` (`p95=27 ms`, `9.94 RPS`), `P` (`p95=25 ms`, `24.68 RPS`) y `E` (**`p95=23 ms`, `99.31 RPS`, `0.00%` errores sin quiebre hasta 200u**).

---

## 7. Resultados `MS-Proveedores` (`P01`–`P07`, 7 corridas directas en `:5003`)

### 7.1 Tabla consolidada `MS-Proveedores`

| ID | Tipo / Modo | Perfil | Peticiones | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Errores | SLO p95 / Criterio | Cumple |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| **P01** | Carga (Solo) | 25u, 5/s, 5m | 3,706 | 12.40 | 3 | 3 | 4 | 64.3 | 0 (0.00%) | `< 300 ms`, `< 1%` err | **Sí** |
| **P02** | Carga (Solo) | 30u, 5/s, 5m | 4,456 | 14.89 | 3 | 16 | 19 | 43.3 | 0 (0.00%) | `< 500 ms`, `< 1%` err | **Sí** |
| **P03** | Carga (Solo) | 20u, 4/s, 5m | 3,385 | 11.31 | 8 | 16 | 20 | 74.8 | 0 (0.00%) | `< 600 ms`, `< 1%` err | **Sí** |
| **P04** | Carga (Solo) | 25u, 5/s, 5m | 5,271 | 17.61 | 3 | 15 | 19 | 79.5 | 0 (0.00%) | `< 500 ms`, `< 1%` err | **Sí** |
| **P05** | Estrés (Solo) | 20->200u, 5m | 50,681 | 168.71 | 3 | 4 | 9 | 102.7 | 0 (0.00%) | Sin quiebre hasta 200u | N/A |
| **P06** | Estrés (Solo) | 15->150u, 5m | 45,479 | 151.40 | 13 | 52 | 1,200 | 1,962.7 | 0 (0.00%) | 0% err hasta 150u (`p99=1200ms`) | N/A |
| **P07** | Capacidad/Soak (Solo) | 40u, 5/s, 15m | 21,642 | 24.07 | 5 | 45 | 51 | 96.7 | 0 (0.00%) | `< 700 ms`, deriva `< 20%`, `< 1%` err | **Sí** |

![Resumen Ejecutivo MS-Proveedores](./graficas/resumen_proveedores.png)

### 7.2 Análisis individual por prueba (`P01`–`P07`)

#### `P01` — Carga nominal de lectura del catálogo de proveedores
![P01 Carga Lectura](./graficas/P01_carga_lectura.png)
- **Desglose y comportamiento:** Las 6 operaciones de lectura (`/health/ready`: `p95=2ms`, `GET /proveedores/{id}`: `3ms`, `/{id}/productos`: `3ms`, `?estado=ACTIVO`: `4ms`, `?q=`: `3ms`, `?sku=`: `4ms`) mantuvieron `p95 = 3 ms` global (100× por debajo del SLO de `300 ms`) con `0%` errores y mínimo consumo (`1.6% CPU` MySQL, `1.3% CPU` app).

#### `P02` — Carga diaria mixta (82% GET / 18% POST-PUT)
![P02 Carga Mixta](./graficas/P02_carga_mixta.png)
- **Desglose y comportamiento:** Lecturas (`GET /proveedores`, `/{id}`, `/{id}/productos`) se mantuvieron en `p95 = 3 ms`, mientras las escrituras con validación de NIT DIAN (`POST /proveedores`: `392` reqs, `p95=19 ms`; `PUT /proveedores/{id}`: `364` reqs, `p95=18 ms`) arrojaron `0` colisiones `409`, logrando `p95 = 16 ms` agregado (SLO `< 500 ms`).

#### `P03` — Carga de ciclo de vida completo de proveedor y contactos
![P03 Carga Ciclo Vida](./graficas/P03_carga_ciclo_vida.png)
- **Desglose y comportamiento:** `SequentialTaskSet` de 8 pasos (`POST /proveedores` `p95=21ms` -> `GET` `3ms` -> `PUT` `16ms` -> `POST /contactos` `15ms` -> `PUT /contactos` `16ms` -> `POST /inactivar` `16ms` -> `POST /activar` `16ms` -> `DELETE /contactos` `15ms`). Todo el flujo stateful cerró con `p95 = 16 ms` (SLO `< 600 ms`) y `0.00%` errores.

#### `P04` — Carga de catálogo de productos suministrados
![P04 Carga Productos](./graficas/P04_carga_productos.png)
- **Desglose y comportamiento:** Evaluó la clave compuesta `(id_proveedor, sku)` y el índice `idx_productos_suministrados_sku`: `GET /{id}/productos` (`p95=3ms`), `GET ?sku=` (`3ms`), `PUT /{id}/productos/{sku}` upsert (`1,795` reqs, `p95=16ms`) y `DELETE` (`502` reqs, `p95=15ms`), con `p95 = 15 ms` global (SLO `< 500 ms`).

#### `P05` — Estrés de lecturas y búsquedas `LIKE`/`EXISTS` (`20->200u`)
![P05 Estres Lectura](./graficas/P05_estres_lectura.png)
- **Desglose y comportamiento:** A diferencia de los servicios Python 1-worker vía Gateway, `MS-Proveedores` (Node.js Express asíncrono + pool `mysql2` 10 conexiones) sostuvo la rampa completa hasta **200 usuarios** sin punto de quiebre: `50,681` peticiones (`168.71 RPS` promedio, alcanzando `~298–306 RPS` en 200u), `0.00%` errores, `p95 = 4 ms` y `p99 = 9 ms` (usando solo `8.8% CPU` en `ms-proveedores-app` y `4.8% CPU` en MySQL).

#### `P06` — Estrés de escrituras transaccionales (`15->150u`)
![P06 Estres Escritura](./graficas/P06_estres_escritura.png)
- **Desglose y comportamiento:** Completó los 10 escalones hasta **150 usuarios** con `45,479` peticiones (`151.40 RPS` promedio, `~260 RPS` pico) y `0.00%` errores (`p95 = 52 ms`, por debajo de 2000 ms). Sin embargo, el `p99` exhibe claramente la saturación de cola del pool `mysql2` (`connectionLimit: 10`): a partir de **75 usuarios**, `p99` salta de `~50 ms` a `790–1,300 ms` (`1,200 ms` agregado; `POST /proveedores` `p99=1,300 ms`, `max=1,962.7 ms`), señalando el límite de concurrencia de escritura del pool `10` sin causar aún errores `5xx`.

#### `P07` — Capacidad / Soak sostenido mixto (`40u`, `15 min`)
![P07 Capacidad Soak](./graficas/P07_capacidad_soak.png)
- **Desglose y comportamiento:** Sostuvo `40` usuarios durante `15 min` (`21,642` reqs, `24.07 RPS`, `0.00%` errores, `p95 = 45 ms` vs SLO `< 700 ms`). Comparando el primer 20% (`0–3 min`, `p95` medio `44.36 ms`) contra el último 20% (`12–15 min`, `p95` medio `45.00 ms`), la **deriva de `p95` fue apenas `+1.45%`** (y `-5.73%` en latencia media `9.56 -> 9.01 ms`), muy por debajo del límite `< 20%`. La memoria de `ms-proveedores-app` permaneció plana (`167.7 MiB` mid-run -> `166.3 MiB` post-run; MySQL `201.5 MiB`), descartando fugas de memoria o conexiones.

---

## 8. Resultados `MS-Compras` (`P08`–`P15`, 8 corridas directas en `:5004`)

### 8.1 Tabla consolidada `MS-Compras`

| ID | Tipo / Modo | Perfil | Peticiones | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Errores | SLO p95 / Criterio | Cumple |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| **P08** | Carga (Solo) | 20u, 5/s, 10m | 5,960 | 9.94 | 4 | 5 | 12 | 136.3 | 4 (0.07%) | `< 500 ms`, `< 1%` err (4× `HTTP 0`) | **Sí** |
| **P09** | Carga (Solo) | 25u, 5/s, 10m | 8,551 | 14.26 | 4 | 5 | 6 | 63.3 | 3 (0.04%) | `< 600 ms`, `< 1%` err (3× `HTTP 0`) | **Sí** |
| **P10** | Carga (Solo) | 30u, 6/s, 5m | 8,876 | 29.66 | 2 | 4 | 5 | 62.1 | 0 (0.00%) | `< 300 ms`, `0%` desviación | **Sí** |
| **P11** | Carga (Integrado) | 20u, 4/s, 10m | 8,801 | 14.67 | 24 | 42 | 61 | 2,198.6 | 3 (0.03%) | `< 1200 ms`, `< 1%` err (3× `HTTP 0`) | **Sí** |
| **P12** | Carga (Integrado) | 15u, 3/s, 10m | 4,969 | 8.29 | 33 | 60 | 840 | 2,662.7 | 6 (0.12%) | `< 1500 ms`, `< 1%` err (5× `HTTP 0`, 1× cons.) | **Sí** |
| **P13** | Estrés (Solo) | 20->200u, 5m | 50,598 | 168.51 | 4 | 7 | 14 | 109.2 | 0 (0.00%) | Sin quiebre hasta 200u | N/A |
| **P14** | Estrés (Integrado) | 20->200u, 5m | 31,919 | 106.04 | 460 | 1,500 | 3,400 | 4,626.9 | 0 (0.00%) | 0% err; meseta `100–120u` (~140 RPS) | N/A |
| **P15** | Capacidad/Soak (Solo) | 40u, 5/s, 60m | 89,249 | 24.80 | 5 | 12 | 16 | 200.1 | 3 (0.00%) | `< 1000 ms`, deriva `< 20%`, `< 0.5%` err | **Sí** |

![Resumen Ejecutivo MS-Compras](./graficas/resumen_compras.png)

### 8.2 Análisis individual por prueba (`P08`–`P15`)

#### `P08` — Carga de lectura de órdenes de compra (Solo)
![P08 Carga Ordenes](./graficas/P08_carga_ordenes.png)
- **Desglose y comportamiento:** Las 5 consultas (`/health` `p95=2ms`, listado paginado `5ms`, filtros `5ms`, detalle `/{id}` `5ms`, `/{id}/recepciones` `5ms`) lograron `p95 = 5 ms` global (SLO `< 500 ms`). Se registraron `4` resets TCP transitorios (`HTTP 0`, `0.07%` < `1%`) en conexiones keep-alive recicladas por Gunicorn.

#### `P09` — Carga de devoluciones y comparación de paginación (`per_page` 10 vs 100)
![P09 Carga Devoluciones](./graficas/P09_carga_devoluciones.png)
- **Desglose y comportamiento:** Tanto `GET /ordenes-compra` con `per_page=10` como con `per_page=100` mantuvieron idéntico `p95 = 5 ms` (`p50 = 4 ms`) y las consultas a `/devoluciones-proveedor` cerraron igualmente en `p95 = 5 ms` (`8,551` reqs, `14.26 RPS`, `3× HTTP 0` = `0.04%`), cumpliendo con holgura el SLO `< 600 ms`.

#### `P10` — Carga de validación, RBAC y conflictos de estado (`401/403/404/409/422`)
![P10 Carga Validacion](./graficas/P10_carga_validacion.png)
- **Desglose y comportamiento:** Ejercitó **11 rutas negativas** sin invocar dependencias externas (`401` sin token/inválido, `403` RBAC, `404` inexistente, `422` validación JSON/filtros, `409` transiciones inválidas en `/aprobar`, `/anular`, `/devoluciones` y `PUT`). Obtuvo **`0.00%` de desviación** (`8,876` peticiones, `29.66 RPS`, `p50=2 ms`, `p95=4 ms`, `p99=5 ms`), cumpliendo estrictamente el SLO `< 300 ms`.

#### `P11` — Carga mixta operativa (75% GET / 25% escrituras, Integrado)
![P11 Carga Mixta](./graficas/P11_carga_mixta.png)
- **Desglose y comportamiento:** En modo integrado real (`MS-Compras` + `MS-Proveedores` + `RabbitMQ`), las lecturas promediaron `p95=5–8 ms` y las escrituras (`POST /ordenes-compra` `54ms`, `PUT` `47ms`, `/aprobar` `42ms`, `/anular` `43ms`) mantuvieron el `p95` global en **`42 ms`** (SLO `< 1200 ms`) con `8,801` reqs (`14.67 RPS`) y `3× HTTP 0` (`0.03%`). Todas las colas RabbitMQ cerraron en `0` mensajes.

#### `P12` — Carga de ciclo transaccional completo con RabbitMQ (Integrado)
![P12 Carga Ciclo Completo](./graficas/P12_carga_ciclo_completo.png)
- **Desglose y comportamiento:** Ejecutó `SequentialTaskSet` de 6 pasos con locks `FOR UPDATE` y publicación de 3 eventos en RabbitMQ (`OrdenCompraActualizada`, `MercanciaRecibida`, `DevolucionProveedorRegistrada`): `crear` (`p95=50ms`) -> `aprobar` (`45ms`) -> `recepción parcial` (`69ms`) -> `recepción total` (`66ms`) -> `devolución` (`44ms`) -> `verificación consistencia` (`6ms`). Cumple ampliamente (`p95 = 60 ms` vs SLO `< 1500 ms`; `0.12%` error: `5× HTTP 0` + `1` fallo de consistencia). Al finalizar `P12`, `q.inventario.errores` registró `2,481` mensajes por el rechazo controlado de SKUs sintéticos `LT-OC-*` tras 3 reintentos.

#### `P13` — Estrés de lecturas con JOINs (`20->200u`, Solo)
![P13 Estres Lecturas](./graficas/P13_estres_lecturas.png)
- **Desglose y comportamiento:** Gracias a Gunicorn `--workers 2 --threads 4` y `DB_POOL_SIZE=5`, `MS-Compras` soportó la rampa hasta **200 usuarios** sin quiebre ni errores: `50,598` peticiones (`168.51 RPS` promedio, pico `~303.7–309.1 RPS` a 200u), `p50 = 4 ms`, `p95 = 7 ms`, `p99 = 14 ms` (`38.0% CPU` en `ms-compras-app` y `23.2% CPU` en MySQL).

#### `P14` — Estrés de escrituras `FOR UPDATE` + RabbitMQ (`20->200u`, Integrado)
![P14 Estres Escrituras](./graficas/P14_estres_escrituras.png)
- **Desglose y comportamiento:** Bajo carga mixta integrada con rampa efectiva `20->200u` (`+20/30s`), completó los 5 min sin errores (`31,919` reqs, `0.00%` errores, `p95 = 1,500 ms`, `p99 = 3,400 ms`). Se observa claramente en la curva inferior una **meseta de throughput entre 100 y 120 usuarios (~133–142 RPS máximo)**: a partir de 120u el RPS oscila y decae ligeramente mientras `p50` sube de `~220` a `460 ms`, `p95` de `850` a `1,500 ms` (`POST /ordenes-compra` alcanza `p95 = 2,000 ms`) y `p99` a `3,400 ms`. El snapshot de recursos confirma saturación combinada de CPU en **`ms-compras-app` (`128.3% CPU`)**, **`rabbitmq-inventario` (`81.1% CPU` por `confirm_delivery=True`)** y **`ms-compras-mysql` (`50.1% CPU`)**, acumulando un backlog transitorio (`q.inventario=5,228`, `q.reportes=15,881`) drenado completamente luego.

#### `P15` — Capacidad / Soak sostenido (`40u`, `60 min`, Solo)
![P15 Capacidad Soak](./graficas/P15_capacidad_soak.png)
- **Desglose y comportamiento:** Ejecutada durante **60 minutos** en modo por defecto (`LT_INCLUIR_ESCRITURAS=0`), procesó **`89,249` peticiones** (`24.80 RPS` constantes, `3× HTTP 0` = `0.003%` < `0.5%`, `p50 = 5 ms`, `p95 = 12 ms` vs SLO `< 1000 ms`).
  - **Deriva longitudinal:** primer 20% (`0–12 min`: `p95` medio `12.71 ms`, latencia media `6.24 ms`) vs último 20% (`48–60 min`: `p95` medio `12.00 ms`, latencia media `5.67 ms`) -> **deriva `p95` = `-5.60%`** (deriva media `-9.08%`; Q1 `5.96 ms` -> Q4 `5.52 ms` = `-7.38%`), sin degradación alguna.
  - **Estabilidad de memoria (`P15_docker_stats.txt`):** `ms-compras-app` se mantuvo completamente plana (`10m: 84.41 MiB`, `30m: 83.91 MiB`, `50m: 84.62 MiB`, `post: 83.03 MiB`), al igual que `ms-compras-mysql` (`121.6 -> 120.4 -> 121.0 -> 120.2 MiB`), comprobando ausencia total de fugas de memoria o de conexiones.

---

## 9. Análisis Transversal de Cuellos de Botella, Errores y Recursos

1. **Gunicorn con 1 solo worker en `MS-Productos`, `MS-Inventario` y `MS-Reportes` (cuello de botella principal del Core):**
   - Mientras `MS-Compras` (`--workers 2 --threads 4`) alcanzó `309 RPS` en `P13` y `142 RPS` integrados en `P14` con `0%` errores, y `MS-Proveedores` + `MS-Notificaciones` (Node.js Express asíncrono) superaron los `99–300 RPS` con `0%` errores hasta 200u, los tres servicios Python con **1 worker Gunicorn** bloquearon el enrutamiento del Gateway en cuanto la concurrencia subió de `40–60u` (reportes `C1–C5` y escrituras `B4–B5`) o `100–120u` (lecturas `B2, B3, B6`).
2. **Acoplamiento en cascada con `api-gateway` y `api-gateway-mysql` (`--max-connections=50`):**
   - `B1-E` (`auth/me`), `C6-E` y `C7-E` (`ms-notificaciones`) demuestran que `api-gateway-app` + `api-gateway-mysql` soportan `200` usuarios y `~99.3 RPS` con `0%` errores cuando el backend responde rápido (`13–25 ms`), ya que PHP libera sus workers y conexiones MySQL de inmediato. Cuando un microservicio lento (1 worker Gunicorn) retiene las peticiones PHP durante `> 1 s`, Apache/PHP acumula peticiones en vuelo, agota el pool de 50 conexiones de `api-gateway-mysql` y devuelve ráfagas masivas de `HTTP 500` (`B2-E`, `B3-E`, `B6-E`, `C1-E..C5-E`) o `HTTP 503` por timeout (`B4-E`, `B5-P`, `B5-E`).
3. **Contención transaccional y llamadas síncronas en escrituras de inventario (`B4`, `B5`) y pool `mysql2` (`P06`):**
   - `B4` y `B5` encadenan `Gateway -> ms-inventario -> HTTP síncrono ms-productos -> lock InnoDB FOR UPDATE (doble fila en B5) -> pika RabbitMQ`. En `B5-P`, la contención sobre los 50 `SKUS_GRANDES` entre `LT-B1<->LT-B2` dispara `p95` a `4,400 ms` y produce `50× HTTP 503`.
   - En `MS-Proveedores`, el pool `mysql2` (`connectionLimit: 10`) mantuvo `0%` errores en `P06` hasta `150u`, pero mostró claramente su cola de espera en `p99` (`1,200 ms` desde `75u`).
4. **Publicación RabbitMQ con `confirm_delivery=True` y comportamiento real de DLX (`P14` y `P12`):**
   - En `P14`, `rabbitmq-inventario` consumió hasta `81.1% CPU` debido a las confirmaciones síncronas de entrega por cada mensaje y provocó un backlog transitorio (`q.inventario=5,228`, `q.reportes=15,881`), pero el sistema drenó el 100% de las colas sin pérdida de mensajes ni caídas.
   - El mecanismo de `x-delivery-limit: 3` + DLX operó según diseño: los `9,548` eventos con SKUs sintéticos `LT-OC-*` fueron rechazados tras 3 intentos por `ms-inventario-consumidor` y enrutados a `q.inventario.errores` sin bloquear `q.inventario`.
5. **Costo de serialización CSV y paginación en `MS-Reportes` (`C3`, `productos_client.py`):**
   - `C3-P` fue el único reporte que falló SLO en Pico (`p95 = 2,600 ms`, `ms-reportes-app` al `75.2% CPU`) por construir todo el CSV en memoria dentro de un worker único mientras consulta `ms-productos`. Además, `productos_client.py` solo solicita `per_page=100`, limitando el enriquecimiento con catálogos grandes.
6. **Resets esporádicos `HTTP 0` en `MS-Compras` (`P08, P09, P11, P12, P15`):**
   - Los 19 eventos `HTTP 0` totales repartidos en `117,530` peticiones (`0.016%`) corresponden al reciclaje de conexiones keep-alive en Gunicorn `gthread` bajo carga sostenida; no afectaron ningún SLO (`<= 0.12%`).

---

## 10. Recomendaciones Técnicas Priorizadas

| Prioridad | Acción recomendada | Módulo(s) afectado(s) | Impacto esperado |
|---|---|---|---|
| **P1 (Alta)** | Aumentar workers/threads de Gunicorn (`--workers 4 --threads 2` o `--workers 2 --threads 4` acorde al perfil de `MS-Compras`) en `Dockerfile` / `docker-compose.yml`. | `ms-productos`, `ms-inventario`, `ms-reportes` | Elimina el cuello de botella de worker único en `B2, B3, B4, B5, B6, C1..C5`; debe llevar `B4-P` y `C3-P` bajo `2000 ms` y elevar el punto de quiebre de `60–120u` hacia `>150–200u`. |
| **P1 (Alta)** | Elevar `--max-connections` de `api-gateway-mysql` (y `ms-proveedores-mysql`) de `50` a `150–200` y ajustar timeouts/pool de `Guzzle`/HTTP en `api-gateway`. | `api-gateway-mysql`, `api-gateway`, `ms-proveedores-mysql` | Evita caídas `HTTP 500` en cascada en `B2-E`, `B3-E`, `B6-E` y `C1-E..C5-E` cuando ocurren picos de latencia aguas abajo. |
| **P2 (Media-Alta)** | Cachear en memoria/Redis (TTL corto 30–60 s) la consulta síncrona de metadatos de SKU/categorías (`GET /productos/sku/{sku}` en `ms-inventario` y catálogo en `ms-reportes`) + corregir paginación en `productos_client.py` para recorrer todas las páginas. | `ms-inventario`, `ms-reportes` | Reduce drásticamente latencia y tráfico HTTP interno en `B4`, `B5` y `C1..C5`, y asegura enriquecimiento completo en catálogos `>100` productos. |
| **P2 (Media)** | Ajustar `connectionLimit` de `mysql2` en `MS-Proveedores` de `10` a `20–25` y `DB_POOL_SIZE` en `MS-Compras` de `5` a `10` (acorde a los `workers × threads`). | `ms-proveedores`, `ms-compras` | Elimina la cola `p99 = 1,200 ms` observada en `P06` desde `75u` y amplía el techo de `P14` más allá de `100–120u`. |
| **P2 (Media)** | Optimizar `GET /api/reportes/valorizacion?formato=csv` mediante generación en *streaming* (`Response(stream_with_context(...))`) y consultas SQL agregadas pre-enriquecidas. | `ms-reportes` | Reduce latencia p95 en `C3-P` por debajo de `2000 ms` y disminuye picos de RAM/CPU en exportaciones grandes. |
| **P3 (Baja)** | Configurar `keepalive` y reintentos idempotentes en clientes HTTP o Nginx/Gunicorn (`--keep-alive 5` / `--worker-connections`), y migrar `MS-Notificaciones` a almacenamiento transaccional (Firestore o BD) si se requiere persistencia multi-réplica en Kubernetes. | `ms-compras`, `ms-notificaciones`, `infra/k8s/` | Elimina los resets puntuales `HTTP 0` (`0.016%`) y habilita escalado horizontal multi-pod en `infra/k8s/`. |

---

## 11. Índice de Artefactos Generados y Verificados

- **Script generador:** [`pruebas/tests-antes/generar_graficas.py`](./generar_graficas.py)
- **Métricas consolidadas (JSON):** [`pruebas/tests-antes/metricas_consolidadas.json`](./metricas_consolidadas.json)
- **Resumen ejecutivo breve:** [`pruebas/tests-antes/resumen.md`](./resumen.md)
- **Entorno y salud final:** [`pruebas/tests-antes/entorno_ejecucion.json`](./entorno_ejecucion.json), [`pruebas/tests-antes/proveedores_compras/estado_final_servicios.txt`](./proveedores_compras/estado_final_servicios.txt)
- **Gráficas ejecutivas (5):** `graficas/resumen_global_slo.png`, `graficas/resumen_bloque_b.png`, `graficas/resumen_bloque_c.png`, `graficas/resumen_proveedores.png`, `graficas/resumen_compras.png`
- **Gráficas Bloque B (6):** `graficas/B1_auth_me.png` .. `graficas/B6_kardex.png` (desde `B1-N..B6-E/`)
- **Gráficas Bloque C (7):** `graficas/C1_dashboard.png` .. `graficas/C7_notificaciones.png` (desde `C1-N..C7-E/`)
- **Gráficas `MS-Proveedores` (7):** `graficas/P01_carga_lectura.png` .. `graficas/P07_capacidad_soak.png` (desde `proveedores_compras/P01..P07/`)
- **Gráficas `MS-Compras` (8):** `graficas/P08_carga_ordenes.png` .. `graficas/P15_capacidad_soak.png` (desde `proveedores_compras/P08..P15/`)
- **Línea base histórica intacta (21/11/2026):** [`pruebas/resultados/`](../resultados/) (resumen en [`../resultados/resumen.md`](../resultados/resumen.md))
