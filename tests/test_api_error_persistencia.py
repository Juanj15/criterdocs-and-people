"""Si el repositorio falla fuera de un try del servicio, la API responde un 500 controlado.

Con PostgreSQL pueden fallar las lecturas y los guardados que en memoria nunca
fallaban. Para no cambiar los grafos de la RTF3, ese ErrorPersistencia lo maneja
la API (decisión del cierre, CDP-61).
"""
import logging
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.api.main import crear_app
from app.configuracion import Configuracion
from app.persistencia.repositorio_colaborador import ErrorPersistencia
from tests.test_api_documentos import PDF, TIPOS

ADMIN = {"X-Rol": "ADMINISTRATIVO"}
ERROR_CONTROLADO = {
    "codigo": "ERROR_PERSISTENCIA",
    "mensaje": "No fue posible completar la operación, intente de nuevo", "detalle": []}
SOFIA = {
    "nombre_completo": "Sofía Ramírez", "numero_documento": "64000001",
    "correo": "sofia@correo.com", "banco": "Davivienda", "numero_cuenta": "4500998877",
    "proyecto": "Soy Digital", "cargo": "Formadora", "fecha_inicio": "2026-11-01",
    "fecha_fin": "2027-04-30", "forma_pago": "HONORARIO_MENSUAL", "valor_mensual": "2800000",
}


@pytest.fixture
def aplicacion():
    """Aplicación en memoria solo para esta prueba."""
    return crear_app(Configuracion())


@pytest.fixture
def cliente(aplicacion):
    return TestClient(aplicacion)


def test_falla_la_lectura_del_repositorio(aplicacion, cliente, caplog):
    repositorio = aplicacion.state.contenedor.repositorios.colaboradores

    with patch.object(repositorio, "buscar_por_id",
                      side_effect=ErrorPersistencia("se cayó la conexión")), \
            caplog.at_level(logging.ERROR):
        respuesta = cliente.get("/colaboradores/1", headers=ADMIN)

    assert respuesta.status_code == 500
    assert respuesta.json() == ERROR_CONTROLADO
    assert "se cayó la conexión" in caplog.text


def test_falla_el_guardado_al_cambiar_el_estado(aplicacion, cliente):
    id_colaborador = cliente.post("/colaboradores", json=SOFIA, headers=ADMIN).json()[
        "id_colaborador"]
    repositorio = aplicacion.state.contenedor.repositorios.colaboradores

    with patch.object(repositorio, "guardar", side_effect=ErrorPersistencia("disco lleno")):
        respuesta = cliente.patch(f"/colaboradores/{id_colaborador}/estado",
                                  json={"estado": "INACTIVO"}, headers=ADMIN)

    ficha = cliente.get(f"/colaboradores/{id_colaborador}", headers=ADMIN).json()
    assert respuesta.status_code == 500
    assert respuesta.json() == ERROR_CONTROLADO
    assert ficha["colaborador"]["estado"] == "ACTIVO"


def test_falla_el_guardado_del_contrato_en_el_camino_c7(aplicacion, cliente):
    """El C7 de HU-02 guarda fuera del try: el error lo convierte la API, no el servicio."""
    id_colaborador = cliente.post("/colaboradores", json=SOFIA, headers=ADMIN).json()[
        "id_colaborador"]
    for tipo in TIPOS:
        cliente.post(f"/colaboradores/{id_colaborador}/documentos", data={"tipo": tipo},
                     files={"archivo": ("soporte.pdf", PDF, "application/pdf")}, headers=ADMIN)
    ficha = cliente.get(f"/colaboradores/{id_colaborador}", headers=ADMIN).json()["colaborador"]
    id_vinculacion = ficha["vinculaciones"][0]["id_vinculacion"]
    contratos = aplicacion.state.contenedor.repositorios.contratos

    with patch.object(contratos, "guardar", side_effect=ErrorPersistencia("sin conexión")):
        respuesta = cliente.post(
            f"/colaboradores/{id_colaborador}/vinculaciones/{id_vinculacion}/contrato",
            headers=ADMIN)

    historial = cliente.get(f"/colaboradores/{id_colaborador}/contratos", headers=ADMIN).json()
    assert respuesta.status_code == 500
    assert respuesta.json() == ERROR_CONTROLADO
    assert historial["contratos"] == []
