"""Agentes especializados del ciclo DevSecOps. Cada agente recibe y devuelve el estado compartido."""
import importlib.util
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

from . import llm, plantillas as P

SALIDA = Path("salida/tienda")


def _escribir(ruta: Path, texto: str):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")


class Agente:
    nombre = "Agente"

    def ejecutar(self, estado: dict) -> dict:
        raise NotImplementedError


class Analista(Agente):
    nombre = "Analista"

    def ejecutar(self, estado):
        if llm.disponible():
            try:
                texto = llm.preguntar(
                    "Eres un analista de requerimientos agil. Responde en espanol.",
                    "Convierte estos requerimientos en historias de usuario (formato HU-01: Como... quiero... para..., con criterios de aceptacion):\n"
                    + estado["requerimientos"])
            except Exception as e:
                estado["avisos"].append(f"Analista: LLM fallo ({e}); se uso plantilla")
                texto = P.HISTORIAS
        else:
            texto = P.HISTORIAS
        _escribir(SALIDA / "docs/historias_usuario.md", texto)
        estado["historias"] = texto
        return estado


class Disenador(Agente):
    nombre = "Disenador"

    def ejecutar(self, estado):
        texto = P.DISENO
        if llm.disponible():
            try:
                texto = llm.preguntar(
                    "Eres un arquitecto de software. Responde en espanol con diagrama UML en Mermaid.",
                    "Disena la arquitectura (API REST Flask) para estas historias:\n" + estado["historias"])
            except Exception as e:
                estado["avisos"].append(f"Disenador: LLM fallo ({e}); se uso plantilla")
        _escribir(SALIDA / "docs/diseno.md", texto)
        estado["diseno"] = texto
        return estado


class Programador(Agente):
    nombre = "Programador"

    def ejecutar(self, estado):
        codigo = P.APP
        if llm.disponible():
            try:
                codigo = llm.limpiar_codigo(llm.preguntar(
                    "Eres un programador Python senior con enfoque en seguridad. Devuelve SOLO el codigo de un unico archivo app.py.",
                    "Implementa con Flask este diseno e historias. Endpoints: /health, /productos, /carrito/agregar (POST), /carrito, /checkout (POST). "
                    "Valida entradas, sin secretos en el codigo, sin eval/exec. Mantén variables globales PRODUCTOS y CARRITO (dict).\n"
                    + estado["diseno"] + "\n" + estado["historias"]))
                estado["codigo_origen"] = "LLM"
            except Exception as e:
                estado["avisos"].append(f"Programador: LLM fallo ({e}); se uso plantilla")
        estado.setdefault("codigo_origen", "plantilla")
        # Si el Tester rechazo el codigo del LLM, se vuelve al codigo base verificado.
        if estado.get("usar_respaldo"):
            codigo = P.APP
            estado["codigo_origen"] = "plantilla (respaldo)"
        _escribir(SALIDA / "app.py", codigo)
        _escribir(SALIDA / "requirements.txt", "flask\npytest\npytest-cov\nbandit\n")
        return estado


class Tester(Agente):
    nombre = "Tester"

    def ejecutar(self, estado):
        _escribir(SALIDA / "test_app.py", P.TESTS)
        r = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "--cov=app", "--cov-report=term", "-p", "no:cacheprovider"],
            cwd=SALIDA, capture_output=True, text=True)
        salida = r.stdout + r.stderr
        m = re.search(r"TOTAL\s+\d+\s+\d+\s+(\d+)%", salida)
        pasadas = re.search(r"(\d+) passed", salida)
        falladas = re.search(r"(\d+) failed", salida)
        estado["tests"] = {
            "ok": r.returncode == 0,
            "pasadas": int(pasadas.group(1)) if pasadas else 0,
            "falladas": int(falladas.group(1)) if falladas else 0,
            "cobertura": int(m.group(1)) if m else None,
            "log": salida[-1500:],
        }
        return estado


class Security(Agente):
    nombre = "Security"
    REGLAS = [
        (r"\beval\(|\bexec\(", "ALTA", "Uso de eval/exec"),
        (r"shell\s*=\s*True", "ALTA", "subprocess con shell=True"),
        (r"(password|secret|api_key|token)\s*=\s*[\"\x27][^\"\x27]+[\"\x27]", "ALTA", "Posible secreto en el codigo"),
        (r"debug\s*=\s*True", "MEDIA", "Debug activado"),
        (r"pickle\.loads?\(", "ALTA", "Deserializacion insegura (pickle)"),
    ]

    def ejecutar(self, estado):
        hallazgos = []
        codigo = (SALIDA / "app.py").read_text(encoding="utf-8")
        for i, linea in enumerate(codigo.splitlines(), 1):
            for patron, sev, desc in self.REGLAS:
                if re.search(patron, linea, re.I):
                    hallazgos.append({"herramienta": "SAST-interno", "severidad": sev, "linea": i, "detalle": desc})
        bandit = {"disponible": False}
        if shutil.which("bandit") or importlib.util.find_spec("bandit"):
            r = subprocess.run([sys.executable, "-m", "bandit", "-q", "-f", "txt", "app.py"],
                               cwd=SALIDA, capture_output=True, text=True)
            bandit = {"disponible": True, "issues": len(re.findall(r">> Issue:", r.stdout))}
            for _ in range(bandit["issues"]):
                hallazgos.append({"herramienta": "Bandit", "severidad": "REVISAR", "linea": 0, "detalle": "ver bandit"})
        estado["seguridad"] = {"hallazgos": hallazgos, "bandit": bandit,
                               "aprobado": not any(h["severidad"] == "ALTA" for h in hallazgos)}
        return estado


class DevOps(Agente):
    nombre = "DevOps"

    def ejecutar(self, estado):
        _escribir(SALIDA / "Dockerfile", P.DOCKERFILE)
        _escribir(SALIDA / ".github/workflows/ci.yml", P.CI_GENERADO)
        estado["despliegue"] = {"dockerfile": True, "pipeline": True,
                                "docker_disponible": bool(shutil.which("docker"))}
        return estado


class Monitor(Agente):
    nombre = "Monitor"

    def ejecutar(self, estado):
        sys.path.insert(0, str(SALIDA.resolve()))
        sys.modules.pop("app", None)
        spec = importlib.util.spec_from_file_location("app", SALIDA.resolve() / "app.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        cliente = mod.app.test_client()
        tiempos, errores = [], 0
        for _ in range(30):
            for ruta in ("/health", "/productos", "/carrito"):
                t = time.perf_counter()
                r = cliente.get(ruta)
                tiempos.append((time.perf_counter() - t) * 1000)
                errores += r.status_code >= 500
        total = len(tiempos)
        estado["monitoreo"] = {
            "peticiones": total, "errores_5xx": errores,
            "latencia_media_ms": round(statistics.mean(tiempos), 2),
            "latencia_max_ms": round(max(tiempos), 2),
            "alertas": ["Latencia alta"] if statistics.mean(tiempos) > 200 else [],
        }
        return estado
