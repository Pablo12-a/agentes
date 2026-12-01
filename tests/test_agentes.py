from orquestador import main


def test_pipeline_completo():
    m = main(auto=True)
    assert m["pipeline_exitoso"]
    assert m["cobertura_pct"] >= 80
    assert m["vulnerabilidades_altas"] == 0
