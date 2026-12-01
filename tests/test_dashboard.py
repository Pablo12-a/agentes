import time

import dashboard


def _wait_for_status(client, status, timeout=3):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get("/api/status")
        if response.json["status"] == status:
            return response.json
        time.sleep(0.02)
    raise AssertionError(f"El panel no alcanzó el estado {status!r}")


def setup_function():
    with dashboard.STATE_LOCK:
        dashboard.STATE.update({
            "run_id": 0,
            "status": "inactivo",
            "requirement": "",
            "started_at": None,
            "finished_at": None,
            "current_agent": None,
            "approval_stage": None,
            "approval_decision": None,
            "approval_history": [],
            "agent_states": {name: "pendiente" for name in dashboard.AGENT_NAMES},
            "metrics": None,
            "error": None,
        })
    dashboard.APPROVAL_EVENT.clear()


def test_dashboard_renders_and_rejects_empty_requirements():
    client = dashboard.app.test_client()

    page = client.get("/")
    response = client.post("/api/runs", json={"requirement": "  "})

    assert page.status_code == 200
    assert b"Panel " in page.data
    assert response.status_code == 400
    assert "requerimientos" in response.json["error"]


def test_pipeline_waits_for_human_approval(monkeypatch):
    def fake_pipeline(auto, requerimientos, approval_callback, progress_callback):
        assert auto is False
        assert requerimientos == "Crear un sistema de inventario"
        progress_callback({"agente": "Analista", "estado": "ejecutando"})
        approved = approval_callback("historias de usuario")
        progress_callback({"agente": "Analista", "estado": "completado"})
        return {"pipeline_exitoso": True} if approved else None

    monkeypatch.setattr(dashboard, "ejecutar_pipeline", fake_pipeline)
    client = dashboard.app.test_client()

    started = client.post(
        "/api/runs",
        json={"requirement": "Crear un sistema de inventario"},
    )
    waiting = _wait_for_status(client, "requiere_aprobacion")
    duplicate = client.post("/api/runs", json={"requirement": "Otro sistema"})

    assert started.status_code == 202
    assert waiting["approval_stage"] == "historias de usuario"
    assert duplicate.status_code == 409

    approved = client.post("/api/approval", json={"approved": True})
    completed = _wait_for_status(client, "completado")

    assert approved.status_code == 200
    assert completed["approval_history"][0]["aprobada"] is True
    assert completed["agent_states"]["Analista"] == "completado"


def test_pipeline_can_be_rejected_from_the_dashboard(monkeypatch):
    def fake_pipeline(auto, requerimientos, approval_callback, progress_callback):
        return None if not approval_callback("historias de usuario") else {"pipeline_exitoso": True}

    monkeypatch.setattr(dashboard, "ejecutar_pipeline", fake_pipeline)
    client = dashboard.app.test_client()

    client.post("/api/runs", json={"requirement": "Crear una aplicación segura"})
    _wait_for_status(client, "requiere_aprobacion")
    response = client.post("/api/approval", json={"approved": False})
    cancelled = _wait_for_status(client, "cancelado")

    assert response.status_code == 200
    assert cancelled["approval_history"][0]["aprobada"] is False


def test_artifact_preview_only_serves_allowlisted_files(tmp_path, monkeypatch):
    artifact = tmp_path / "historias.md"
    artifact.write_text("# Historias de prueba", encoding="utf-8")
    monkeypatch.setitem(dashboard.ARTIFACTS, "test-historias", ("Historias", artifact))
    client = dashboard.app.test_client()

    preview = client.get("/api/artifacts/test-historias/preview")
    unknown = client.get("/api/artifacts/secret/preview")

    assert preview.status_code == 200
    assert preview.text == "# Historias de prueba"
    assert unknown.status_code == 404
