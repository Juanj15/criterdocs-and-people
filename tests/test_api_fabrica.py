"""Fábrica de la aplicación: escoge memoria o PostgreSQL al arrancar (BD-02, CDP-59)."""
from fastapi.testclient import TestClient

from app.api.contenedor import construir_contenedor
from app.api.main import app, crear_app
from app.configuracion import Configuracion
from app.persistencia.repositorio_colaborador import RepositorioColaboradorMemoria
from app.persistencia.repositorio_contrato import RepositorioContratoMemoria
from app.persistencia.repositorio_plantilla import RepositorioPlantillaMemoria
from app.persistencia.sql.repositorio_colaborador import RepositorioColaboradorSQL
from app.persistencia.sql.repositorio_contrato import RepositorioContratoSQL
from app.persistencia.sql.repositorio_plantilla import RepositorioPlantillaSQL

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


def test_con_cdp_bd_url_el_contenedor_usa_los_repositorios_de_postgresql():
    """No hace falta Docker: la conexión solo se abre cuando se hace la primera consulta."""
    configuracion = Configuracion(bd_url="postgresql+psycopg://cdp:clave@localhost:5433/cdp")

    repositorios = construir_contenedor(configuracion).repositorios

    assert isinstance(repositorios.colaboradores, RepositorioColaboradorSQL)
    assert isinstance(repositorios.contratos, RepositorioContratoSQL)
    assert isinstance(repositorios.plantillas, RepositorioPlantillaSQL)
    assert repositorios.motor.url.database == "cdp"


def test_en_memoria_no_hay_motor_de_base_de_datos():
    assert construir_contenedor(Configuracion()).repositorios.motor is None
