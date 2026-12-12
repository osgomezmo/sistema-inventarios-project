# Arquitectura y Despliegue en Kubernetes — Sistema de Gestión de Inventarios

Este directorio contiene la propuesta arquitectónica y todos los manifiestos YAML declarativos para migrar y ejecutar la totalidad del **Sistema de Gestión de Inventarios** sobre Kubernetes (validado en **Minikube con containerd** y portable a K3s, EKS, GKE o AKS).

---

## 1. Propuesta de Arquitectura en Kubernetes

Toda la solución se despliega aislada dentro del namespace dedicado **`sistema-inventarios`** y se organiza en **4 capas desacopladas** con comunicación interna por DNS de Kubernetes (`CoreDNS`), almacenamiento persistente independiente por servicio de datos (*Database-per-Service*), réplicas múltiples en servicios sin estado y restricciones explícitas de CPU y memoria por Pod.

```text
                       [ Navegador / Cliente curl ]
                        │                        │
               NodePort :30080          NodePort :30081
                        ▼                        ▼
 ┌─────────────────────────────────────────────────────────────────────────┐
 │                    Namespace: sistema-inventarios                       │
 │                                                                         │
 │  CAPA 1 — PRESENTACIÓN Y BORDE                                          │
 │  ┌──────────────────────────────────────────────┐                       │
 │  │ Service: front-end (NodePort 80 -> 30080)    │                       │
 │  │ Deployment: front-end (2 réplicas)           │                       │
 │  │ React 19 + Nginx (ConfigMap CoreDNS)         │                       │
 │  └──────────────────────┬───────────────────────┘                       │
 │                         │ /api/* (ClusterIP interno vía CoreDNS)        │
 │                         ▼                                               │
 │  CAPA 2 — API GATEWAY                                                   │
 │  ┌──────────────────────────────────────────────┐                       │
 │  │ Service: api-gateway (NodePort 80 -> 30081)  │                       │
 │  │ Deployment: api-gateway (2 réplicas)         │                       │
 │  │ Laravel 13 + Apache + Sanctum                │                       │
 │  └──────┬───────────────────────────────┬───────┘                       │
 │         │                               │ Authorization: SERVICE_TOKEN  │
 │         ▼                               ▼                               │
 │  [gateway-mysql]       CAPA 3 — MICROSERVICIOS (ClusterIP internos)     │
 │   (1 rep + PVC)        ┌────────────────────┬────────────────────┐      │
 │                        │ ms-productos (2)   │ ms-proveedores (2) │      │
 │                        │ ms-inventario (2)  │ ms-compras (2)     │      │
 │                        │ ms-reportes (2)    │ ms-notificaciones(1│      │
 │                        └─────────┬──────────┴──────────┬─────────┘      │
 │                                  │                     │                │
 │                        Workers Event-Driven (sin Service HTTP):         │
 │                        • ms-inventario-consumidor (1 réplica)           │
 │                        • ms-reportes-consumidor   (1 réplica)           │
 │                                  │                     │                │
 │                                  ▼                     ▼                │
 │  CAPA 4 — MENSAJERÍA Y DATOS PERSISTENTES (ClusterIP + PVC RWO)         │
 │  ┌───────────────────────────────────────────────────────────────────┐  │
 │  │ RabbitMQ 4 (1 rep + PVC 1Gi + ConfigMap definitions.json/conf)   │  │
 │  │   Exchanges: inventario.eventos (topic), inventario.errores      │  │
 │  │   Colas Quorum + DLQs: q.inventario, q.reportes, q.notificaciones│  │
 │  ├───────────────────────────────────────────────────────────────────┤  │
 │  │ 6 instancias MySQL 8.4 independientes (1 rep c/u + PVC 1Gi):     │  │
 │  │  • gateway-mysql     • productos-mysql   • proveedores-mysql     │  │
 │  │  • inventario-mysql  • compras-mysql     • reportes-mysql        │  │
 │  └───────────────────────────────────────────────────────────────────┘  │
 └─────────────────────────────────────────────────────────────────────────┘
```

### Decisiones arquitectónicas clave

1. **Aislamiento con Namespace (`sistema-inventarios`) y nomenclatura DNS-1123:** todos los recursos se agrupan en un namespace propio y usan nombres válidos en Kubernetes (minúsculas, números y guiones `-`, sin guiones bajos ni espacios).
2. **Encapsulamiento de red (`NodePort` solo en borde, `ClusterIP` en el interior):**
   - Solo `front-end` (`NodePort: 30080`) y `api-gateway` (`NodePort: 30081`) son accesibles desde fuera del clúster.
   - Los 6 microservicios, las 6 bases MySQL y RabbitMQ usan `ClusterIP`, impidiendo el acceso directo externo y reforzando el patrón API Gateway + `SERVICE_TOKEN`.
3. **Escalabilidad horizontal en servicios sin estado (`replicas: 2`):**
   - `front-end`, `api-gateway`, `ms-productos`, `ms-proveedores`, `ms-inventario`, `ms-compras` y `ms-reportes` operan con **2 réplicas** cada uno. Esto provee balanceo de carga automático a través de sus `Services`, alta disponibilidad ante caída de Pods (reconciliación del `ReplicaSet`) y mitiga directamente los cuellos de botella de concurrencia de un solo worker en Gunicorn (`ms-productos` y `ms-inventario`) identificados en las pruebas de rendimiento.
   - `gateway-mysql` eleva `--max-connections=100` para soportar múltiples réplicas del API Gateway.
4. **Separación de workers asíncronos:** los consumidores de RabbitMQ (`ms-inventario-consumidor` y `ms-reportes-consumidor`) corren en Deployments independientes con `MIGRAR_BASE="0"` y `SEMBRAR_DATOS="0"`, reutilizando las imágenes `ms-inventario:1.0` y `ms-reportes:1.0` mediante `args`.
5. **Tratamiento de componentes con estado (`strategy: Recreate` + PVC):**
   - Las 6 bases MySQL, RabbitMQ y `ms-notificaciones` (con `STORAGE_DRIVER=local`) montan `PersistentVolumeClaim` con modo `ReadWriteOnce` y usan estrategia `Recreate` para evitar bloqueos concurrentes sobre el volumen.
   - `rabbitmq` fija `hostname: rabbitmq` y `RABBITMQ_NODENAME=rabbit@rabbitmq` para conservar la identidad del nodo Erlang y sus colas *quorum* tras reinicios del Pod, además de montar `definitions.json` y `rabbitmq.conf` desde un `ConfigMap`.
   - `ms-notificaciones` incluye un `initContainer` (`preparar-permisos`) que asegura permisos de escritura para el usuario `node` (UID `1000`) sobre el PVC montado en `/app/.data`. Cuando se cambia a `STORAGE_DRIVER=firestore`, `ms-notificaciones` puede escalarse a `replicas > 1`.
6. **Adaptación de Nginx a CoreDNS sin romper Docker Compose:** en Docker Compose, `front-end/nginx/default.conf.template` utiliza el resolver `127.0.0.11`. En Kubernetes, `deployment.yaml` inyecta vía `ConfigMap` (`front-end-nginx-template`) una plantilla que apunta a `kube-dns.kube-system.svc.cluster.local` y al FQDN `http://api-gateway.sistema-inventarios.svc.cluster.local`.
7. **Sondas de ciclo de vida (`startupProbe`, `readinessProbe`, `livenessProbe`) y control de recursos por Pod:** cada Pod declara explícitamente `resources.requests` y `resources.limits` de CPU y memoria, más sondas `startupProbe` para tolerar el tiempo de inicialización en frío de las 6 bases MySQL 8.4 sin falsos reinicios.
8. **Etiquetas de imagen controladas (`:1.0`, `:8.4`, `:4-management`):** ninguna definición usa `:latest`, garantizando despliegues reproducibles con `imagePullPolicy: IfNotPresent`.
9. **Evolución a producción multi-nodo:** en un clúster productivo (EKS/GKE/AKS) se recomienda migrar las capas de datos a `StatefulSet` o bases gestionadas (Cloud SQL/RDS), reemplazar `NodePort` por un `Ingress` con TLS, activar `HorizontalPodAutoscaler` (HPA) sobre los microservicios stateless y gestionar los `Secrets` con un gestor externo (*External Secrets* / KMS).

---

## 2. Estructura de archivos e inventario de recursos por Pod

Siguiendo la convención de trabajo en Kubernetes de separar cargas de trabajo y exposición de red en **dos archivos YAML principales**:

- **`infra/k8s/deployment.yaml`** (54 documentos): declara el `Namespace` (`sistema-inventarios`), los `ConfigMap`s, `Secret`s, `PersistentVolumeClaim`s y los **17 Deployments** (24 Pods).
- **`infra/k8s/service.yaml`** (15 documentos): declara los **15 Services** (2 `NodePort` en borde + 13 `ClusterIP` internos).

| Capa | Deployment (`deployment.yaml`) | Réplicas | CPU (Req / Lim) | Memoria (Req / Lim) | Service (`service.yaml`) | PVC |
|---|---|---:|---|---|---|---|
| Borde | `front-end` | 2 | `25m` / `500m` | `32Mi` / `128Mi` | `NodePort` `80 → 30080` | — |
| Gateway | `api-gateway` | 2 | `50m` / `1000m` | `96Mi` / `512Mi` | `NodePort` `80 → 30081` | — |
| Dominio | `ms-productos` | 2 | `30m` / `1000m` | `64Mi` / `384Mi` | `ClusterIP` `5000` | — |
| Dominio | `ms-proveedores` | 2 | `30m` / `1000m` | `64Mi` / `384Mi` | `ClusterIP` `3001` | — |
| Dominio | `ms-inventario` | 2 | `30m` / `1000m` | `64Mi` / `384Mi` | `ClusterIP` `5000` | — |
| Dominio | `ms-compras` | 2 | `30m` / `1500m` | `64Mi` / `384Mi` | `ClusterIP` `5000` | — |
| Dominio | `ms-reportes` | 2 | `30m` / `1000m` | `64Mi` / `384Mi` | `ClusterIP` `5000` | — |
| Dominio | `ms-notificaciones` | 1 | `30m` / `500m` | `64Mi` / `384Mi` | `ClusterIP` `5006` | `512Mi` |
| Worker | `ms-inventario-consumidor` | 1 | `25m` / `1000m` | `64Mi` / `384Mi` | — | — |
| Worker | `ms-reportes-consumidor` | 1 | `25m` / `1000m` | `64Mi` / `384Mi` | — | — |
| Mensajería | `rabbitmq` | 1 | `50m` / `1500m` | `128Mi` / `768Mi` | `ClusterIP` `5672, 15672` | `1Gi` |
| Datos | `gateway-mysql` (`max-connections=150`) | 1 | `50m` / `1000m` | `128Mi` / `512Mi` | `ClusterIP` `3306` | `1Gi` |
| Datos | `productos-mysql` | 1 | `50m` / `1000m` | `128Mi` / `512Mi` | `ClusterIP` `3306` | `1Gi` |
| Datos | `proveedores-mysql` (`max-connections=100`) | 1 | `50m` / `1000m` | `128Mi` / `512Mi` | `ClusterIP` `3306` | `1Gi` |
| Datos | `inventario-mysql` | 1 | `50m` / `1000m` | `128Mi` / `512Mi` | `ClusterIP` `3306` | `1Gi` |
| Datos | `compras-mysql` | 1 | `50m` / `1000m` | `128Mi` / `512Mi` | `ClusterIP` `3306` | `1Gi` |
| Datos | `reportes-mysql` | 1 | `50m` / `1000m` | `128Mi` / `512Mi` | `ClusterIP` `3306` | `1Gi` |

- **Totales desplegados:** 17 Deployments, **24 Pods**, 15 Services (13 `ClusterIP` + 2 `NodePort`), 8 PVCs (`7.5Gi`).
- **Suma de solicitudes (`requests`):** `880m` CPU y `1984Mi` (~1.94 GiB) de memoria (programable incluso en un clúster local Minikube de 2 CPUs y 3 GiB RAM).

---

## 3. Despliegue paso a paso en Minikube

### Paso 1. Iniciar Minikube y verificar el nodo

> Si estabas ejecutando la pila con `docker compose`, bájalos primero (`docker compose down`) para evitar interferencias de puertos o RAM en el equipo anfitrión.

```bash
minikube start
kubectl get nodes
```

### Paso 2. Construir y cargar las imágenes en Minikube (`containerd`)

El script automatiza el etiquetado `:1.0` y la carga en Minikube:

```bash
chmod +x infra/k8s/scripts/cargar-imagenes.sh
./infra/k8s/scripts/cargar-imagenes.sh
```

También puede construir directamente dentro de Minikube (flujo nativo `containerd`):

```bash
./infra/k8s/scripts/cargar-imagenes.sh --minikube-build
```

### Paso 3. Aplicar los 2 manifiestos declarativos (`deployment.yaml` y `service.yaml`)

```bash
kubectl apply -f infra/k8s/deployment.yaml
kubectl apply -f infra/k8s/service.yaml
```

Esperar a que los 17 Deployments estén listos:

```bash
kubectl get deployments -n sistema-inventarios
kubectl get pods -n sistema-inventarios -o wide
```

---

## 4. Comandos de Verificación y Operación

### Estado general del Namespace

```bash
kubectl get namespace sistema-inventarios
kubectl get all,pvc,cm,secret -n sistema-inventarios
```

### Verificar restricciones de CPU y memoria configuradas por Pod

```bash
kubectl get deployments -n sistema-inventarios \
  -o custom-columns='DEPLOYMENT:.metadata.name,REPLICAS:.spec.replicas,CPU_REQ:.spec.template.spec.containers[0].resources.requests.cpu,CPU_LIM:.spec.template.spec.containers[0].resources.limits.cpu,MEM_REQ:.spec.template.spec.containers[0].resources.requests.memory,MEM_LIM:.spec.template.spec.containers[0].resources.limits.memory'
```

### Acceder al Frontend y al API Gateway

```bash
# URL del Frontend (interfaz web React + proxy /api)
minikube service front-end -n sistema-inventarios --url

# URL directa del API Gateway (Laravel)
minikube service api-gateway -n sistema-inventarios --url

# (Opcional) Interfaz de administración de RabbitMQ vía port-forward
kubectl port-forward -n sistema-inventarios svc/rabbitmq 15672:15672
```

### Probar la API desde consola (`curl`)

```bash
FRONTEND_URL=$(minikube service front-end -n sistema-inventarios --url)

# 1. Salud del frontend
curl -s "${FRONTEND_URL}/salud"

# 2. Autenticación a través del proxy /api -> api-gateway
TOKEN=$(curl -s -X POST "${FRONTEND_URL}/api/auth/login" \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@inventario.local","password":"Inventario2026"}' \
  | python3 -c "import sys, json; print(json.load(sys.stdin)['token'])")

# 3. Consultar microservicios a través del API Gateway
curl -s -H "Authorization: Bearer ${TOKEN}" "${FRONTEND_URL}/api/productos" | head -c 300
curl -s -H "Authorization: Bearer ${TOKEN}" "${FRONTEND_URL}/api/proveedores" | head -c 300
curl -s -H "Authorization: Bearer ${TOKEN}" "${FRONTEND_URL}/api/bodegas" | head -c 300
curl -s -H "Authorization: Bearer ${TOKEN}" "${FRONTEND_URL}/api/ordenes-compra" | head -c 300
curl -s -H "Authorization: Bearer ${TOKEN}" "${FRONTEND_URL}/api/dashboard" | head -c 300
curl -s -H "Authorization: Bearer ${TOKEN}" "${FRONTEND_URL}/api/notificaciones" | head -c 300
```

### Pruebas de resiliencia (reconciliación) y escalado

```bash
# Eliminar un Pod y observar su recreación automática por el ReplicaSet
kubectl delete pod -n sistema-inventarios -l app=ms-productos --field-selector=status.phase=Running
kubectl get pods -n sistema-inventarios -l app=ms-productos

# Escalar dinámicamente un Deployment
kubectl scale deployment ms-productos -n sistema-inventarios --replicas=3
kubectl rollout status deployment/ms-productos -n sistema-inventarios
kubectl scale deployment ms-productos -n sistema-inventarios --replicas=2
```

### Eliminar el despliegue completo

```bash
kubectl delete -f infra/k8s/service.yaml
kubectl delete -f infra/k8s/deployment.yaml
```
