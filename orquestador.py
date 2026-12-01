"""Orquestador: coordina a los agentes, aplica supervision humana y calcula metricas."""
import json
import time
from pathlib import Path

from agentes import llm
from agentes.agentes import Analista, Disenador, Programador, Tester, Security, DevOps, Monitor

REQUERIMIENTOS_DEFAULT = (
    "Sistema web de venta en linea: catalogo de productos, carrito de compras, "
    "finalizar compra y endpoint de salud para monitoreo."
)


def aprobar(etapa: str, auto: bool) -> bool:
    if auto:
        return True
    r = input(f"\n[SUPERVISION HUMANA] Revisa salida/tienda/docs y aprueba la etapa '{etapa}' (s/n): ")
    return r.strip().lower() in ("s", "si", "y")


def ejecutar_etapa(agente, estado, bitacora):
    ini = time.perf_counter()
    print(f"-> Agente {agente.nombre} trabajando...")
    estado = agente.ejecutar(estado)
    dur = round(time.perf_counter() - ini, 2)
    bitacora.append({"agente": agente.nombre, "segundos": dur, "ok": True})
    print(f"   listo en {dur}s")
    return estado


def main(auto=False, requerimientos=REQUERIMIENTOS_DEFAULT):
    inicio = time.perf_counter()
    print(f"Modo: {'LLM real' if llm.disponible() else 'simulado (sin API key)'}")
    estado = {"requerimientos": requerimientos, "avisos": []}
    bit = []

    estado = ejecutar_etapa(Analista(), estado, bit)
    if not aprobar("historias de usuario", auto):
        print("Detenido por el supervisor."); return
    estado = ejecutar_etapa(Disenador(), estado, bit)
    estado = ejecutar_etapa(Programador(), estado, bit)
    estado = ejecutar_etapa(Tester(), estado, bit)

    # Bucle de correccion: si fallan pruebas con codigo del LLM, se usa el codigo de respaldo.
    if not estado["tests"]["ok"] and estado.get("codigo_origen") == "LLM":
        estado["avisos"].append("Tests fallaron con codigo del LLM; reintento con codigo de respaldo")
        estado["usar_respaldo"] = True
        estado = ejecutar_etapa(Programador(), estado, bit)
        estado = ejecutar_etapa(Tester(), estado, bit)

    estado = ejecutar_etapa(Security(), estado, bit)
    if not estado["seguridad"]["aprobado"]:
        print("!! Security BLOQUEA el despliegue (hallazgos de severidad ALTA)")
    elif aprobar("despliegue", auto) and estado["tests"]["ok"]:
        estado = ejecutar_etapa(DevOps(), estado, bit)
        estado = ejecutar_etapa(Monitor(), estado, bit)

    total = round(time.perf_counter() - inicio, 2)
    t, s = estado["tests"], estado["seguridad"]
    metricas = {
        "lead_time_s": total,
        "pipeline_exitoso": t["ok"] and s["aprobado"],
        "tareas_automaticas_pct": round(100 * sum(b["ok"] for b in bit) / 7),
        "tests_pasados": t["pasadas"], "tests_fallados": t["falladas"],
        "cobertura_pct": t["cobertura"],
        "vulnerabilidades_altas": sum(h["severidad"] == "ALTA" for h in s["hallazgos"]),
        "origen_codigo": estado.get("codigo_origen"),
        "monitoreo": estado.get("monitoreo"),
        "bitacora": bit, "avisos": estado["avisos"],
    }
    Path("salida").mkdir(exist_ok=True)
    Path("salida/metricas.json").write_text(json.dumps(metricas, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n===== RESUMEN =====")
    print(json.dumps({k: v for k, v in metricas.items() if k not in ("bitacora",)}, indent=2, ensure_ascii=False))
    return metricas
