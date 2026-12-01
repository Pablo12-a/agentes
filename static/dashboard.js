const agents = [
  { id: "Analista", label: "Analista", tag: "REQ" },
  { id: "Disenador", label: "Diseñador", tag: "ARC" },
  { id: "Programador", label: "Programador", tag: "DEV" },
  { id: "Tester", label: "Tester", tag: "TST" },
  { id: "Security", label: "Security", tag: "SEC" },
  { id: "DevOps", label: "DevOps", tag: "OPS" },
  { id: "Monitor", label: "Monitor", tag: "MON" },
];

const $ = (id) => document.getElementById(id);
let polling = false;
let toastTimer;

function showToast(message) {
  const toast = $("toast");
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("show"), 3200);
}

function setText(id, value) {
  $(id).textContent = value;
}

function valueOrDash(value, suffix = "") {
  return value === null || value === undefined ? "—" : `${value}${suffix}`;
}

function formatDate(value) {
  if (!value) return "Sin ejecuciones en esta sesión";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Última ejecución registrada"
    : `Última actividad: ${date.toLocaleString("es-MX", { dateStyle: "short", timeStyle: "short" })}`;
}

function renderStatus(data) {
  const labels = {
    inactivo: "Listo para iniciar",
    ejecutando: data.current_agent
      ? `Ejecutando: ${agents.find((agent) => agent.id === data.current_agent)?.label || data.current_agent}`
      : "Pipeline en ejecución",
    requiere_aprobacion: "Esperando tu aprobación",
    completado: "Ejecución completada",
    fallido: "Ejecución fallida",
    cancelado: "Ejecución cancelada",
  };
  const status = data.status || "inactivo";
  setText("statusBadge", labels[status] || status);
  setText(
    "lastRunText",
    !data.run_id && data.metrics
      ? "Resultados cargados desde salida/metricas.json"
      : formatDate(data.finished_at || data.started_at),
  );
  setText(
    "heroRunLabel",
    data.run_id ? `#${String(data.run_id).padStart(2, "0")} última ejecución` : data.metrics ? "Resultados guardados" : "#00 última ejecución",
  );
  setText("runNumberBadge", data.run_id ? `Ejecución #${data.run_id}` : data.metrics ? "Resultados locales" : "Sin ejecución");

  const pulse = document.querySelector(".status-pulse");
  pulse.classList.toggle("busy", status === "ejecutando" || status === "requiere_aprobacion");
  pulse.classList.toggle("bad", status === "fallido");
  $("modeBadge").classList.toggle("real", data.llm_mode === "real");
  $("modeBadge").lastChild.textContent = data.llm_mode === "real" ? " Modo LLM real" : " Modo simulado";

  const active = status === "ejecutando" || status === "requiere_aprobacion";
  $("runButton").disabled = active;
  setText("runButtonText", active ? "Ejecución activa" : "Ejecutar pipeline");
  $("errorCard").hidden = status !== "fallido";
  if (status === "fallido") {
    const message = data.error || "Las pruebas o el análisis de seguridad no aprobaron el pipeline.";
    setText("errorMessage", message);
  }
}

function renderAgents(data) {
  const states = data.agent_states || {};
  const completed = agents.filter((agent) => states[agent.id] === "completado").length;
  setText("agentProgress", `${completed} de 7 completados`);
  $("agentFlow").replaceChildren();

  for (const [index, agent] of agents.entries()) {
    const status = states[agent.id] || "pendiente";
    const terminal = ["completado", "fallido", "cancelado"].includes(data.status);
    const shownStatus = status === "pendiente" && terminal ? "omitido" : status;
    const step = document.createElement("div");
    step.className = "agent-step";
    if (status === "completado") step.classList.add("done");
    if (status === "ejecutando") step.classList.add("in_progress");
    if (status === "fallido") step.classList.add("failed");

    const node = document.createElement("div");
    node.className = "agent-node";
    node.textContent = status === "completado" ? "✓" : status === "fallido" ? "!" : agent.tag;
    const name = document.createElement("span");
    name.className = "agent-name";
    name.textContent = agent.label;
    const caption = document.createElement("small");
    caption.className = "agent-caption";
    caption.textContent = {
      completado: "Completado",
      ejecutando: "En proceso",
      fallido: "Fallido",
      omitido: "Omitido",
      pendiente: "Pendiente",
    }[shownStatus] || "Pendiente";
    step.append(node, name, caption);
    $("agentFlow").append(step);
  }
}

function renderMetrics(metrics) {
  if (!metrics) {
    for (const id of ["leadTime", "coverage", "passedTests", "highRisks", "securityCount", "passedDetail", "failedDetail", "coverageDetail", "latencyValue", "requestValue", "errorValue", "maxLatencyValue"]) {
      setText(id, "—");
    }
    setText("failedTests", "sin fallos");
    setText("testSummary", "Esperando ejecución");
    setText("securitySummary", "Análisis pendiente");
    setText("securityHeadline", "Esperando análisis");
    setText("securityDescription", "El agente Security revisará el código generado.");
    setText("banditBadge", "Pendiente");
    setText("testsBadge", "Pendiente");
    setText("monitorBadge", "Pendiente");
    $("banditBadge").className = "mini-badge neutral";
    $("testsBadge").className = "mini-badge neutral";
    $("monitorBadge").className = "mini-badge neutral";
    $("coverageBar").style.width = "0%";
    $("securityFindings").className = "findings-list empty-state";
    $("securityFindings").textContent = "Los hallazgos aparecerán aquí al finalizar.";
    $("testLog").textContent = "El resumen de Pytest aparecerá aquí.";
    $("monitorAlerts").textContent = "Se mide la API con peticiones locales de prueba.";
    $("monitorAlerts").classList.remove("alert");
    $("activityList").className = "activity-list empty-state";
    $("activityList").textContent = "Inicia el pipeline para ver el registro de agentes.";
    renderArtifacts([]);
    return;
  }

  setText("leadTime", valueOrDash(metrics.lead_time_s));
  setText("coverage", valueOrDash(metrics.cobertura_pct));
  setText("coverageDetail", valueOrDash(metrics.cobertura_pct, "%"));
  setText("passedTests", valueOrDash(metrics.tests_pasados));
  setText("failedTests", `${metrics.tests_fallados ?? 0} fallidas`);
  setText("passedDetail", valueOrDash(metrics.tests_pasados));
  setText("failedDetail", valueOrDash(metrics.tests_fallados));
  setText("highRisks", valueOrDash(metrics.vulnerabilidades_altas));
  setText("securityCount", valueOrDash(metrics.vulnerabilidades_altas));
  setText("testSummary", `${metrics.tests_fallados ?? 0} fallidas`);
  setText("securitySummary", metrics.vulnerabilidades_altas === 0 ? "Sin riesgos altos" : "Requiere revisión");
  $("coverageBar").style.width = `${Math.max(0, Math.min(100, metrics.cobertura_pct || 0))}%`;

  const testsPassed = metrics.tests_fallados === 0;
  setText("testsBadge", testsPassed ? "Pruebas aprobadas" : "Pruebas fallidas");
  $("testsBadge").className = `mini-badge ${testsPassed ? "good" : "bad"}`;
  setText("testLog", metrics.pruebas_log || "Sin registro detallado de pruebas.");

  const findings = metrics.hallazgos_seguridad || [];
  const highRisk = metrics.vulnerabilidades_altas > 0;
  setText("securityHeadline", highRisk ? "Revisión requerida" : "Sin riesgos altos detectados");
  setText("securityDescription", `${findings.length} hallazgo(s) registrados por el análisis estático.`);
  $("securityFindings").replaceChildren();
  $("securityFindings").className = "findings-list";
  if (!findings.length) {
    $("securityFindings").className = "findings-list empty-state";
    $("securityFindings").textContent = "Sin hallazgos de seguridad registrados.";
  } else {
    for (const finding of findings) {
      const row = document.createElement("div");
      row.className = "finding";
      const severity = document.createElement("span");
      severity.className = `finding-severity ${finding.severidad === "ALTA" ? "high" : ""}`;
      severity.textContent = finding.severidad || "REVISAR";
      const description = document.createElement("p");
      const location = finding.linea ? ` · línea ${finding.linea}` : "";
      description.textContent = `${finding.detalle || "Hallazgo"}${location}`;
      row.append(severity, description);
      $("securityFindings").append(row);
    }
  }

  const bandit = metrics.bandit || {};
  const banditIssues = bandit.issues || 0;
  setText("banditBadge", bandit.disponible ? `${banditIssues} Bandit` : "No disponible");
  $("banditBadge").className = `mini-badge ${bandit.disponible && banditIssues === 0 ? "good" : banditIssues ? "warn" : "neutral"}`;

  const monitor = metrics.monitoreo;
  if (!monitor) {
    for (const id of ["latencyValue", "requestValue", "errorValue", "maxLatencyValue"]) setText(id, "—");
    setText("monitorBadge", "No ejecutado");
    $("monitorBadge").className = "mini-badge neutral";
    setText("monitorAlerts", "El monitoreo no se ejecutó en esta corrida.");
  } else {
    setText("latencyValue", valueOrDash(monitor.latencia_media_ms));
    setText("requestValue", valueOrDash(monitor.peticiones));
    setText("errorValue", valueOrDash(monitor.errores_5xx));
    setText("maxLatencyValue", valueOrDash(monitor.latencia_max_ms));
    const alerts = monitor.alertas || [];
    setText("monitorBadge", alerts.length ? `${alerts.length} alerta(s)` : "Saludable");
    $("monitorBadge").className = `mini-badge ${alerts.length ? "warn" : "good"}`;
    setText("monitorAlerts", alerts.length ? alerts.join(" · ") : "Sin alertas de latencia.");
    $("monitorAlerts").classList.toggle("alert", alerts.length > 0);
  }

  renderActivity(metrics.bitacora || []);
}

function renderActivity(log) {
  const list = $("activityList");
  list.replaceChildren();
  if (!log.length) {
    list.className = "activity-list empty-state";
    list.textContent = "Sin agentes registrados.";
    return;
  }
  list.className = "activity-list";
  for (const item of log) {
    const row = document.createElement("div");
    row.className = "activity-row";
    const mark = document.createElement("span");
    mark.className = "activity-mark";
    mark.textContent = item.ok ? "✓" : "!";
    const detail = document.createElement("div");
    const name = document.createElement("strong");
    name.textContent = item.agente;
    const status = document.createElement("small");
    status.textContent = item.ok ? "Etapa completada" : "Etapa fallida";
    detail.append(name, status);
    const time = document.createElement("span");
    time.className = "activity-time";
    time.textContent = `${item.segundos ?? 0}s`;
    row.append(mark, detail, time);
    list.append(row);
  }
}

function renderArtifacts(artifacts) {
  const list = $("artifactList");
  list.replaceChildren();
  if (!artifacts.length) {
    list.className = "artifact-grid";
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "Los documentos, el código y las métricas aparecerán aquí.";
    list.append(empty);
    return;
  }
  list.className = "artifact-grid";
  for (const artifact of artifacts) {
    const link = document.createElement("a");
    link.className = "artifact-link";
    link.href = `/api/artifacts/${encodeURIComponent(artifact.id)}`;
    const icon = document.createElement("span");
    icon.className = "artifact-icon";
    icon.textContent = artifact.id === "metricas" ? "JSON" : "FILE";
    const description = document.createElement("span");
    const label = document.createElement("strong");
    label.textContent = artifact.label;
    const hint = document.createElement("small");
    hint.textContent = "Descargar archivo";
    description.append(label, hint);
    link.append(icon, description);
    list.append(link);
  }
}

function renderApproval(data) {
  const waiting = data.status === "requiere_aprobacion";
  $("approvalCard").hidden = !waiting;
  if (!waiting) return;
  const stage = data.approval_stage;
  $("approvalReviewLink").hidden = stage !== "historias de usuario";
  setText("approvalTitle", stage === "historias de usuario" ? "Revisa las historias de usuario" : "Autoriza la etapa de despliegue");
  setText(
    "approvalDescription",
    stage === "historias de usuario"
      ? "El Analista terminó. Revisa las historias generadas antes de continuar con diseño y código."
      : "Pruebas y análisis de seguridad finalizaron. Autoriza para generar Docker, CI y ejecutar monitoreo.",
  );
}

function render(data) {
  renderStatus(data);
  renderAgents(data);
  renderMetrics(data.metrics);
  renderApproval(data);
  renderArtifacts(data.available_artifacts || []);
  if (data.run_id) setText("charCount", `${$("requirements").value.length} / 2000`);
}

async function refreshStatus() {
  if (polling) return;
  polling = true;
  try {
    const response = await fetch("/api/status", { cache: "no-store" });
    if (!response.ok) throw new Error("No se pudo consultar el estado del panel.");
    render(await response.json());
  } catch (error) {
    showToast(error.message);
  } finally {
    polling = false;
  }
}

async function sendApproval(approved) {
  $("approveButton").disabled = true;
  $("rejectButton").disabled = true;
  try {
    const response = await fetch("/api/approval", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ approved }),
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error || "No se pudo registrar la aprobación.");
    render(body);
    showToast(approved ? "Aprobación registrada." : "Etapa rechazada.");
  } catch (error) {
    showToast(error.message);
  } finally {
    $("approveButton").disabled = false;
    $("rejectButton").disabled = false;
    refreshStatus();
  }
}

$("requirements").addEventListener("input", (event) => {
  setText("charCount", `${event.target.value.length} / 2000`);
});

$("requirementsForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("runButton").disabled = true;
  try {
    const response = await fetch("/api/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ requirement: $("requirements").value }),
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error || "No se pudo iniciar el pipeline.");
    render(body);
    showToast("Pipeline iniciado en segundo plano.");
  } catch (error) {
    showToast(error.message);
    $("runButton").disabled = false;
  }
});

$("approveButton").addEventListener("click", () => sendApproval(true));
$("rejectButton").addEventListener("click", () => sendApproval(false));

setText("charCount", `${$("requirements").value.length} / 2000`);
refreshStatus();
window.setInterval(refreshStatus, 1500);
