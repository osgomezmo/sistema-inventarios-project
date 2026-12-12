#!/usr/bin/env bash
# ==============================================================================
# Construye y carga todas las imagenes del Sistema de Inventarios en Minikube
# (compatible con runtime containerd, usando etiquetas versionadas :1.0).
#
# Modos de uso:
#   ./infra/k8s/scripts/cargar-imagenes.sh                 # Construye con Docker (o reutiliza :dev) y carga con minikube image load
#   ./infra/k8s/scripts/cargar-imagenes.sh --rebuild       # Reconstruye las 8 imagenes con Docker y las carga en Minikube
#   ./infra/k8s/scripts/cargar-imagenes.sh --minikube-build # Usa directamente `minikube image build` (flujo nativo containerd)
# ==============================================================================
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
MODO="from-docker"

if [[ "${1:-}" == "--rebuild" ]]; then
  MODO="rebuild"
elif [[ "${1:-}" == "--minikube-build" ]]; then
  MODO="minikube-build"
fi

# Lista de servicios propios: "nombre_imagen:ruta_contexto"
SERVICIOS=(
  "ms-productos:MS-Productos"
  "ms-proveedores:MS-Proveedores"
  "ms-inventario:MS-Inventario"
  "ms-compras:MS-Compras"
  "ms-notificaciones:MS-Notificaciones"
  "ms-reportes:MS-Reportes"
  "api-gateway:gateway"
  "front-end-inventarios:front-end"
)

IMAGENES_BASE=(
  "mysql:8.4"
  "rabbitmq:4-management"
)

echo "==> Verificando que Minikube este en ejecucion..."
minikube status >/dev/null

for entrada in "${SERVICIOS[@]}"; do
  nombre="${entrada%%:*}"
  ruta="${entrada##*:}"
  imagen_v1="${nombre}:1.0"
  imagen_dev="${nombre}:dev"
  contexto="${RAIZ}/${ruta}"

  if [[ "$MODO" == "minikube-build" ]]; then
    echo "==> [minikube image build] Construyendo ${imagen_v1} desde ${ruta}..."
    minikube image build -t "${imagen_v1}" "${contexto}"
  else
    if [[ "$MODO" == "rebuild" ]]; then
      echo "==> [docker build] Reconstruyendo ${imagen_v1} desde ${ruta}..."
      docker build -t "${imagen_v1}" "${contexto}"
    elif docker image inspect "${imagen_v1}" >/dev/null 2>&1; then
      echo "==> [docker] Imagen ${imagen_v1} ya existe localmente."
    elif docker image inspect "${imagen_dev}" >/dev/null 2>&1; then
      echo "==> [docker tag] Etiquetando ${imagen_dev} -> ${imagen_v1}..."
      docker tag "${imagen_dev}" "${imagen_v1}"
    else
      echo "==> [docker build] Construyendo ${imagen_v1} desde ${ruta}..."
      docker build -t "${imagen_v1}" "${contexto}"
    fi

    echo "==> [minikube image load] Cargando ${imagen_v1} en Minikube..."
    minikube image load "${imagen_v1}"
  fi
done

for base in "${IMAGENES_BASE[@]}"; do
  if docker image inspect "${base}" >/dev/null 2>&1; then
    echo "==> [minikube image load] Cargando imagen base cacheada ${base} en Minikube..."
    minikube image load "${base}"
  else
    echo "==> [info] ${base} no esta en el cache local de Docker; Minikube la descargara al desplegar."
  fi
done

echo ""
echo "==> Imagenes disponibles en Minikube:"
minikube image ls | grep -E "(ms-|api-gateway|front-end-inventarios|mysql|rabbitmq)" || true
