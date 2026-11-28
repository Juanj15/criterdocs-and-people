"""Pruebas de HU-06: historial documental del colaborador (CDP-67, CDP-68).

Caminos de docs/pruebas/HU-06.md: H1 a H3 de ServicioTrazabilidad.historial() y E1 a E3
del método de apoyo estado_del_envio(). Al final, el endpoint y la sección de la ficha.
"""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.api.main import crear_app
from app.configuracion import Configuracion
from app.dominio.entidades import (EstadoEnvio, EventoTrazabilidad, RegistroTrazabilidad,
                                   TipoDocumentoGenerado)
from app.persistencia.repositorio_contrato import RepositorioContratoMemoria
from app.persistencia.repositorio_cuenta_cobro import RepositorioCuentaCobroMemoria
from app.persistencia.repositorio_trazabilidad import RepositorioTrazabilidadMemoria
from app.servicios.servicio_cuenta_cobro import ServicioCuentaCobro
from app.servicios.servicio_trazabilidad import (ServicioTrazabilidad, agrupar_por_documento,
                                                 estado_del_envio)
from tests.apoyo_cuentas import NOVIEMBRE, Escenario

ADMIN = {"X-Rol": "ADMINISTRATIVO"}
DIRECCION = {"X-Rol": "DIRECCION"}
CONTRATO = TipoDocumentoGenerado.CONTRATO
CUENTA = TipoDocumentoGenerado.CUENTA_COBRO
GENERADO = EventoTrazabilidad.GENERADO
ENVIADO = EventoTrazabilidad.ENVIADO
FALLIDO = EventoTrazabilidad.ENVIO_FALLIDO


def evento(tipo_de_evento, id_documento=1, tipo=CONTRATO, numero="PS-2026-0001",
           minuto=0) -> RegistroTrazabilidad:
    """Evento de un documento de Laura (colaborador 1)."""
    return RegistroTrazabilidad(
        id_colaborador=1, tipo_documento=tipo, numero_documento=numero, evento=tipo_de_evento,
        usuario="ADMINISTRATIVO", id_documento=id_documento,
        fecha_hora=datetime(2026, 11, 27, 10, minuto))


# ---------- estado_del_envio() ----------

@pytest.mark.parametrize("eventos", [
    pytest.param([GENERADO], id="solo-generado"),
    pytest.param([], id="sin-eventos"),
])
def test_e1_sin_eventos_de_envio_el_estado_es_pendiente(eventos):
    assert estado_del_envio([evento(e) for e in eventos]) == EstadoEnvio.PENDIENTE


@pytest.mark.parametrize("eventos", [
    pytest.param([GENERADO, ENVIADO], id="enviado"),
    pytest.param([GENERADO, FALLIDO, ENVIADO], id="reenvio-que-salio-bien"),
])
def test_e2_si_el_ultimo_envio_salio_bien_el_estado_es_enviado(eventos):
    assert estado_del_envio([evento(e) for e in eventos]) == EstadoEnvio.ENVIADO


@pytest.mark.parametrize("eventos", [
    pytest.param([GENERADO, FALLIDO], id="envio-fallido"),
    pytest.param([GENERADO, FALLIDO, FALLIDO], id="dos-fallidos"),
    pytest.param([GENERADO, ENVIADO, FALLIDO], id="fallo-despues-de-enviar"),
])
def test_e3_si_el_ultimo_envio_fallo_el_estado_es_error(eventos):
    assert estado_del_envio([evento(e) for e in eventos]) == EstadoEnvio.ERROR


# ---------- agrupar_por_documento() ----------

def test_agrupar_sin_registros_devuelve_una_lista_vacia():
    assert not agrupar_por_documento([])


def test_agrupar_un_documento_con_varios_eventos():
    registros = [evento(GENERADO, minuto=0), evento(FALLIDO, minuto=1), evento(ENVIADO, minuto=2)]

    documentos = agrupar_por_documento(registros)

    assert len(documentos) == 1
    assert (documentos[0].tipo_documento, documentos[0].id_documento) == (CONTRATO, 1)
    assert documentos[0].numero_documento == "PS-2026-0001"
    assert documentos[0].fecha_generacion == datetime(2026, 11, 27, 10, 0)
    assert documentos[0].estado_envio == EstadoEnvio.ENVIADO
    assert documentos[0].eventos == registros


def test_agrupar_varios_documentos_mezclados_conserva_el_orden():
    registros = [evento(GENERADO, 1, minuto=0), evento(GENERADO, 1, CUENTA, "7", minuto=1),
                 evento(FALLIDO, 1, minuto=2), evento(GENERADO, 2, CUENTA, "8", minuto=3),
                 evento(ENVIADO, 1, CUENTA, "7", minuto=4)]

    documentos = agrupar_por_documento(registros)

    assert [(d.tipo_documento, d.numero_documento, d.estado_envio.value)
            for d in documentos] == [(CONTRATO, "PS-2026-0001", "ERROR"),
                                     (CUENTA, "7", "ENVIADO"), (CUENTA, "8", "PENDIENTE")]
    assert [len(d.eventos) for d in documentos] == [2, 2, 1]


# ---------- ServicioTrazabilidad.historial() ----------

@pytest.fixture
def trazabilidad():
    return RepositorioTrazabilidadMemoria()


@pytest.fixture
def escenario(repositorio, trazabilidad):
    return Escenario(repositorio, RepositorioContratoMemoria(trazabilidad),
                     RepositorioCuentaCobroMemoria(trazabilidad))


@pytest.fixture
def servicio_trazabilidad(repositorio, trazabilidad):
    return ServicioTrazabilidad(repositorio, trazabilidad)


def test_h1_sin_rol_no_se_consulta_el_historial(servicio_trazabilidad, escenario):
    laura = escenario.colaborador("Laura Gómez", "1037654321")

    resultado = servicio_trazabilidad.historial(laura.id_colaborador, None)

    assert resultado.codigo == "ACCESO_NO_AUTORIZADO"


def test_h2_el_colaborador_no_existe(servicio_trazabilidad, auxiliar):
    resultado = servicio_trazabilidad.historial(999, auxiliar)

    assert resultado.codigo == "COLABORADOR_NO_ENCONTRADO"
    assert resultado.mensaje == "El colaborador no existe"


def test_h3_historial_con_un_contrato_y_una_cuenta(servicio_trazabilidad, escenario,
                                                   trazabilidad, direccion):
    laura = escenario.colaborador("Laura Gómez", "1037654321", historicas=6)
    trazabilidad.registrar(RegistroTrazabilidad(
        laura.id_colaborador, CONTRATO, "PS-2026-0001", GENERADO, "ADMINISTRATIVO",
        "Contrato generado", id_documento=1))
    ServicioCuentaCobro(escenario.colaboradores, escenario.contratos,
                        escenario.cuentas).generar_cuentas_del_periodo(NOVIEMBRE)

    resultado = servicio_trazabilidad.historial(laura.id_colaborador, direccion)

    assert resultado.codigo == "TRAZABILIDAD_CONSULTADA"
    assert [(d.tipo_documento, d.numero_documento, d.estado_envio)
            for d in resultado.datos] == [(CONTRATO, "PS-2026-0001", EstadoEnvio.PENDIENTE),
                                          (CUENTA, "7", EstadoEnvio.PENDIENTE)]
    assert [e.evento for e in resultado.datos[1].eventos] == [GENERADO]


def test_h3_un_colaborador_sin_documentos_tiene_el_historial_vacio(servicio_trazabilidad,
                                                                  escenario, auxiliar):
    sofia = escenario.colaborador("Sofía Restrepo", "43000222", con_contrato=False)

    resultado = servicio_trazabilidad.historial(sofia.id_colaborador, auxiliar)

    assert resultado.codigo == "TRAZABILIDAD_CONSULTADA"
    assert resultado.datos == []


# ---------- el endpoint (TR-05) ----------

@pytest.fixture
def aplicacion():
    return crear_app(Configuracion())


@pytest.fixture
def cliente(aplicacion):
    return TestClient(aplicacion)


@pytest.fixture
def laura_con_cuenta(aplicacion):
    """Laura con la cuenta 7 generada por el método del sistema. Devuelve su id.

    El corte se genera con el servicio y no por la API, que además envía los correos
    (HU-05): aquí interesa una cuenta recién generada, todavía sin enviar.
    """
    contenedor = aplicacion.state.contenedor
    laura = Escenario(contenedor.repositorios.colaboradores, contenedor.repositorios.contratos,
                      contenedor.repositorios.cuentas).colaborador("Laura Gómez", "1037654321",
                                                                   historicas=6)
    contenedor.cuentas.generar_cuentas_del_periodo(NOVIEMBRE)
    return laura.id_colaborador


def test_tr05_el_endpoint_devuelve_el_historial_documental(cliente, laura_con_cuenta):
    respuesta = cliente.get(f"/colaboradores/{laura_con_cuenta}/trazabilidad", headers=DIRECCION)

    cuerpo = respuesta.json()
    documento = cuerpo["documentos"][0]
    assert respuesta.status_code == 200
    assert cuerpo["codigo"] == "TRAZABILIDAD_CONSULTADA"
    assert len(cuerpo["documentos"]) == 1
    assert (documento["tipo"], documento["numero"], documento["estado_envio"]) == (
        "CUENTA_COBRO", "7", "PENDIENTE")
    assert documento["id_documento"] == 7
    assert documento["fecha_generacion"] == documento["eventos"][0]["fecha_hora"]
    assert datetime.fromisoformat(documento["fecha_generacion"]).date() == datetime.now().date()
    assert documento["eventos"] == [{
        "evento": "GENERADO", "detalle": "Cuenta de cobro del periodo 2026-11 generada",
        "fecha_hora": documento["eventos"][0]["fecha_hora"], "usuario": "SISTEMA"}]


def test_tr05_colaborador_inexistente_404_y_sin_rol_403(cliente, laura_con_cuenta):
    inexistente = cliente.get("/colaboradores/999/trazabilidad", headers=ADMIN)
    sin_rol = cliente.get(f"/colaboradores/{laura_con_cuenta}/trazabilidad")

    assert inexistente.status_code == 404
    assert inexistente.json()["codigo"] == "COLABORADOR_NO_ENCONTRADO"
    assert sin_rol.status_code == 403


@pytest.mark.parametrize("metodo", ["put", "delete", "patch", "post"])
def test_cp63_no_existe_endpoint_para_modificar_o_borrar_la_trazabilidad(cliente,
                                                                       laura_con_cuenta,
                                                                       metodo):
    """TR-02: solo se puede consultar. Modificar o borrar responde 405 y nada cambia."""
    ruta = f"/colaboradores/{laura_con_cuenta}/trazabilidad"
    antes = cliente.get(ruta, headers=ADMIN).json()

    respuesta = getattr(cliente, metodo)(ruta, headers=ADMIN)

    assert respuesta.status_code == 405
    assert cliente.get(ruta, headers=ADMIN).json() == antes


# ---------- la sección de la ficha (TR-06) ----------

def test_tr06_la_ficha_tiene_la_seccion_historial_documental(cliente):
    pagina = cliente.get("/ficha").text

    assert "Historial documental" in pagina
    assert 'id="historial_documental"' in pagina
    for columna in ("<th>Fecha</th>", "<th>Tipo</th>", "<th>Número</th>", "<th>Envío</th>"):
        assert columna in pagina


def test_tr06_los_estilos_tienen_las_etiquetas_del_estado_del_envio(cliente):
    estilos = cliente.get("/comun.css").text

    for etiqueta in (".estado.PENDIENTE", ".estado.ENVIADO", ".estado.ERROR"):
        assert etiqueta in estilos
