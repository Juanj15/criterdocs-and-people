"""La API completa con TestClient y la base real (CDP-62).

Son los mismos servicios de siempre: lo único que cambia es que la aplicación se
crea con CDP_BD_URL y los repositorios guardan en PostgreSQL.
"""
import pytest
from fastapi.testclient import TestClient

from app.api.main import crear_app
from app.configuracion import Configuracion
from tests.integracion.conftest import URL_PRUEBAS

pytestmark = pytest.mark.integracion

ADMIN = {"X-Rol": "ADMINISTRATIVO"}
DIRECCION = {"X-Rol": "DIRECCION"}
TIPOS = ("CEDULA", "CERTIFICACION_BANCARIA", "RUT", "HOJA_DE_VIDA")
LAURA = {
    "nombre_completo": "Laura Gómez", "numero_documento": "1037654321",
    "correo": "laura.gomez@correo.com", "banco": "Bancolombia", "numero_cuenta": "12345678901",
    "proyecto": "Conecta Futuro", "cargo": "Docente", "fecha_inicio": "2026-11-01",
    "fecha_fin": "2027-04-30", "forma_pago": "HONORARIO_MENSUAL", "valor_mensual": "3000000",
}


def registrar(cliente, **cambios):
    """Registra a Laura y devuelve (id_colaborador, id_vinculacion)."""
    respuesta = cliente.post("/colaboradores", json={**LAURA, **cambios}, headers=ADMIN)
    id_colaborador = respuesta.json()["id_colaborador"]
    ficha = cliente.get(f"/colaboradores/{id_colaborador}", headers=ADMIN).json()["colaborador"]
    return id_colaborador, ficha["vinculaciones"][0]["id_vinculacion"]


def cargar_documentos(cliente, id_colaborador, tipos=TIPOS):
    """Carga los documentos de soporte indicados."""
    for tipo in tipos:
        cliente.post(f"/colaboradores/{id_colaborador}/documentos", data={"tipo": tipo},
                     files={"archivo": (f"{tipo}.pdf", b"%PDF-1.4 soporte", "application/pdf")},
                     headers=ADMIN)


def test_registrar_consultar_y_editar(cliente_bd):
    id_colaborador, _ = registrar(cliente_bd)

    repetido = cliente_bd.post("/colaboradores", json=LAURA, headers=ADMIN)
    edicion = cliente_bd.patch(f"/colaboradores/{id_colaborador}", json={"banco": "Davivienda"},
                               headers=ADMIN)
    ficha = cliente_bd.get(f"/colaboradores/{id_colaborador}", headers=DIRECCION).json()

    assert repetido.status_code == 409
    assert edicion.status_code == 200
    assert ficha["colaborador"]["banco"] == "Davivienda"
    assert ficha["colaborador"]["numero_cuenta"] == "*******8901"
    assert ficha["colaborador"]["vinculaciones"][0]["fecha_fin"] == "2027-04-30"


def test_segundo_proyecto_y_cambio_de_estado(cliente_bd):
    id_colaborador, _ = registrar(cliente_bd)
    soy_digital = {"proyecto": "Soy Digital", "cargo": "Analista", "fecha_inicio": "2026-12-01",
                   "fecha_fin": "2027-05-31", "forma_pago": "VALOR_TOTAL_DIVIDIDO",
                   "valor_total": "18000000", "numero_meses": 6}

    agregado = cliente_bd.post(f"/colaboradores/{id_colaborador}/vinculaciones",
                               json=soy_digital, headers=ADMIN)
    cruzado = cliente_bd.post(f"/colaboradores/{id_colaborador}/vinculaciones",
                              json=soy_digital, headers=ADMIN)
    inactivo = cliente_bd.patch(f"/colaboradores/{id_colaborador}/estado",
                                json={"estado": "INACTIVO"}, headers=ADMIN)
    ficha = cliente_bd.get(f"/colaboradores/{id_colaborador}", headers=ADMIN).json()

    assert (agregado.status_code, cruzado.status_code, inactivo.status_code) == (201, 409, 200)
    assert ficha["colaborador"]["estado"] == "INACTIVO"
    assert [v["proyecto"] for v in ficha["colaborador"]["vinculaciones"]] == [
        "Conecta Futuro", "Soy Digital"]


def test_documentos_contrato_historial_y_descarga(cliente_bd):
    id_colaborador, id_vinculacion = registrar(cliente_bd)
    ruta = f"/colaboradores/{id_colaborador}/vinculaciones/{id_vinculacion}/contrato"

    cargar_documentos(cliente_bd, id_colaborador, TIPOS[:3])
    incompleto = cliente_bd.post(ruta, headers=ADMIN)
    cargar_documentos(cliente_bd, id_colaborador, TIPOS[3:])
    documentos = cliente_bd.get(f"/colaboradores/{id_colaborador}/documentos", headers=ADMIN)
    generado = cliente_bd.post(ruta, headers=ADMIN)
    repetido = cliente_bd.post(ruta, headers=ADMIN)
    historial = cliente_bd.get(f"/colaboradores/{id_colaborador}/contratos", headers=DIRECCION)
    descarga = cliente_bd.get(f"/contratos/{generado.json()['contrato']['id_contrato']}/pdf",
                              headers=ADMIN)

    assert incompleto.status_code == 422
    assert incompleto.json()["detalle"] == ["Hoja de vida con soportes"]
    assert documentos.json()["completos"] is True
    assert generado.status_code == 201
    assert repetido.status_code == 409 and repetido.json()["codigo"] == "CONTRATO_EXISTENTE"
    assert [c["numero"] for c in historial.json()["contratos"]] == [
        generado.json()["contrato"]["numero"]]
    assert descarga.headers["content-type"] == "application/pdf"
    assert descarga.content.startswith(b"%PDF") and b"3.000.000" in descarga.content


def test_los_datos_siguen_ahi_al_reiniciar_la_aplicacion(cliente_bd):
    id_colaborador, id_vinculacion = registrar(cliente_bd)
    cargar_documentos(cliente_bd, id_colaborador)
    cliente_bd.post(f"/colaboradores/{id_colaborador}/vinculaciones/{id_vinculacion}/contrato",
                    headers=ADMIN)

    reiniciada = TestClient(crear_app(Configuracion(bd_url=URL_PRUEBAS)))
    ficha = reiniciada.get(f"/colaboradores/{id_colaborador}", headers=ADMIN)
    historial = reiniciada.get(f"/colaboradores/{id_colaborador}/contratos", headers=ADMIN)

    assert ficha.json()["colaborador"]["nombre_completo"] == "Laura Gómez"
    assert len(historial.json()["contratos"]) == 1


def test_con_la_base_caida_la_api_responde_un_500_controlado():
    sin_base = TestClient(crear_app(Configuracion(
        bd_url="postgresql+psycopg://cdp:cdp_local@127.0.0.1:1/cdp?connect_timeout=2")))

    respuesta = sin_base.get("/colaboradores/1", headers=ADMIN)

    assert respuesta.status_code == 500
    assert respuesta.json() == {
        "codigo": "ERROR_PERSISTENCIA",
        "mensaje": "No fue posible completar la operación, intente de nuevo", "detalle": []}
