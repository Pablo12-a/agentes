"""Plantillas usadas en modo simulado (sin LLM) o como respaldo si el LLM falla."""

HISTORIAS = """# Historias de usuario - Tienda en linea

HU-01: Como cliente quiero ver el catalogo de productos para elegir que comprar.
  Criterios: GET /productos devuelve lista con id, nombre y precio.
HU-02: Como cliente quiero agregar productos al carrito para preparar mi compra.
  Criterios: POST /carrito/agregar valida id y cantidad > 0.
HU-03: Como cliente quiero ver mi carrito con el total para confirmar el gasto.
  Criterios: GET /carrito devuelve items y total.
HU-04: Como cliente quiero finalizar la compra para recibir mi pedido.
  Criterios: POST /checkout vacia el carrito y devuelve un folio.
HU-05: Como administrador quiero un endpoint de salud para monitorear el sistema.
  Criterios: GET /health responde 200 con status ok.
"""

DISENO = """# Diseno de arquitectura

```mermaid
classDiagram
  class Producto { +int id +str nombre +float precio }
  class Carrito { +dict items +agregar(id, cantidad) +total() }
  class API { +GET /productos +POST /carrito/agregar +GET /carrito +POST /checkout +GET /health }
  API --> Carrito
  Carrito --> Producto
```

Arquitectura: API REST en Flask (monolito simple), carrito en memoria,
contenedor Docker, pipeline en GitHub Actions.
"""

APP = """import os
import uuid

from flask import Flask, jsonify, request

app = Flask(__name__)
# La clave se lee del entorno: nunca se escribe en el codigo.
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "")

PRODUCTOS = [
    {"id": 1, "nombre": "Laptop", "precio": 12000.0},
    {"id": 2, "nombre": "Mouse", "precio": 250.0},
    {"id": 3, "nombre": "Teclado", "precio": 600.0},
]
CARRITO = {}


@app.get("/health")
def health():
    return jsonify(status="ok")


@app.get("/productos")
def productos():
    return jsonify(PRODUCTOS)


@app.post("/carrito/agregar")
def agregar():
    datos = request.get_json(silent=True) or {}
    pid, cant = datos.get("id"), datos.get("cantidad", 1)
    if not isinstance(pid, int) or not isinstance(cant, int) or cant <= 0:
        return jsonify(error="datos invalidos"), 400
    if not any(p["id"] == pid for p in PRODUCTOS):
        return jsonify(error="producto no existe"), 404
    CARRITO[pid] = CARRITO.get(pid, 0) + cant
    return jsonify(ok=True), 201


@app.get("/carrito")
def ver_carrito():
    precios = {p["id"]: p["precio"] for p in PRODUCTOS}
    items = [{"id": i, "cantidad": c} for i, c in CARRITO.items()]
    total = sum(precios[i] * c for i, c in CARRITO.items())
    return jsonify(items=items, total=total)


@app.post("/checkout")
def checkout():
    if not CARRITO:
        return jsonify(error="carrito vacio"), 400
    CARRITO.clear()
    return jsonify(folio=str(uuid.uuid4())[:8])


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
"""

TESTS = """import pytest

from app import CARRITO, app


@pytest.fixture
def cliente():
    CARRITO.clear()
    return app.test_client()


def test_health(cliente):
    r = cliente.get("/health")
    assert r.status_code == 200 and r.json["status"] == "ok"


def test_catalogo(cliente):
    r = cliente.get("/productos")
    assert r.status_code == 200 and len(r.json) >= 1


def test_agregar_y_total(cliente):
    cliente.post("/carrito/agregar", json={"id": 2, "cantidad": 2})
    r = cliente.get("/carrito")
    assert r.json["total"] == 500.0


def test_agregar_invalido(cliente):
    assert cliente.post("/carrito/agregar", json={"id": 2, "cantidad": 0}).status_code == 400
    assert cliente.post("/carrito/agregar", json={"id": 99, "cantidad": 1}).status_code == 404


def test_checkout(cliente):
    assert cliente.post("/checkout").status_code == 400
    cliente.post("/carrito/agregar", json={"id": 1, "cantidad": 1})
    r = cliente.post("/checkout")
    assert r.status_code == 200 and "folio" in r.json
    assert cliente.get("/carrito").json["total"] == 0
"""

DOCKERFILE = """FROM python:3.12-slim
WORKDIR /app
RUN useradd -m appuser
RUN pip install --no-cache-dir flask gunicorn
COPY app.py .
USER appuser
EXPOSE 5000
CMD ["gunicorn", "-b", "0.0.0.0:5000", "app:app"]
"""

CI_GENERADO = """name: CI-tienda
on: [push, pull_request]
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install flask pytest pytest-cov bandit
      - run: pytest --cov=app
      - run: bandit -r app.py
      - run: docker build -t tienda .
"""
