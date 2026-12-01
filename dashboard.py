"""Local web dashboard for the DevSecOps multi-agent pipeline."""
from copy import deepcopy
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from threading import Event, Lock, Thread

from flask import Flask, abort, jsonify, render_template, request, send_file

from agentes import llm
from orquestador import main as ejecutar_pipeline

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "salida"
AGENT_NAMES = [
    "Analista", "Disenador", "Programador", "Tester", "Security", "DevOps", "Monitor",
]
ARTIFACTS = {
    "historias": ("Historias de usuario", OUTPUT_DIR / "tienda/docs/historias_usuario.md"),
    "diseno": ("Diseño de arquitectura", OUTPUT_DIR / "tienda/docs/diseno.md"),
    "app": ("Aplicación Flask", OUTPUT_DIR / "tienda/app.py"),
    "tests": ("Pruebas generadas", OUTPUT_DIR / "tienda/test_app.py"),
    "dockerfile": ("Dockerfile", OUTPUT_DIR / "tienda/Dockerfile"),
    "workflow": ("Pipeline de la tienda", OUTPUT_DIR / "tienda/.github/workflows/ci.yml"),
    "metricas": ("Métricas JSON", OUTPUT_DIR / "metricas.json"),
}

app = Flask(__name__)
logger = logging.getLogger(__name__)
STATE_LOCK = Lock()
APPROVAL_EVENT = Event()
STATE = {
    "run_id": 0,
    "status": "inactivo",
    "requirement": "",
    "started_at": None,
    "finished_at": None,
    "current_agent": None,
    "approval_stage": None,
    "approval_decision": None,
    "approval_history": [],
    "agent_states": {name: "pendiente" for name in AGENT_NAMES},
    "metrics": None,
    "error": None,
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _saved_metrics():
    path = OUTPUT_DIR / "metricas.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _status_payload():
    with STATE_LOCK:
        payload = deepcopy(STATE)
    if payload["metrics"] is None and payload["run_id"] == 0:
        payload["metrics"] = _saved_metrics()
        if payload["metrics"] is not None:
            payload["status"] = (
                "completado" if payload["metrics"].get("pipeline_exitoso") else "fallido"
            )
            for entry in payload["metrics"].get("bitacora", []):
                if entry.get("ok") and entry.get("agente") in payload["agent_states"]:
                    payload["agent_states"][entry["agente"]] = "completado"
    payload["llm_mode"] = "real" if llm.disponible() else "simulado"
    payload["available_artifacts"] = [
        {"id": artifact_id, "label": label}
        for artifact_id, (label, path) in ARTIFACTS.items()
        if path.is_file()
    ]
    return payload


def _report_progress(event: dict[str, object]):
    agent = event.get("agente")
    status = event.get("estado")
    with STATE_LOCK:
        if agent in STATE["agent_states"]:
            STATE["agent_states"][agent] = status
        if status == "ejecutando":
            STATE["current_agent"] = agent
        elif STATE["current_agent"] == agent:
            STATE["current_agent"] = None


def _wait_for_approval(stage: str) -> bool:
    APPROVAL_EVENT.clear()
    with STATE_LOCK:
        STATE["status"] = "requiere_aprobacion"
        STATE["approval_stage"] = stage
        STATE["approval_decision"] = None

    if not APPROVAL_EVENT.wait(timeout=900):
        with STATE_LOCK:
            STATE["approval_stage"] = None
            STATE["status"] = "fallido"
            STATE["error"] = "La aprobación expiró después de 15 minutos."
        raise TimeoutError("La aprobación humana expiró.")

    with STATE_LOCK:
        approved = STATE["approval_decision"] is True
        STATE["approval_stage"] = None
        STATE["status"] = "ejecutando"
    return approved


def _run_pipeline(requirement: str):
    try:
        metrics = ejecutar_pipeline(
            auto=False,
            requerimientos=requirement,
            approval_callback=_wait_for_approval,
            progress_callback=_report_progress,
        )
    except Exception as exc:
        logger.exception("La ejecución del pipeline desde el panel falló")
        with STATE_LOCK:
            STATE["status"] = "fallido"
            STATE["error"] = f"{type(exc).__name__}: {exc}"
            STATE["finished_at"] = _now()
            STATE["approval_stage"] = None
            STATE["current_agent"] = None
        return

    with STATE_LOCK:
        STATE["metrics"] = metrics
        STATE["status"] = (
            "cancelado" if metrics is None
            else "completado" if metrics["pipeline_exitoso"]
            else "fallido"
        )
        STATE["finished_at"] = _now()
        STATE["approval_stage"] = None
        STATE["current_agent"] = None


@app.get("/")
def dashboard():
    return render_template("dashboard.html")


@app.get("/api/status")
def api_status():
    return jsonify(_status_payload())


@app.post("/api/runs")
def start_run():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Envía los requerimientos como JSON."), 400
    requirement = payload.get("requirement")
    if not isinstance(requirement, str) or not requirement.strip():
        return jsonify(error="Escribe los requerimientos antes de iniciar."), 400
    requirement = requirement.strip()
    if len(requirement) > 2000:
        return jsonify(error="Los requerimientos no pueden superar 2000 caracteres."), 400

    with STATE_LOCK:
        if STATE["status"] in {"ejecutando", "requiere_aprobacion"}:
            return jsonify(error="Ya hay una ejecución activa."), 409
        STATE.update({
            "run_id": STATE["run_id"] + 1,
            "status": "ejecutando",
            "requirement": requirement,
            "started_at": _now(),
            "finished_at": None,
            "current_agent": None,
            "approval_stage": None,
            "approval_decision": None,
            "approval_history": [],
            "agent_states": {name: "pendiente" for name in AGENT_NAMES},
            "metrics": None,
            "error": None,
        })
        thread = Thread(target=_run_pipeline, args=(requirement,), daemon=True)
        thread.start()

    return jsonify(_status_payload()), 202


@app.post("/api/approval")
def approve_stage():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("approved"), bool):
        return jsonify(error="Indica approved como true o false."), 400

    with STATE_LOCK:
        if STATE["status"] != "requiere_aprobacion":
            return jsonify(error="No hay una etapa esperando aprobación."), 409
        decision = payload["approved"]
        stage = STATE["approval_stage"]
        STATE["approval_decision"] = decision
        STATE["approval_history"].append({
            "etapa": stage,
            "aprobada": decision,
            "fecha": _now(),
        })
        STATE["status"] = "ejecutando"
        APPROVAL_EVENT.set()
    return jsonify(_status_payload())


@app.get("/api/artifacts/<artifact_id>")
def download_artifact(artifact_id: str):
    artifact = ARTIFACTS.get(artifact_id)
    if artifact is None:
        abort(404)
    label, path = artifact
    if not path.is_file():
        abort(404)
    return send_file(path, as_attachment=True, download_name=path.name)


@app.get("/api/artifacts/<artifact_id>/preview")
def preview_artifact(artifact_id: str):
    artifact = ARTIFACTS.get(artifact_id)
    if artifact is None:
        abort(404)
    _, path = artifact
    if not path.is_file():
        abort(404)
    return send_file(path, as_attachment=False, mimetype="text/plain")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
