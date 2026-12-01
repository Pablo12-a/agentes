# Sistema multiagente DevSecOps (prototipo)

Agentes: Analista -> Disenador -> Programador -> Tester -> Security -> DevOps -> Monitor, coordinados por un Orquestador
con puntos de supervision humana. Proyecto de ejemplo: tienda en linea (Flask).

## Ejecutar
    pip install -r requirements.txt
    python run.py            # pide aprobacion humana (s/n)
    python run.py --auto     # sin preguntas (lo que usa CI/CD)

Con LLM real (opcional): define ANTHROPIC_API_KEY y vuelve a ejecutar.
Sin la clave funciona en modo simulado con plantillas.

## Panel web
    python dashboard.py

Abre http://127.0.0.1:5000 para iniciar el pipeline desde el navegador,
aprobar historias y despliegue, consultar pruebas, seguridad y monitoreo,
y descargar los archivos generados. El panel escucha solo en tu computadora.

## Resultados
- salida/tienda/        -> historias, diseno, app.py, tests, Dockerfile, ci.yml generados
- salida/metricas.json  -> lead time, cobertura, vulnerabilidades, latencia, etc.
