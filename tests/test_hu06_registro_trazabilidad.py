"""Pruebas de HU-06: el registro de trazabilidad al generar documentos (CDP-65, CDP-66).

El camino feliz del contrato (C7 de la HU-02) y el de cada cuenta del corte (HU-04)
registran el evento GENERADO junto con el documento: o quedan los dos, o ninguno.
El análisis está en docs/pruebas/HU-06.md.
"""
from datetime import datetime
from unittest.mock import Mock, patch

import pytest

from app.api.contenedor import construir_contenedor
from app.configuracion import Configuracion
from app.dominio.entidades import (USUARIO_SISTEMA, EventoTrazabilidad, RegistroTrazabilidad,
                                   TipoDocumentoGenerado, TipoDocumento)
from app.persistencia.repositorio_colaborador import ErrorPersistencia
from app.persistencia.repositorio_contrato import RepositorioContratoMemoria
from app.persistencia.repositorio_cuenta_cobro import RepositorioCuentaCobroMemoria
from app.persistencia.repositorio_plantilla import RepositorioPlantillaMemoria
from app.persistencia.repositorio_trazabilidad import RepositorioTrazabilidadMemoria
from app.persistencia.sql.repositorio_trazabilidad import RepositorioTrazabilidadSQL
from app.servicios.generador_pdf import ErrorGeneracionPDF, GeneradorPDF
from app.servicios.servicio_contrato import ServicioContrato
from app.servicios.servicio_cuenta_cobro import ServicioCuentaCobro
from app.servicios.servicio_documentos import Archivo, ServicioDocumentos
from tests.apoyo_cuentas import NOVIEMBRE, PDF, Escenario, proyecto

CONTRATO = TipoDocumentoGenerado.CONTRATO
CUENTA = TipoDocumentoGenerado.CUENTA_COBRO


@pytest.fixture
def trazabilidad():
    return RepositorioTrazabilidadMemoria()


@pytest.fixture
def contratos(trazabilidad):
    return RepositorioContratoMemoria(trazabilidad)


@pytest.fixture
def cuentas(trazabilidad):
    return RepositorioCuentaCobroMemoria(trazabilidad)


@pytest.fixture
def servicio_contrato(repositorio, contratos):
    return ServicioContrato(repositorio, contratos, RepositorioPlantillaMemoria())


@pytest.fixture
def servicio_cuentas(repositorio, contratos, cuentas):
    return ServicioCuentaCobro(repositorio, contratos, cuentas)


@pytest.fixture
def escenario(repositorio, contratos, cuentas):
    return Escenario(repositorio, contratos, cuentas)


@pytest.fixture
def laura(servicio, repositorio, auxiliar, datos_validos):
    """Laura con los cuatro documentos cargados. Devuelve (id_colaborador, id_vinculacion)."""
    id_colaborador = servicio.registrar(datos_validos, auxiliar).datos.id_colaborador
    documentos = ServicioDocumentos(repositorio)
    for tipo in TipoDocumento:
        documentos.cargar(id_colaborador, tipo.value, Archivo(f"{tipo.value}.pdf", PDF), auxiliar)
    return id_colaborador, repositorio.buscar_por_id(id_colaborador).vinculaciones[0].id_vinculacion


def registro(evento=EventoTrazabilidad.GENERADO, id_documento=1, tipo=CONTRATO,
             id_colaborador=1, **cambios) -> RegistroTrazabilidad:
    """Registro de trazabilidad sin guardar."""
    datos = {"id_colaborador": id_colaborador, "tipo_documento": tipo,
             "numero_documento": "PS-2026-0001", "evento": evento, "usuario": "ADMINISTRATIVO",
             "id_documento": id_documento}
    return RegistroTrazabilidad(**{**datos, **cambios})


# ---------- la entidad y el repositorio de solo inserción (TR-01, TR-02) ----------

def test_tr01_el_registro_tiene_fecha_y_hora_y_empieza_sin_id():
    antes = datetime.now()

    nuevo = registro(detalle="Contrato generado")

    assert antes <= nuevo.fecha_hora <= datetime.now()
    assert (nuevo.id_registro, nuevo.detalle) == (None, "Contrato generado")
    assert [e.value for e in EventoTrazabilidad] == ["GENERADO", "ENVIADO", "ENVIO_FALLIDO"]
    assert [t.value for t in TipoDocumentoGenerado] == ["CONTRATO", "CUENTA_COBRO"]


def test_registrar_asigna_el_id_y_devuelve_una_copia(trazabilidad):
    guardado = trazabilidad.registrar(registro())
    guardado.detalle = "cambio que no se guarda"

    assert guardado.id_registro == 1
    assert trazabilidad.del_colaborador(1)[0].detalle == ""


def test_consultar_por_colaborador_y_por_documento_en_orden(trazabilidad):
    trazabilidad.registrar(registro())
    trazabilidad.registrar(registro(EventoTrazabilidad.ENVIO_FALLIDO, detalle="sin arroba"))
    trazabilidad.registrar(registro(tipo=CUENTA, id_documento=1, numero_documento="7"))
    trazabilidad.registrar(registro(id_colaborador=2, id_documento=2))
    trazabilidad.registrar(registro(EventoTrazabilidad.ENVIADO))

    del_contrato = trazabilidad.del_documento(CONTRATO, 1)

    assert [r.evento.value for r in del_contrato] == ["GENERADO", "ENVIO_FALLIDO", "ENVIADO"]
    assert [r.id_registro for r in trazabilidad.del_colaborador(1)] == [1, 2, 3, 5]
    assert [r.numero_documento for r in trazabilidad.del_documento(CUENTA, 1)] == ["7"]
    assert trazabilidad.del_documento(CONTRATO, 99) == []
    assert trazabilidad.del_colaborador(99) == []


@pytest.mark.parametrize("repositorio_de_trazabilidad",
                         [RepositorioTrazabilidadMemoria, RepositorioTrazabilidadSQL])
def test_tr02_el_repositorio_solo_inserta_y_consulta(repositorio_de_trazabilidad):
    """No hay métodos para actualizar ni para borrar un registro."""
    publicos = {nombre for nombre in dir(repositorio_de_trazabilidad)
                if not nombre.startswith("_")}

    assert publicos == {"registrar", "del_colaborador", "del_documento"}


# ---------- el contrato y su registro (C6 y C7 de la HU-02) ----------

def test_c7_el_contrato_generado_deja_su_registro_de_trazabilidad(servicio_contrato,
                                                                trazabilidad, auxiliar, laura):
    contrato = servicio_contrato.generar_contrato(*laura, auxiliar).datos

    registros = trazabilidad.del_colaborador(laura[0])
    assert len(registros) == 1
    assert registros[0].evento == EventoTrazabilidad.GENERADO
    assert (registros[0].tipo_documento, registros[0].id_documento) == (
        CONTRATO, contrato.id_contrato)
    assert registros[0].numero_documento == contrato.numero
    assert registros[0].usuario == "ADMINISTRATIVO"
    assert registros[0].detalle == "Contrato generado"
    assert trazabilidad.del_documento(CONTRATO, contrato.id_contrato) == registros


def test_c6_si_falla_el_pdf_no_queda_ni_contrato_ni_trazabilidad(repositorio, contratos,
                                                               trazabilidad, auxiliar, laura):
    generador = Mock(spec=GeneradorPDF)
    generador.generar.side_effect = ErrorGeneracionPDF("se cayó el servicio")
    servicio = ServicioContrato(repositorio, contratos, RepositorioPlantillaMemoria(), generador)

    resultado = servicio.generar_contrato(*laura, auxiliar)

    assert resultado.codigo == "ERROR_PDF"
    assert contratos.historial(laura[0]) == []
    assert trazabilidad.del_colaborador(laura[0]) == []


def test_bd06_si_falla_el_registro_no_queda_el_contrato(servicio_contrato, contratos,
                                                        trazabilidad, auxiliar, laura):
    """Atomicidad en memoria: contrato y registro se guardan los dos o ninguno."""
    with patch.object(trazabilidad, "registrar", side_effect=ErrorPersistencia("sin conexión")), \
            pytest.raises(ErrorPersistencia):
        servicio_contrato.generar_contrato(*laura, auxiliar)

    assert contratos.historial(laura[0]) == []
    assert contratos.buscar_por_vinculacion(laura[1]) is None
    assert servicio_contrato.generar_contrato(*laura, auxiliar).codigo == "CONTRATO_GENERADO"


def test_guardar_un_contrato_sin_registro_no_deja_trazabilidad(escenario, trazabilidad):
    """Los contratos que ya existían (por ejemplo, los de datos de prueba) no inventan eventos."""
    laura = escenario.colaborador("Laura Gómez", "1037654321")

    assert trazabilidad.del_colaborador(laura.id_colaborador) == []


# ---------- las cuentas y su registro (C5, C6 y C7 de la HU-04) ----------

def test_cada_cuenta_del_corte_deja_su_registro_con_el_usuario_sistema(servicio_cuentas,
                                                                     escenario, trazabilidad):
    laura = escenario.colaborador("Laura Gómez", "1037654321", proyecto(),
                                  proyecto("Soy Digital"), historicas=6)

    generadas = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE).datos.generadas

    registros = trazabilidad.del_colaborador(laura.id_colaborador)
    assert [(r.tipo_documento, r.id_documento, r.numero_documento) for r in registros] == [
        (CUENTA, generadas[0].id_cuenta, "7"), (CUENTA, generadas[1].id_cuenta, "8")]
    assert {r.evento for r in registros} == {EventoTrazabilidad.GENERADO}
    assert {r.usuario for r in registros} == {USUARIO_SISTEMA} == {"SISTEMA"}
    assert registros[0].detalle == "Cuenta de cobro del periodo 2026-11 generada"


def test_el_corte_pedido_por_el_auxiliar_tambien_registra_sistema(servicio_cuentas, escenario,
                                                                 trazabilidad, auxiliar):
    laura = escenario.colaborador("Laura Gómez", "1037654321")

    servicio_cuentas.generar_corte(NOVIEMBRE, auxiliar)

    assert [r.usuario for r in trazabilidad.del_colaborador(laura.id_colaborador)] == ["SISTEMA"]


def test_c5_si_falla_el_pdf_de_la_cuenta_no_queda_su_registro(repositorio, contratos, cuentas,
                                                            escenario, trazabilidad):
    laura = escenario.colaborador("Laura Gómez", "1037654321")
    generador = Mock(spec=GeneradorPDF)
    generador.generar.side_effect = ErrorGeneracionPDF("se cayó el servicio")

    ServicioCuentaCobro(repositorio, contratos, cuentas,
                        generador).generar_cuentas_del_periodo(NOVIEMBRE)

    assert trazabilidad.del_colaborador(laura.id_colaborador) == []


def test_bd06_si_falla_el_registro_no_queda_la_cuenta_y_el_ciclo_sigue(
        servicio_cuentas, escenario, cuentas, trazabilidad):
    """Falla el registro de la segunda de tres: no queda esa cuenta y no se gasta su número."""
    escenario.colaborador("Laura Gómez", "1037654321", historicas=6)
    carlos = escenario.colaborador("Carlos Pérez", "98000444", historicas=2)
    escenario.colaborador("Sofía Restrepo", "43000222")
    registrar_de_verdad = trazabilidad.registrar

    def falla_el_de_carlos(nuevo):
        if nuevo.id_colaborador == carlos.id_colaborador:
            raise ErrorPersistencia("sin conexión")
        return registrar_de_verdad(nuevo)

    with patch.object(trazabilidad, "registrar", side_effect=falla_el_de_carlos):
        resultado = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    assert resultado.mensaje == "2 cuentas generadas y 1 con error"
    assert resultado.datos.errores[0].motivo == "No se pudo guardar la cuenta"
    assert [c.consecutivo for c in cuentas.del_periodo(NOVIEMBRE)] == [7, 1]
    assert [c.consecutivo for c in cuentas.del_colaborador(carlos.id_colaborador)] == [1, 2]
    assert trazabilidad.del_colaborador(carlos.id_colaborador) == []
    assert len(cuentas.del_periodo(NOVIEMBRE)) == 2


# ---------- la aplicación ----------

def test_la_aplicacion_comparte_un_solo_repositorio_de_trazabilidad():
    contenedor = construir_contenedor(Configuracion())
    escenario = Escenario(contenedor.repositorios.colaboradores, contenedor.repositorios.contratos,
                          contenedor.repositorios.cuentas)
    laura = escenario.colaborador("Laura Gómez", "1037654321")

    contenedor.cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    registros = contenedor.repositorios.trazabilidad.del_colaborador(laura.id_colaborador)
    assert isinstance(contenedor.repositorios.trazabilidad, RepositorioTrazabilidadMemoria)
    assert [(r.tipo_documento, r.numero_documento) for r in registros] == [(CUENTA, "1")]
