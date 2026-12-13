"""Entrega 4 - diagramas del despliegue en Kubernetes (Pillow).

Genera tres figuras a partir de infra/k8s/deployment.yaml, infra/k8s/service.yaml y de la
foto del clúster tomada durante las pruebas (pruebas/tests-despues/*/..._k8s_stats.txt):

  e4_k8s_namespace.png  capas del namespace sistema-inventarios (Deployments, Services, PVC)
  e4_k8s_nodo_pods.png  el nodo minikube con sus 24 pods agrupados por Deployment
  e4_k8s_red.png        recorrido de una petición por Services, DNS y pods

Uso: python diagramas_e4_k8s.py <carpeta_salida>
"""
import os
import sys
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = sys.argv[1] if len(sys.argv) > 1 else "."
FONT_DIR = "C:/Windows/Fonts/"


def font(size, bold=False):
    return ImageFont.truetype(FONT_DIR + ("arialbd.ttf" if bold else "arial.ttf"), size)


# Mismas familias de color de la entrega 2 (figura de arquitectura lógica).
FAM = {
    "core":    {"fill": "#E1F5EE", "stroke": "#1D9E75", "text": "#0F6E56"},
    "supply":  {"fill": "#EEEDFE", "stroke": "#7F77DD", "text": "#3C3489"},
    "support": {"fill": "#FAECE7", "stroke": "#D85A30", "text": "#993C1D"},
    "gateway": {"fill": "#F1EFE8", "stroke": "#888780", "text": "#333333"},
    "client":  {"fill": "#FFFFFF", "stroke": "#888780", "text": "#333333"},
    "broker":  {"fill": "#FFF4E0", "stroke": "#D99A2B", "text": "#7A4F00"},
    "k8s":     {"fill": "#EAF2FC", "stroke": "#326CE5", "text": "#1B3F8F"},
    "svc":     {"fill": "#F5F5F5", "stroke": "#9A9A9A", "text": "#333333"},
}
LINE = "#555555"
INK = "#222222"
MUTED = "#666666"


class Canvas:
    def __init__(self, w, h):
        self.img = Image.new("RGB", (w, h), "white")
        self.d = ImageDraw.Draw(self.img)

    def tw(self, txt, f):
        return self.d.textlength(txt, font=f)

    def text(self, x, y, txt, f, fill=INK, anchor="l"):
        if anchor == "c":
            x = x - self.tw(txt, f) / 2
        elif anchor == "r":
            x = x - self.tw(txt, f)
        self.d.text((x, y), txt, font=f, fill=fill)

    def box(self, x0, y0, x1, y1, fam, radius=16, width=3, dashed=False):
        c = FAM[fam]
        if dashed:
            self.d.rounded_rectangle((x0, y0, x1, y1), radius=radius, fill=c["fill"])
            self.dashed_rect(x0, y0, x1, y1, c["stroke"], width, radius)
        else:
            self.d.rounded_rectangle((x0, y0, x1, y1), radius=radius, fill=c["fill"], outline=c["stroke"], width=width)

    def dashed_line(self, p0, p1, dash=14, gap=9, width=3, fill=LINE):
        (x0, y0), (x1, y1) = p0, p1
        length = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
        if length == 0:
            return
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        pos = 0.0
        while pos < length:
            end = min(pos + dash, length)
            self.d.line((x0 + ux * pos, y0 + uy * pos, x0 + ux * end, y0 + uy * end), fill=fill, width=width)
            pos = end + gap

    def dashed_rect(self, x0, y0, x1, y1, color, width=3, radius=16):
        r = radius
        self.dashed_line((x0 + r, y0), (x1 - r, y0), fill=color, width=width)
        self.dashed_line((x0 + r, y1), (x1 - r, y1), fill=color, width=width)
        self.dashed_line((x0, y0 + r), (x0, y1 - r), fill=color, width=width)
        self.dashed_line((x1, y0 + r), (x1, y1 - r), fill=color, width=width)
        for (cx, cy, a0) in ((x0, y0, 180), (x1 - 2 * r, y0, 270), (x1 - 2 * r, y1 - 2 * r, 0), (x0, y1 - 2 * r, 90)):
            self.d.arc((cx, cy, cx + 2 * r, cy + 2 * r), a0, a0 + 90, fill=color, width=width)

    def arrow(self, p0, p1, dashed=False, width=4, head=20, fill=LINE):
        (x0, y0), (x1, y1) = p0, p1
        length = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        bx, by = x1 - ux * head, y1 - uy * head
        if dashed:
            self.dashed_line((x0, y0), (bx, by), width=width, fill=fill)
        else:
            self.d.line((x0, y0, bx, by), fill=fill, width=width)
        px, py = -uy, ux
        self.d.polygon([(x1, y1), (bx + px * head * 0.55, by + py * head * 0.55),
                        (bx - px * head * 0.55, by - py * head * 0.55)], fill=fill)

    def polyline_arrow(self, pts, dashed=False, width=4, fill=LINE):
        for a, b in zip(pts[:-2], pts[1:-1]):
            if dashed:
                self.dashed_line(a, b, width=width, fill=fill)
            else:
                self.d.line((a[0], a[1], b[0], b[1]), fill=fill, width=width)
        self.arrow(pts[-2], pts[-1], dashed=dashed, width=width, fill=fill)

    def cylinder(self, x0, y0, x1, y1, fill, stroke, width=3):
        eh = max(8, (y1 - y0) * 0.3)
        d = self.d
        d.rectangle((x0, y0 + eh / 2, x1, y1 - eh / 2), fill=fill)
        d.line((x0, y0 + eh / 2, x0, y1 - eh / 2), fill=stroke, width=width)
        d.line((x1, y0 + eh / 2, x1, y1 - eh / 2), fill=stroke, width=width)
        d.chord((x0, y1 - eh, x1, y1), 0, 180, fill=fill, outline=stroke, width=width)
        d.ellipse((x0, y0, x1, y0 + eh), fill=fill, outline=stroke, width=width)

    def tag(self, cx, y, txt, f, fam="svc", pad=10, h=None):
        c = FAM[fam]
        w = self.tw(txt, f) + 2 * pad
        h = h or (f.size + 12)
        self.d.rounded_rectangle((cx - w / 2, y, cx + w / 2, y + h), radius=h // 2, fill=c["fill"], outline=c["stroke"], width=2)
        self.text(cx, y + (h - f.size) / 2 - 1, txt, f, c["text"], anchor="c")
        return w

    def badge(self, x, y, n, f, fill="#326CE5"):
        r = 17
        self.d.ellipse((x - r, y - r, x + r, y + r), fill=fill)
        self.text(x, y - f.size / 2 - 1, str(n), f, "white", anchor="c")

    def save(self, name):
        path = os.path.join(OUT_DIR, name)
        self.img.save(path, dpi=(300, 300))
        print("ok", path)


# ----------------------------------------------------------------------------------------
# Figura 1: namespace y capas
# ----------------------------------------------------------------------------------------
def figura_namespace():
    W, H = 2000, 1500
    c = Canvas(W, H)
    F_T = font(30, True)
    F_S = font(22)
    F_SB = font(22, True)
    F_X = font(19)
    F_XB = font(19, True)
    F_BAND = font(21, True)

    # Clientes externos
    c.box(380, 20, 880, 90, "client")
    c.text(630, 38, "Navegador (usuarios del sistema)", F_SB, INK, anchor="c")
    c.box(1120, 20, 1620, 90, "client")
    c.text(1370, 38, "Locust y curl (pruebas)", F_SB, INK, anchor="c")

    # Clúster y namespace
    c.box(20, 150, 1980, 1385, "k8s", radius=24, width=4)
    c.text(1000, 162, "Clúster Kubernetes · Minikube · nodo minikube", F_SB, FAM["k8s"]["text"], anchor="c")
    c.d.rounded_rectangle((40, 205, 1960, 1370), radius=20, fill="white")
    c.dashed_rect(40, 205, 1960, 1370, FAM["k8s"]["stroke"], width=3, radius=20)
    c.text(62, 216, "Namespace: sistema-inventarios", F_T, FAM["k8s"]["text"])
    c.text(1940, 214, "17 Deployments · 24 pods · 15 Services", F_X, MUTED, anchor="r")
    c.text(1940, 238, "18 ConfigMaps · 10 Secrets · 8 PVC", F_X, MUTED, anchor="r")

    # Bandas
    def band(y, label):
        c.d.line((60, y, 1940, y), fill="#E3E3E3", width=2)
        c.text(64, y + 8, label, F_BAND, "#8A8A8A")

    band(268, "1 · BORDE Y ENTRADA (NodePort)")
    band(560, "2 · MICROSERVICIOS (ClusterIP)")
    band(860, "3 · DATOS")
    c.text(64, 1093, "4 · MENSAJERÍA", F_BAND, "#8A8A8A")

    # Banda 1
    def deploy_box(x0, y0, x1, y1, fam, name, l1, l2, svc=None, svc_fam="svc"):
        c.box(x0, y0, x1, y1, fam)
        cx = (x0 + x1) / 2
        col = FAM[fam]["text"]
        c.text(cx, y0 + 12, name, F_T if (x1 - x0) > 330 else F_SB, col, anchor="c")
        yy = y0 + (52 if (x1 - x0) > 330 else 44)
        c.text(cx, yy, l1, F_X, col, anchor="c")
        if l2:
            c.text(cx, yy + 27, l2, F_X, col, anchor="c")
        if svc:
            c.tag(cx, y1 - 42, svc, F_X, svc_fam)

    deploy_box(330, 310, 930, 520, "gateway", "front-end", "Deployment · 2 réplicas",
               "React 19 + Nginx (proxy /api)", "Service NodePort 80 → 30080", "k8s")
    deploy_box(1070, 310, 1670, 520, "gateway", "api-gateway", "Deployment · 2 réplicas",
               "Laravel 13 + Apache · Sanctum", "Service NodePort 80 → 30081", "k8s")
    # gateway-mysql
    c.box(1720, 330, 1935, 500, "gateway")
    c.cylinder(1745, 345, 1777, 381, "white", FAM["gateway"]["stroke"])
    c.text(1790, 349, "gateway-", F_XB, INK)
    c.text(1790, 372, "mysql", F_XB, INK)
    c.text(1828, 402, "1 réplica · PVC 1 Gi", F_X, INK, anchor="c")
    c.text(1828, 428, "MySQL 8.4", F_X, INK, anchor="c")
    c.tag(1828, 458, "ClusterIP :3306", F_X)
    c.arrow((1670, 415), (1718, 415), width=3)

    # Flechas de entrada
    c.arrow((630, 90), (630, 306), width=4)
    c.text(645, 108, "http://192.168.49.2:30080", F_X, MUTED)
    c.arrow((1370, 90), (1370, 306), width=4)
    c.text(1385, 108, "http://192.168.49.2:30081", F_X, MUTED)
    c.arrow((930, 415), (1066, 415), width=4)
    c.text(998, 380, "/api/*", F_XB, MUTED, anchor="c")
    c.text(998, 425, "DNS interno", F_X, MUTED, anchor="c")

    # Banda 2: microservicios
    ms = [
        ("ms-productos", "Flask · 2 réplicas", "Catálogo", ":5000", "core"),
        ("ms-inventario", "Flask · 2 réplicas", "Stock y kardex", ":5000", "core"),
        ("ms-proveedores", "Express · 2 réplicas", "Proveedores", ":3001", "supply"),
        ("ms-compras", "Flask · 2 réplicas", "Órdenes de compra", ":5000", "supply"),
        ("ms-reportes", "Flask · 2 réplicas", "Reportes y dashboard", ":5000", "support"),
        ("ms-notificaciones", "Express · 1 réplica", "Alertas", ":5006", "support"),
    ]
    x0, gap = 60, 20
    bw = (1880 - 5 * gap) / 6
    centers = []
    for i, (name, l1, l2, port, fam) in enumerate(ms):
        bx0 = x0 + i * (bw + gap)
        bx1 = bx0 + bw
        centers.append((bx0 + bx1) / 2)
        c.box(bx0, 650, bx1, 815, fam)
        cx = (bx0 + bx1) / 2
        col = FAM[fam]["text"]
        c.text(cx, 662, name, F_SB, col, anchor="c")
        c.text(cx, 696, l1, F_X, col, anchor="c")
        c.text(cx, 722, l2, F_X, col, anchor="c")
        c.tag(cx, 762, "ClusterIP " + port, F_X)
    # Bus desde el gateway
    c.d.line((1370, 520, 1370, 612), fill=LINE, width=4)
    c.d.line((centers[0], 612, centers[-1], 612), fill=LINE, width=4)
    for cx in centers:
        c.arrow((cx, 612), (cx, 646), width=4, head=18)
    c.text(1390, 532, "REST + SERVICE_TOKEN + X-User-Id / X-User-Role", F_X, MUTED)

    # Banda 3: datos
    dbs = ["productos-mysql", "inventario-mysql", "proveedores-mysql", "compras-mysql", "reportes-mysql"]
    for i, name in enumerate(dbs):
        fam = ms[i][4]
        bx0 = x0 + i * (bw + gap) + 20
        bx1 = bx0 + bw - 40
        cx = (bx0 + bx1) / 2
        c.arrow((cx, 815), (cx, 900), width=3)
        c.box(bx0, 904, bx1, 1060, fam)
        c.cylinder(cx - 18, 914, cx + 18, 952, "white", FAM[fam]["stroke"])
        c.text(cx, 958, name, F_XB, FAM[fam]["text"], anchor="c")
        c.text(cx, 984, "MySQL 8.4 · PVC 1 Gi", F_X, FAM[fam]["text"], anchor="c")
        c.tag(cx, 1015, "ClusterIP :3306", F_X)
    # PVC de notificaciones
    bx0 = x0 + 5 * (bw + gap) + 20
    bx1 = bx0 + bw - 40
    cx = (bx0 + bx1) / 2
    c.arrow((cx, 815), (cx, 900), width=3)
    c.box(bx0, 904, bx1, 1060, "support", dashed=True)
    c.cylinder(cx - 18, 914, cx + 18, 952, "white", FAM["support"]["stroke"])
    c.text(cx, 958, "ms-notificaciones-pvc", F_XB, FAM["support"]["text"], anchor="c")
    c.text(cx, 984, "PVC 512 Mi (RWO)", F_X, FAM["support"]["text"], anchor="c")
    c.text(cx, 1010, "almacenamiento local", F_X, FAM["support"]["text"], anchor="c")
    c.text(cx, 1034, "en /app/.data", F_X, FAM["support"]["text"], anchor="c")

    # Banda 4: RabbitMQ y trabajadores
    c.box(60, 1130, 1200, 1340, "broker")
    c.cylinder(85, 1148, 117, 1186, "white", FAM["broker"]["stroke"])
    c.text(130, 1146, "rabbitmq  ·  1 réplica  ·  RabbitMQ 4 (management)  ·  PVC 1 Gi", F_SB, FAM["broker"]["text"])
    c.text(85, 1200, "Exchange topic inventario.eventos · colas quorum q.inventario, q.reportes, q.notificaciones", F_X, FAM["broker"]["text"])
    c.text(85, 1228, "Cada cola con dead letter hacia q.<servicio>.errores (límite de 3 entregas)", F_X, FAM["broker"]["text"])
    c.text(85, 1256, "hostname fijo rabbit@rabbitmq · definitions.json y rabbitmq.conf montados desde un ConfigMap", F_X, FAM["broker"]["text"])
    c.tag(630, 1292, "Service ClusterIP :5672 (AMQP) · :15672 (panel)", F_X)

    def worker(x0w, x1w, name, l1, fam):
        c.box(x0w, 1150, x1w, 1320, fam)
        cx = (x0w + x1w) / 2
        col = FAM[fam]["text"]
        c.text(cx, 1164, name, F_SB, col, anchor="c")
        c.text(cx, 1198, "Deployment · 1 réplica", F_X, col, anchor="c")
        c.text(cx, 1226, l1, F_X, col, anchor="c")
        c.text(cx, 1254, "sin Service (no recibe HTTP)", F_X, col, anchor="c")
        c.text(cx, 1282, "misma imagen, otro args", F_X, col, anchor="c")

    worker(1250, 1590, "ms-inventario-consumidor", "consume q.inventario", "core")
    worker(1610, 1940, "ms-reportes-consumidor", "consume q.reportes", "support")
    c.arrow((1200, 1235), (1246, 1235), dashed=True, width=3)

    # Eventos: microservicios <-> RabbitMQ (por los huecos entre las cajas de datos)
    ycan = 1108
    xs_ev = [x0 + 1 * (bw + gap) + bw - 8,   # ms-inventario publica y consume
             x0 + 3 * (bw + gap) + bw - 8,   # ms-compras publica
             x0 + 5 * (bw + gap) + 8]        # ms-notificaciones consume
    for xe in xs_ev:
        c.dashed_line((xe, 815), (xe, ycan), width=3)
    c.dashed_line((xs_ev[0], ycan), (xs_ev[-1], ycan), width=3)
    c.arrow((xs_ev[0], ycan), (xs_ev[0], 1126), dashed=True, width=3, head=16)
    c.text(xs_ev[0] + 20, 1074, "publican y consumen eventos (AMQP)", F_X, MUTED)

    # Leyenda
    ly = 1405
    lx = 40
    c.d.line((lx, ly + 14, lx + 80, ly + 14), fill=LINE, width=4)
    c.d.polygon([(lx + 90, ly + 14), (lx + 72, ly + 4), (lx + 72, ly + 24)], fill=LINE)
    c.text(lx + 100, ly + 2, "REST", F_S, INK)
    lx += 100 + c.tw("REST", F_S) + 40
    c.dashed_line((lx, ly + 14), (lx + 70, ly + 14), width=4)
    c.d.polygon([(lx + 82, ly + 14), (lx + 64, ly + 4), (lx + 64, ly + 24)], fill=LINE)
    c.text(lx + 92, ly + 2, "Eventos AMQP", F_S, INK)
    lx += 92 + c.tw("Eventos AMQP", F_S) + 40
    w = c.tw("Service NodePort", F_X) + 20
    c.tag(lx + w / 2, ly - 2, "Service NodePort", F_X, "k8s")
    c.text(lx + w + 10, ly + 2, "expuesto fuera del clúster", F_S, INK)
    lx += w + 10 + c.tw("expuesto fuera del clúster", F_S) + 40
    w = c.tw("Service ClusterIP", F_X) + 20
    c.tag(lx + w / 2, ly - 2, "Service ClusterIP", F_X)
    c.text(lx + w + 10, ly + 2, "solo dentro del clúster", F_S, INK)
    lx += w + 10 + c.tw("solo dentro del clúster", F_S) + 40
    c.cylinder(lx, ly - 4, lx + 28, ly + 30, "white", LINE)
    c.text(lx + 40, ly + 2, "volumen persistente (PVC)", F_S, INK)
    fams = [("gateway", "Entrada e identidad"), ("core", "Núcleo de inventario"),
            ("supply", "Cadena de suministro"), ("support", "Servicios reactivos"), ("broker", "Mensajería")]
    lx = 40
    for fam, lab in fams:
        c.d.rounded_rectangle((lx, ly + 52, lx + 40, ly + 82), radius=6, fill=FAM[fam]["fill"], outline=FAM[fam]["stroke"], width=3)
        c.text(lx + 52, ly + 54, lab, F_S, INK)
        lx += 52 + c.tw(lab, F_S) + 50
    c.save("e4_k8s_namespace.png")


# ----------------------------------------------------------------------------------------
# Figura 2: nodo minikube y los 24 pods
# ----------------------------------------------------------------------------------------
PODS = {  # Deployment -> [(sufijo ReplicaSet-pod, IP)] tomado de estado_final_servicios.txt
    "front-end": [("6bb47868f5-c6gjt", "10.244.0.74"), ("6bb47868f5-pjflq", "10.244.0.79")],
    "api-gateway": [("5886464d8f-vsbxc", "10.244.0.80"), ("5886464d8f-xwxmm", "10.244.0.73")],
    "gateway-mysql": [("6ccf84795d-zqtlg", "10.244.0.63")],
    "rabbitmq": [("9644bf854-n2khm", "10.244.0.62")],
    "ms-productos": [("f8cbf5666-5hlcd", "10.244.0.81"), ("f8cbf5666-9vmb9", "10.244.0.65")],
    "productos-mysql": [("58559b8f59-fh68r", "10.244.0.64")],
    "ms-inventario": [("5748bfdd5b-7qrnh", "10.244.0.82"), ("5748bfdd5b-qwxrd", "10.244.0.67")],
    "ms-inventario-consumidor": [("77d8f8bd7c-nfrhn", "10.244.0.68")],
    "inventario-mysql": [("6bc484745f-kh2bn", "10.244.0.70")],
    "ms-proveedores": [("6b66b7777d-l9mzj", "10.244.0.66"), ("6b66b7777d-zjrlw", "10.244.0.84")],
    "proveedores-mysql": [("7f5c748747-zrgjv", "10.244.0.77")],
    "ms-compras": [("58797dc664-h7vmq", "10.244.0.83"), ("58797dc664-kwv9m", "10.244.0.69")],
    "compras-mysql": [("646cf964dc-zn5g6", "10.244.0.78")],
    "ms-reportes": [("6cc9875889-gq5q8", "10.244.0.85"), ("6cc9875889-v5dd9", "10.244.0.71")],
    "ms-reportes-consumidor": [("c9464899b-f9wlb", "10.244.0.72")],
    "reportes-mysql": [("5c7c594549-kv5mp", "10.244.0.76")],
    "ms-notificaciones": [("5dcf9f598b-g6ptt", "10.244.0.75")],
}
PVC = {"gateway-mysql", "rabbitmq", "productos-mysql", "inventario-mysql", "proveedores-mysql",
       "compras-mysql", "reportes-mysql", "ms-notificaciones"}


def figura_nodo():
    W, H = 2000, 1250
    c = Canvas(W, H)
    F_T = font(30, True)
    F_SB = font(22, True)
    F_S = font(21)
    F_X = font(19)
    F_XB = font(20, True)
    F_MONO = ImageFont.truetype(FONT_DIR + "consola.ttf", 19)
    NS_BOTTOM = 1085

    # Nodo
    c.box(20, 20, 1980, NS_BOTTOM + 20, "k8s", radius=24, width=4)
    c.text(45, 34, "Nodo minikube  ·  plano de control y trabajador en el mismo nodo", F_T, FAM["k8s"]["text"])
    c.text(45, 76, "IP 192.168.49.2 · 8 vCPU · memoria del contenedor limitada a 4,5 GiB · runtime containerd 2.3.4 · red de pods 10.244.0.x",
           F_S, FAM["k8s"]["text"])

    # kube-system
    c.d.rounded_rectangle((45, 118, 1955, 200), radius=14, fill="white", outline="#B9C9EE", width=2)
    c.text(65, 128, "Namespace kube-system (componentes del clúster)", F_XB, FAM["k8s"]["text"])
    comps = ["kube-apiserver", "etcd", "kube-scheduler", "kube-controller-manager", "CoreDNS", "kube-proxy",
             "storage-provisioner", "metrics-server"]
    x = 65
    for comp in comps:
        w = c.tag(0, 0, "", F_X) if False else None
        tw_ = c.tw(comp, F_X) + 22
        c.d.rounded_rectangle((x, 160, x + tw_, 190), radius=15, fill=FAM["k8s"]["fill"], outline="#B9C9EE", width=2)
        c.text(x + 11, 164, comp, F_X, FAM["k8s"]["text"])
        x += tw_ + 12

    # Namespace del sistema
    c.d.rounded_rectangle((45, 220, 1955, NS_BOTTOM), radius=18, fill="white")
    c.dashed_rect(45, 220, 1955, NS_BOTTOM, FAM["k8s"]["stroke"], width=3, radius=18)
    c.text(65, 232, "Namespace sistema-inventarios", F_T, FAM["k8s"]["text"])
    c.text(1935, 240, "24 pods en estado Running · 0 reinicios durante las 6 h 11 min de pruebas", F_S, MUTED, anchor="r")

    cols = [
        ("gateway", ["front-end", "api-gateway", "gateway-mysql", "rabbitmq"]),
        ("core", ["ms-productos", "productos-mysql", "ms-inventario", "ms-inventario-consumidor", "inventario-mysql"]),
        ("supply", ["ms-proveedores", "proveedores-mysql", "ms-compras", "compras-mysql"]),
        ("support", ["ms-reportes", "ms-reportes-consumidor", "reportes-mysql", "ms-notificaciones"]),
    ]
    col_titles = ["Entrada, identidad y mensajería", "Núcleo de inventario", "Cadena de suministro", "Servicios reactivos"]
    cx0, cgap = 65, 24
    cw = (1890 - 3 * cgap) / 4
    for ci, ((fam, deps), title) in enumerate(zip(cols, col_titles)):
        x0 = cx0 + ci * (cw + cgap)
        x1 = x0 + cw
        c.text(x0 + 4, 282, title, F_XB, FAM[fam]["text"])
        y = 318
        for dep in deps:
            pods = PODS[dep]
            gh = 50 + len(pods) * 50 + 12
            if dep == "rabbitmq":
                fam_d = "broker"
            else:
                fam_d = fam
            col = FAM[fam_d]
            c.d.rounded_rectangle((x0, y, x1, y + gh), radius=14, fill=col["fill"], outline=col["stroke"], width=3)
            c.text(x0 + 14, y + 12, dep, F_XB, col["text"])
            rep = f"× {len(pods)}"
            c.text(x1 - 14, y + 12, rep, F_XB, col["text"], anchor="r")
            if dep in PVC:
                c.cylinder(x1 - 80, y + 11, x1 - 56, y + 37, "white", col["stroke"], width=2)
            py = y + 48
            for suf, ip in pods:
                c.d.rounded_rectangle((x0 + 12, py, x1 - 12, py + 40), radius=8, fill="white", outline=col["stroke"], width=2)
                # punto verde de Running
                c.d.ellipse((x0 + 24, py + 14, x0 + 36, py + 26), fill="#1D9E75")
                c.d.text((x0 + 46, py + 9), suf, font=F_MONO, fill=INK)
                c.d.text((x1 - 24 - c.d.textlength(ip, font=F_MONO), py + 9), ip, font=F_MONO, fill=MUTED)
                py += 50
            y += gh + 18

    # Leyenda
    ly = NS_BOTTOM + 50
    c.d.rounded_rectangle((40, ly, 100, ly + 34), radius=10, fill=FAM["core"]["fill"], outline=FAM["core"]["stroke"], width=3)
    c.text(112, ly + 5, "Deployment (× réplicas)", F_S, INK)
    c.d.rounded_rectangle((420, ly, 480, ly + 34), radius=8, fill="white", outline=FAM["core"]["stroke"], width=2)
    c.d.ellipse((430, ly + 11, 442, ly + 23), fill="#1D9E75")
    c.text(492, ly + 5, "pod en Running: <ReplicaSet>-<id>  ·  IP del pod", F_S, INK)
    c.cylinder(1050, ly + 2, 1074, ly + 30, "white", LINE, width=2)
    c.text(1086, ly + 5, "monta un PVC (estado persistente)", F_S, INK)
    c.text(40, ly + 48, "Nombres e IP tomados de kubectl get pods -o wide al cierre de la campaña de pruebas (12/12/2026, 06:26).",
           F_X, MUTED)
    c.save("e4_k8s_nodo_pods.png")


# ----------------------------------------------------------------------------------------
# Figura 3: recorrido de una petición
# ----------------------------------------------------------------------------------------
def figura_red():
    W, H = 2000, 1330
    c = Canvas(W, H)
    F_SB = font(22, True)
    F_S = font(21)
    F_X = font(19)
    F_XB = font(19, True)
    F_N = font(20, True)

    def service(x0, y0, x1, y1, name, l1, fam="svc"):
        col = FAM[fam]
        c.d.rounded_rectangle((x0, y0, x1, y1), radius=(y1 - y0) // 2, fill=col["fill"], outline=col["stroke"], width=3)
        cx = (x0 + x1) / 2
        c.text(cx, y0 + 14, name, F_XB, col["text"], anchor="c")
        c.text(cx, y0 + 40, l1, F_X, col["text"], anchor="c")

    def pods(x0, y0, x1, y1, fam, name, l1, n=2, pvc=False):
        col = FAM[fam]
        off = 12 if n > 1 else 0
        if n > 1:
            c.d.rounded_rectangle((x0 + off, y0 - off, x1 + off, y1 - off), radius=14, fill=col["fill"], outline=col["stroke"], width=3)
        c.d.rounded_rectangle((x0, y0, x1, y1), radius=14, fill=col["fill"], outline=col["stroke"], width=3)
        cx = (x0 + x1) / 2
        c.text(cx, y0 + 12, name, F_SB, col["text"], anchor="c")
        c.text(cx, y0 + 42, l1, F_X, col["text"], anchor="c")
        if pvc:
            c.cylinder(x1 - 44, y1 - 46, x1 - 16, y1 - 12, "white", col["stroke"], width=2)

    # Fila A
    c.box(30, 60, 300, 170, "client")
    c.text(165, 82, "Navegador", F_SB, INK, anchor="c")
    c.text(165, 115, "192.168.49.2:30080", F_X, MUTED, anchor="c")
    service(400, 70, 760, 160, "Service front-end", "NodePort 30080 → 80")
    pods(860, 60, 1240, 170, "gateway", "Pods front-end × 2", "Nginx sirve React y reenvía /api")
    c.box(1440, 50, 1960, 180, "k8s")
    c.text(1700, 64, "CoreDNS (kube-system)", F_SB, FAM["k8s"]["text"], anchor="c")
    c.text(1700, 98, "api-gateway.sistema-inventarios", F_X, FAM["k8s"]["text"], anchor="c")
    c.text(1700, 124, ".svc.cluster.local → IP del Service", F_X, FAM["k8s"]["text"], anchor="c")

    c.arrow((300, 115), (396, 115))
    c.badge(348, 82, 1, F_N)
    c.arrow((760, 115), (856, 115))
    c.badge(808, 82, 2, F_N)
    c.arrow((1252, 100), (1436, 100), dashed=True, width=3)
    c.badge(1344, 70, 3, F_N)
    c.text(1344, 112, "consulta DNS", F_X, MUTED, anchor="c")

    # Fila B
    service(860, 300, 1240, 390, "Service api-gateway", "ClusterIP interno · NodePort 30081")
    pods(1440, 290, 1960, 400, "gateway", "Pods api-gateway × 2", "Laravel: Sanctum, rol y permisos")
    c.polyline_arrow([(1050, 170), (1050, 296)])
    c.badge(1018, 232, 4, F_N)
    c.text(1075, 220, "proxy_pass /api", F_X, MUTED)
    c.arrow((1240, 345), (1436, 345))
    c.badge(1338, 312, 5, F_N)
    c.text(1338, 360, "kube-proxy balancea", F_X, MUTED, anchor="c")
    # gateway-mysql
    service(1500, 470, 1900, 560, "Service gateway-mysql", "ClusterIP :3306 → pod + PVC 1 Gi")
    c.arrow((1700, 400), (1700, 466), width=3)

    # Fila C
    service(860, 640, 1240, 730, "Service ms-inventario", "ClusterIP :5000")
    c.polyline_arrow([(1600, 400), (1600, 440), (1340, 440), (1340, 685), (1244, 685)])
    c.badge(1310, 560, 6, F_N)
    c.text(1362, 590, "http://ms-inventario:5000", F_X, MUTED)
    c.text(1362, 616, "+ SERVICE_TOKEN, X-User-Id,", F_X, MUTED)
    c.text(1362, 642, "X-User-Role, X-Correlation-Id", F_X, MUTED)
    pods(300, 630, 700, 740, "core", "Pods ms-inventario × 2", "Flask + Gunicorn: valida y registra")
    c.arrow((860, 685), (704, 685))
    c.badge(782, 652, 7, F_N)

    # Fila D: base de datos, productos y broker
    service(30, 840, 430, 930, "Service inventario-mysql", "ClusterIP :3306")
    service(500, 840, 900, 930, "Service ms-productos", "ClusterIP :5000 (valida el SKU)")
    service(1000, 840, 1400, 930, "Service rabbitmq", "ClusterIP :5672")
    # 8: valida el SKU en ms-productos; 9: escribe en su MySQL; 10: publica el evento
    c.arrow((520, 740), (520, 836))
    c.badge(556, 790, 8, F_N)
    c.polyline_arrow([(380, 740), (380, 790), (230, 790), (230, 836)])
    c.badge(268, 790, 9, F_N)
    c.polyline_arrow([(660, 740), (660, 790), (1200, 790), (1200, 836)], dashed=True, width=3)
    c.badge(900, 790, 10, F_N)
    c.text(930, 752, "MovimientoRegistrado", F_X, MUTED)

    pods(30, 1010, 430, 1120, "core", "Pod inventario-mysql", "MySQL 8.4 · datos en PVC", n=1, pvc=True)
    c.arrow((230, 930), (230, 1006))
    pods(500, 1010, 900, 1120, "core", "Pods ms-productos × 2", "catálogo y stock mínimo")
    c.arrow((700, 930), (700, 1006))
    pods(1000, 1010, 1400, 1120, "broker", "Pod rabbitmq", "exchange inventario.eventos", n=1, pvc=True)
    c.arrow((1200, 930), (1200, 1006))
    pods(1500, 1010, 1960, 1120, "support", "ms-reportes-consumidor", "consume q.reportes y actualiza", n=1)
    c.arrow((1400, 1065), (1496, 1065), dashed=True, width=3)
    c.badge(1448, 1032, 11, F_N)

    # Leyenda breve (la explicación de cada paso va en el texto del documento)
    c.text(30, 1160, "Ejemplo: registrar una salida de inventario (POST /api/movimientos) desde la interfaz web.", F_S, INK)
    c.img = c.img.crop((0, 0, W, 1205))
    c.save("e4_k8s_red.png")


if __name__ == "__main__":
    os.makedirs(OUT_DIR, exist_ok=True)
    figura_namespace()
    figura_nodo()
    figura_red()
