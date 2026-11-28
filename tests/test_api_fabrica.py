"""Fábrica de la aplicación: escoge memoria o PostgreSQL al arrancar (BD-02, CDP-59)."""
import pytest
from fastapi.testclient import TestClient

from app.api.contenedor import construir_contenedor
from app.api.main import app, crear_app
from app.configuracion import Configuracion, ConfiguracionInvalida
from app.persistencia.repositorio_colaborador import RepositorioColaboradorMemoria
from app.persistencia.repositorio_contrato import RepositorioContratoMemoria
from app.persistencia.repositorio_plantilla import RepositorioPlantillaMemoria

ADMIN = {"X-Rol": "ADMINISTRATIVO"}
SOFIA = {
    "nombre_completo": "Sofía Ramírez", "numero_documento": "63000001",
    "correo": "sofia@correo.com", "banco": "Davivienda", "numero_cuenta": "4500998877",
    "proyecto": "Soy Digital", "cargo": "Formadora", "fecha_inicio": "2026-11-01",
    "fecha_fin": "2027-04-30", "forma_pago": "HONORARIO_MENSUAL", "valor_mensual": "2800000",
}


def test_sin_cdp_bd_url_el_contenedor_usa_los_repositorios_en_memoria():
    repositorios = construir_contenedor(Configuracion()).repositorios

    assert isinstance(repositorios.colaboradores, RepositorioColaboradorMemoria)
    assert isinstance(repositorios.contratos, RepositorioContratoMemoria)
    assert isinstance(repositorios.plantillas, RepositorioPlantillaMemoria)


def test_la_aplicacion_de_las_pruebas_corre_en_memoria():
    repositorios = app.state.contenedor.repositorios

    assert isinstance(repositorios.colaboradores, RepositorioColaboradorMemoria)


def test_cada_aplicacion_tiene_sus_propios_datos():
    primera = TestClient(crear_app(Configuracion()))
    segunda = TestClient(crear_app(Configuracion()))

    registro = primera.post("/colaboradores", json=SOFIA, headers=ADMIN)
    id_colaborador = registro.json()["id_colaborador"]

    assert registro.status_code == 201
    assert primera.get(f"/colaboradores/{id_colaborador}", headers=ADMIN).status_code == 200
    assert segunda.get(f"/colaboradores/{id_colaborador}", headers=ADMIN).status_code == 404


def test_con_cdp_bd_url_avisa_que_faltan_los_repositorios_de_postgresql():
    configuracion = Configuracion(bd_url="postgresql+psycopg://cdp:clave@localhost:5433/cdp")

    with pytest.raises(ConfiguracionInvalida, match="CDP-61"):
        crear_app(configuracion)
