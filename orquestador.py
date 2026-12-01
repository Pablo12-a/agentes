"""Orquestador: coordina a los agentes, aplica supervision humana y calcula metricas."""
import json
import time
from pathlib import Path
from typing import Callable

from agentes import llm
from agentes.agentes import Analista, Disenador, Programador, Tester, Security, DevOps, Monitor

ApprovalCallback = Callable[[str], bool]
ProgressCallback = Callable[[dict[str, object]], None]

REQUERIMIENTOS_DEFAULT = (
    "Sistema web de venta en linea: catalogo de productos, carrito de compras, "
    "finalizar compra y endpoint de salud para monitoreo."
)


def aprobar(
    etapa: str,
    auto: bool,
    approval_callback: ApprovalCallback | None = None,
) -> bool:
    if auto:
        return True
    if approval_callback is not None:
        return approval_callback(etapa)
    r = input(f"\n[SUPERVISION HUMANA] Revisa salida/tienda/docs y aprueba la etapa '{etapa}' (s/n): ")
    return r.strip().lower() in ("s", "si", "y")


def ejecutar_etapa(agente, estado, bitacora, progress_callback=None):
    ini = time.perf_counter()
    print(f"-> Agente {agente.nombre} trabajando...")
    if progress_callback is not None:
        progress_callback({"agente": agente.nombre, "estado": "ejecutando"})
    try:
        estado = agente.ejecutar(estado)
    except Exception:
        if progress_callback is not None:
            progress_callback({"agente": agente.nombre, "estado": "fallido"})
        raise
    dur = round(time.perf_counter() - ini, 2)
    bitacora.append({"agente": agente.nombre, "segundos": dur, "ok": True})
    print(f"   listo en {dur}s")
    if progress_callback is not None:
        progress_callback({
            "agente": agente.nombre,
            "estado": "completado",
            "segundos": dur,
        })
    return estado


def main(
    auto=False,
    requerimientos=REQUERIMIENTOS_DEFAULT,
    approval_callback: ApprovalCallback | None = None,
    progress_callback: ProgressCallback | None = None,
):
    inicio = time.perf_counter()
    print(f"Modo: {'LLM real' if llm.disponible() else 'simulado (sin API key)'}")
    estado = {"requerimientos": requerimientos, "avisos": []}
    bit = []

    def ejecutar(agente):
        return ejecutar_etapa(agente, estado, bit, progress_callback)

    estado = ejecutar(Analista())
    if not aprobar("historias de usuario", auto, approval_callback):
        print("Detenido por el supervisor."); return
    estado = ejecutar(Disenador())
    estado = ejecutar(Programador())
    estado = ejecutar(Tester())

    # Bucle de correccion: si fallan pruebas con codigo del LLM, se usa el codigo de respaldo.
    if not estado["tests"]["ok"] and estado.get("codigo_origen") == "LLM":
        estado["avisos"].append("Tests fallaron con codigo del LLM; reintento con codigo de respaldo")
        estado["usar_respaldo"] = True
        estado = ejecutar(Programador())
        estado = ejecutar(Tester())

    estado = ejecutar(Security())
    if not estado["seguridad"]["aprobado"]:
        print("!! Security BLOQUEA el despliegue (hallazgos de severidad ALTA)")
    elif aprobar("despliegue", auto, approval_callback) and estado["tests"]["ok"]:
        estado = ejecutar(DevOps())
        estado = ejecutar(Monitor())

    total = round(time.perf_counter() - inicio, 2)
    t, s = estado["tests"], estado["seguridad"]
    agentes_completados = {b["agente"] for b in bit if b["ok"]}
    metricas = {
        "lead_time_s": total,
        "pipeline_exitoso": t["ok"] and s["aprobado"],
        "tareas_automaticas_pct": round(100 * len(agentes_completados) / 7),
        "tests_pasados": t["pasadas"], "tests_fallados": t["falladas"],
        "cobertura_pct": t["cobertura"],
        "vulnerabilidades_altas": sum(h["severidad"] == "ALTA" for h in s["hallazgos"]),
        "hallazgos_seguridad": s["hallazgos"],
        "bandit": s["bandit"],
        "pruebas_log": t["log"],
        "origen_codigo": estado.get("codigo_origen"),
        "monitoreo": estado.get("monitoreo"),
        "despliegue": estado.get("despliegue"),
        "bitacora": bit, "avisos": estado["avisos"],
    }
    Path("salida").mkdir(exist_ok=True)
    Path("salida/metricas.json").write_text(json.dumps(metricas, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n===== RESUMEN =====")
    print(json.dumps({k: v for k, v in metricas.items() if k not in ("bitacora",)}, indent=2, ensure_ascii=False))
    return metricas
