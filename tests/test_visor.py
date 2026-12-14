"""El visor se genera, es autocontenido y no se rompe con texto hostil dentro de una traza."""
import json

from conciliacion import trazas, visor


def test_visor_autocontenido(tmp_path, monkeypatch):
    monkeypatch.setattr(trazas, "CARPETA", tmp_path)
    monkeypatch.setattr(visor, "SALIDA", tmp_path / "index.html")
    hostil = {"escenario": "E1", "descripcion": "</script><script>alert(1)</script>", "modelo": "x",
              "fecha": "2026-12-14T10:00:00", "origen": "demo", "pasos": [], "diferencias": [],
              "informe": {"cuentas": [], "pasos": 0, "latencia_s": 0, "costo_usd": 0, "ajustes_propuestos": []},
              "workflow": None, "esperado": [], "puntaje": {"acierto": True}}
    (tmp_path / "t.json").write_text(json.dumps(hostil), encoding="utf-8")
    html = open(visor.generar(), encoding="utf-8").read()
    assert "<script>alert(1)" not in html          # el JSON incrustado no cierra el <script>
    assert "cdn.jsdelivr" not in html and "font/woff2;base64" in html  # sin dependencias externas
