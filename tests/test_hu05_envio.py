"""Pruebas de HU-05: ServicioEnvio y sus endpoints (CDP-70, CDP-71, CDP-72).

Caminos de docs/pruebas/HU-05.md: S1 a S3 de enviar(), R1 a R4 de reenviar() y los casos
de bucle de enviar_varios(). Las fallas del correo se simulan con Mock(spec=EnviadorCorreo).
"""
import time
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.api.contenedor import construir_contenedor
from app.api.main import crear_app
from app.configuracion import Configuracion
from app.dominio.entidades import (USUARIO_SISTEMA, EstadoEnvio, EventoTrazabilidad,
                                   TipoDocumentoGenerado)
from app.servicios.enviador_correo import EnviadorCorreo, ErrorEnvioCorreo
from app.servicios.servicio_envio import ServicioEnvio
from app.servicios.servicio_trazabilidad import estado_del_envio
from tests.apoyo_cuentas import NOVIEMBRE, Escenario
from tests.test_api_documentos import PDF, TIPOS

ADMIN = {"X-Rol": "ADMINISTRATIVO"}
DIRECCION = {"X-Rol": "DIRECCION"}
CONTRATO = TipoDocumentoGenerado.CONTRATO
CUENTA = TipoDocumentoGenerado.CUENTA_COBRO
SIN_ARROBA = "El correo 'pedro.ruiz' no tiene un formato válido"


@pytest.fixture
def contenedor():
    """Servicios y repositorios en memoria, con el enviador en memoria."""
    return construir_contenedor(Configuracion())


@pytest.fixture
def repos(contenedor):
    return contenedor.repositorios


@pytest.fixture
def envios(contenedor):
    return contenedor.envios


@pytest.fixture
def escenario(repos):
    return Escenario(repos.colaboradores, repos.contratos, repos.cuentas)


def con_correo(repos, colaborador, correo):
    """Cambia el correo registrado del colaborador (como al editarlo en la ficha)."""
    actual = repos.colaboradores.buscar_por_id(colaborador.id_colaborador)
    actual.correo = correo
    return repos.colaboradores.guardar(actual)


def eventos(repos, tipo, id_documento):
    return [r.evento.value for r in repos.trazabilidad.del_documento(tipo, id_documento)]


def enviador_que_falla(motivo="servidor de correo caído"):
    enviador = Mock(spec=EnviadorCorreo)
    enviador.enviar.side_effect = ErrorEnvioCorreo(motivo)
    return enviador


# ---------- caminos de enviar() ----------

def test_s1_el_documento_no_existe(envios, contenedor, repos):
    resultado = envios.enviar(CONTRATO, 999, "ADMINISTRATIVO")

    assert resultado.codigo == "DOCUMENTO_NO_ENCONTRADO"
    assert resultado.mensaje == "El documento no existe"
    assert not contenedor.enviador.mensajes
    assert not repos.trazabilidad.del_documento(CONTRATO, 999)


def test_s2_falla_el_envio_y_queda_el_evento_con_el_motivo(repos, escenario, caplog):
    laura = escenario.colaborador("Laura Gómez", "1037654321")
    servicio = ServicioEnvio(repos, enviador_que_falla())

    resultado = servicio.enviar(CONTRATO, 1, "ADMINISTRATIVO")

    registro = repos.trazabilidad.del_documento(CONTRATO, 1)[-1]
    assert resultado.exito is False
    assert resultado.codigo == "ENVIO_FALLIDO"
    assert resultado.mensaje == "No se pudo enviar el correo"
    assert resultado.detalle == ["servidor de correo caído"]
    assert (registro.evento, registro.detalle) == (EventoTrazabilidad.ENVIO_FALLIDO,
                                                   "servidor de correo caído")
    assert (registro.id_colaborador, registro.numero_documento, registro.usuario) == (
        laura.id_colaborador, "PS-2026-0001", "ADMINISTRATIVO")
    assert repos.contratos.buscar_por_id(1) is not None      # el contrato no se deshace
    assert "servidor de correo caído" in caplog.text


def test_s2_un_correo_sin_arroba_no_se_puede_enviar(envios, repos, escenario, contenedor):
    pedro = escenario.colaborador("Pedro Ruiz", "15000555")
    con_correo(repos, pedro, "pedro.ruiz")

    resultado = envios.enviar(CONTRATO, 1, "ADMINISTRATIVO")

    assert resultado.codigo == "ENVIO_FALLIDO"
    assert resultado.detalle == [SIN_ARROBA]
    assert eventos(repos, CONTRATO, 1) == ["ENVIO_FALLIDO"]
    assert not contenedor.enviador.mensajes


def test_s3_el_contrato_se_envia_con_su_plantilla_y_el_pdf(envios, repos, escenario,
                                                          contenedor):
    escenario.colaborador("Laura Gómez", "1037654321")

    resultado = envios.enviar(CONTRATO, 1, "ADMINISTRATIVO")

    mensaje = contenedor.enviador.mensajes[0]
    registro = repos.trazabilidad.del_documento(CONTRATO, 1)[-1]
    assert resultado.exito is True
    assert resultado.codigo == "DOCUMENTO_ENVIADO"
    assert resultado.mensaje == "Documento enviado a laura@correo.com"
    assert mensaje.destinatario == "laura@correo.com"
    assert mensaje.asunto == "Su contrato de prestación de servicios N.° PS-2026-0001"
    assert mensaje.adjunto == repos.contratos.buscar_por_id(1).pdf
    assert (registro.evento, registro.detalle, registro.usuario) == (
        EventoTrazabilidad.ENVIADO, "Enviado a laura@correo.com", "ADMINISTRATIVO")
    assert registro.id_documento == 1


def test_s3_la_cuenta_de_cobro_se_envia_con_su_plantilla(envios, repos, escenario, contenedor):
    escenario.colaborador("Laura Gómez", "1037654321", historicas=6)
    cuenta = contenedor.cuentas.generar_cuentas_del_periodo(NOVIEMBRE).datos.generadas[0]

    resultado = envios.enviar(CUENTA, cuenta.id_cuenta, USUARIO_SISTEMA)

    mensaje = contenedor.enviador.mensajes[0]
    assert resultado.codigo == "DOCUMENTO_ENVIADO"
    assert mensaje.asunto == "Cuenta de cobro N.° 7, periodo 2026-11"
    assert mensaje.nombre_adjunto == "cuenta_cobro_007_2026-11.pdf"
    assert eventos(repos, CUENTA, cuenta.id_cuenta) == ["GENERADO", "ENVIADO"]
    assert repos.trazabilidad.del_documento(CUENTA, cuenta.id_cuenta)[-1].usuario == "SISTEMA"
    assert repos.trazabilidad.del_documento(CUENTA, cuenta.id_cuenta)[-1].numero_documento == "7"


# ---------- caminos de reenviar() ----------

@pytest.fixture
def contrato_de_pedro_con_error(envios, repos, escenario):
    """El contrato 1 es de Pedro y su envío falló por el correo sin arroba."""
    pedro = escenario.colaborador("Pedro Ruiz", "15000555")
    con_correo(repos, pedro, "pedro.ruiz")
    envios.enviar(CONTRATO, 1, "ADMINISTRATIVO")
    return pedro


def test_r1_solo_el_auxiliar_puede_reenviar(envios, repos, direccion, contenedor,
                                            contrato_de_pedro_con_error):
    con_correo(repos, contrato_de_pedro_con_error, "pedro.ruiz@correo.com")

    assert envios.reenviar(CONTRATO, 1, direccion).codigo == "ACCESO_NO_AUTORIZADO"
    assert envios.reenviar(CONTRATO, 1, None).codigo == "ACCESO_NO_AUTORIZADO"
    assert not contenedor.enviador.mensajes
    assert eventos(repos, CONTRATO, 1) == ["ENVIO_FALLIDO"]


def test_r2_reenviar_un_documento_que_no_existe(envios, auxiliar):
    resultado = envios.reenviar(CUENTA, 999, auxiliar)

    assert resultado.codigo == "DOCUMENTO_NO_ENCONTRADO"


def test_r3_un_documento_ya_enviado_no_se_reenvia(envios, repos, escenario, auxiliar,
                                                  contenedor):
    escenario.colaborador("Laura Gómez", "1037654321")
    envios.enviar(CONTRATO, 1, "ADMINISTRATIVO")

    resultado = envios.reenviar(CONTRATO, 1, auxiliar)

    assert resultado.codigo == "ENVIO_NO_REQUERIDO"
    assert resultado.mensaje == "El documento ya fue enviado"
    assert len(contenedor.enviador.mensajes) == 1
    assert eventos(repos, CONTRATO, 1) == ["ENVIADO"]


def test_r3_un_documento_que_nunca_se_intento_enviar_tampoco_se_reenvia(envios, escenario,
                                                                      auxiliar):
    escenario.colaborador("Laura Gómez", "1037654321")

    assert envios.reenviar(CONTRATO, 1, auxiliar).codigo == "ENVIO_NO_REQUERIDO"


def test_r4_el_reenvio_usa_el_correo_actual_del_colaborador(envios, repos, auxiliar,
                                                           contenedor,
                                                           contrato_de_pedro_con_error):
    """EN-07: Pedro corrigió su correo en la ficha y el reenvío va al correo nuevo."""
    con_correo(repos, contrato_de_pedro_con_error, "pedro.ruiz@correo.com")

    resultado = envios.reenviar(CONTRATO, 1, auxiliar)

    registros = repos.trazabilidad.del_documento(CONTRATO, 1)
    assert resultado.codigo == "DOCUMENTO_ENVIADO"
    assert resultado.mensaje == "Documento enviado a pedro.ruiz@correo.com"
    assert contenedor.enviador.mensajes[0].destinatario == "pedro.ruiz@correo.com"
    assert [r.evento.value for r in registros] == ["ENVIO_FALLIDO", "ENVIADO"]
    assert registros[-1].usuario == "ADMINISTRATIVO"
    assert estado_del_envio(registros) == EstadoEnvio.ENVIADO


@pytest.mark.usefixtures("contrato_de_pedro_con_error")
def test_r4_si_el_reenvio_vuelve_a_fallar_sigue_en_error(envios, repos, auxiliar):
    resultado = envios.reenviar(CONTRATO, 1, auxiliar)

    registros = repos.trazabilidad.del_documento(CONTRATO, 1)
    assert resultado.codigo == "ENVIO_FALLIDO"
    assert [r.evento.value for r in registros] == ["ENVIO_FALLIDO", "ENVIO_FALLIDO"]
    assert estado_del_envio(registros) == EstadoEnvio.ERROR


# ---------- ciclo de enviar_varios() ----------

def test_bucle_cero_documentos(envios):
    resumen = envios.enviar_varios(CUENTA, [], USUARIO_SISTEMA)

    assert (resumen.enviados, resumen.fallidos) == (0, 0)


def test_bucle_un_documento(envios, escenario, contenedor):
    escenario.colaborador("Laura Gómez", "1037654321")
    cuentas = contenedor.cuentas.generar_cuentas_del_periodo(NOVIEMBRE).datos.generadas

    resumen = envios.enviar_varios(CUENTA, [c.id_cuenta for c in cuentas], USUARIO_SISTEMA)

    assert (resumen.enviados, resumen.fallidos) == (1, 0)


def test_bucle_un_correo_que_falla_no_frena_los_demas(envios, repos, escenario, contenedor):
    escenario.colaborador("Laura Gómez", "1037654321")
    pedro = escenario.colaborador("Pedro Ruiz", "15000555")
    escenario.colaborador("Carlos Pérez", "98000444")
    con_correo(repos, pedro, "pedro.ruiz")
    cuentas = contenedor.cuentas.generar_cuentas_del_periodo(NOVIEMBRE).datos.generadas

    resumen = envios.enviar_varios(CUENTA, [c.id_cuenta for c in cuentas], USUARIO_SISTEMA)

    assert (resumen.enviados, resumen.fallidos) == (2, 1)
    assert [m.destinatario for m in contenedor.enviador.mensajes] == [
        "laura@correo.com", "carlos@correo.com"]
    assert [eventos(repos, CUENTA, c.id_cuenta)[-1] for c in cuentas] == [
        "ENVIADO", "ENVIO_FALLIDO", "ENVIADO"]


# ---------- la API: envío automático (EN-04, EN-05) ----------

@pytest.fixture
def aplicacion():
    return crear_app(Configuracion())


@pytest.fixture
def cliente(aplicacion):
    return TestClient(aplicacion)


def registrar_con_documentos(cliente, cedula, correo, nombre="Laura Gómez"):
    """Registra un colaborador por la API con sus cuatro documentos. Devuelve la ruta del
    contrato de su proyecto y su id."""
    datos = {"nombre_completo": nombre, "numero_documento": cedula, "correo": correo,
             "banco": "Bancolombia", "numero_cuenta": "12345678901", "proyecto": "Conecta Futuro",
             "cargo": "Docente", "fecha_inicio": "2026-05-01", "fecha_fin": "2027-04-30",
             "forma_pago": "HONORARIO_MENSUAL", "valor_mensual": "3000000"}
    id_colaborador = cliente.post("/colaboradores", json=datos, headers=ADMIN).json()[
        "id_colaborador"]
    soporte = {"archivo": ("soporte.pdf", PDF, "application/pdf")}
    for tipo in TIPOS:
        cliente.post(f"/colaboradores/{id_colaborador}/documentos", data={"tipo": tipo},
                     files=soporte, headers=ADMIN)
    proyectos = cliente.get(f"/colaboradores/{id_colaborador}",
                            headers=ADMIN).json()["colaborador"]["vinculaciones"]
    return (f"/colaboradores/{id_colaborador}/vinculaciones/{proyectos[0]['id_vinculacion']}"
            "/contrato", id_colaborador)


def historial(cliente, id_colaborador):
    return cliente.get(f"/colaboradores/{id_colaborador}/trazabilidad",
                       headers=ADMIN).json()["documentos"]


def test_cp58_el_contrato_se_envia_al_generarlo(cliente, aplicacion):
    ruta, id_colaborador = registrar_con_documentos(cliente, "1037654321",
                                                    "laura.gomez@correo.com")

    respuesta = cliente.post(ruta, headers=ADMIN)

    documento = historial(cliente, id_colaborador)[0]
    enviados = aplicacion.state.contenedor.enviador.mensajes
    assert respuesta.status_code == 201
    assert respuesta.json()["codigo"] == "CONTRATO_GENERADO"
    assert respuesta.json()["envio"] == {
        "estado": "ENVIADO", "mensaje": "Documento enviado a laura.gomez@correo.com"}
    assert (documento["tipo"], documento["estado_envio"]) == ("CONTRATO", "ENVIADO")
    assert documento["numero"] == respuesta.json()["contrato"]["numero"]
    assert [(e["evento"], e["usuario"]) for e in documento["eventos"]] == [
        ("GENERADO", "ADMINISTRATIVO"), ("ENVIADO", "ADMINISTRATIVO")]
    assert [m.destinatario for m in enviados] == ["laura.gomez@correo.com"]


def test_cp60_si_el_correo_no_se_puede_enviar_el_contrato_queda_generado(cliente):
    ruta, id_colaborador = registrar_con_documentos(cliente, "15000555", "pedro.ruiz",
                                                    "Pedro Ruiz")

    respuesta = cliente.post(ruta, headers=ADMIN)

    documento = historial(cliente, id_colaborador)[0]
    contratos = cliente.get(f"/colaboradores/{id_colaborador}/contratos", headers=ADMIN).json()
    assert respuesta.status_code == 201
    assert respuesta.json()["codigo"] == "CONTRATO_GENERADO"
    assert respuesta.json()["envio"] == {
        "estado": "ERROR", "mensaje": f"No se pudo enviar el correo: {SIN_ARROBA}"}
    assert len(contratos["contratos"]) == 1
    assert documento["estado_envio"] == "ERROR"
    assert documento["eventos"][-1]["detalle"] == SIN_ARROBA


def test_un_contrato_que_no_se_genera_no_intenta_enviar_nada(cliente, aplicacion):
    ruta, _ = registrar_con_documentos(cliente, "1037654321", "laura.gomez@correo.com")
    cliente.post(ruta, headers=ADMIN)

    repetido = cliente.post(ruta, headers=ADMIN)
    sin_rol = cliente.post(ruta, headers=DIRECCION)

    assert (repetido.status_code, sin_rol.status_code) == (409, 403)
    assert "envio" not in repetido.json()
    assert len(aplicacion.state.contenedor.enviador.mensajes) == 1


def test_el_corte_envia_cada_cuenta_y_cuenta_los_envios_fallidos(cliente, aplicacion):
    repos = aplicacion.state.contenedor.repositorios
    escenario = Escenario(repos.colaboradores, repos.contratos, repos.cuentas)
    laura = escenario.colaborador("Laura Gómez", "1037654321", historicas=6)
    pedro = escenario.colaborador("Pedro Ruiz", "15000555")
    con_correo(repos, pedro, "pedro.ruiz")

    respuesta = cliente.post("/cuentas-cobro/cortes", json={"periodo": NOVIEMBRE}, headers=ADMIN)

    cuerpo = respuesta.json()
    assert respuesta.status_code == 201
    assert cuerpo["mensaje"] == "2 cuentas generadas"
    assert cuerpo["envios"] == {"enviados": 1, "fallidos": 1}
    assert [d["estado_envio"] for d in historial(cliente, laura.id_colaborador)] == ["ENVIADO"]
    assert [d["estado_envio"] for d in historial(cliente, pedro.id_colaborador)] == ["ERROR"]
    assert historial(cliente, laura.id_colaborador)[0]["eventos"][-1]["usuario"] == "SISTEMA"


def test_un_corte_que_no_se_genera_no_envia_nada(cliente, aplicacion):
    respuesta = cliente.post("/cuentas-cobro/cortes", json={"periodo": NOVIEMBRE}, headers=ADMIN)

    assert respuesta.status_code == 409
    assert "envios" not in respuesta.json()
    assert not aplicacion.state.contenedor.enviador.mensajes


def test_rnf01_corte_de_50_cuentas_con_pdf_y_envio_en_menos_de_3_segundos(cliente, aplicacion):
    repos = aplicacion.state.contenedor.repositorios
    escenario = Escenario(repos.colaboradores, repos.contratos, repos.cuentas)
    for numero in range(50):
        escenario.colaborador(f"Colaborador {numero}", f"8000{numero:04d}")

    inicio = time.perf_counter()
    respuesta = cliente.post("/cuentas-cobro/cortes", json={"periodo": NOVIEMBRE}, headers=ADMIN)
    duracion = time.perf_counter() - inicio

    assert respuesta.json()["mensaje"] == "50 cuentas generadas"
    assert respuesta.json()["envios"] == {"enviados": 50, "fallidos": 0}
    assert len(aplicacion.state.contenedor.enviador.mensajes) == 50
    assert duracion < 3


# ---------- la API: reenvío manual (EN-06) ----------

def test_cp61_reenviar_despues_de_corregir_el_correo(cliente):
    ruta, id_colaborador = registrar_con_documentos(cliente, "15000555", "pedro.ruiz",
                                                    "Pedro Ruiz")
    id_contrato = cliente.post(ruta, headers=ADMIN).json()["contrato"]["id_contrato"]
    cliente.patch(f"/colaboradores/{id_colaborador}", json={"correo": "pedro.ruiz@correo.com"},
                  headers=ADMIN)

    respuesta = cliente.post(f"/documentos/contrato/{id_contrato}/reenvio", headers=ADMIN)

    documento = historial(cliente, id_colaborador)[0]
    assert respuesta.status_code == 200
    assert respuesta.json()["codigo"] == "DOCUMENTO_ENVIADO"
    assert respuesta.json()["mensaje"] == "Documento enviado a pedro.ruiz@correo.com"
    assert documento["estado_envio"] == "ENVIADO"
    assert [e["evento"] for e in documento["eventos"]] == ["GENERADO", "ENVIO_FALLIDO", "ENVIADO"]


def test_cp62_reenviar_un_documento_ya_enviado_devuelve_409(cliente):
    ruta, id_colaborador = registrar_con_documentos(cliente, "1037654321",
                                                    "laura.gomez@correo.com")
    id_contrato = cliente.post(ruta, headers=ADMIN).json()["contrato"]["id_contrato"]

    respuesta = cliente.post(f"/documentos/contrato/{id_contrato}/reenvio", headers=ADMIN)

    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "ENVIO_NO_REQUERIDO"
    assert respuesta.json()["mensaje"] == "El documento ya fue enviado"
    assert len(historial(cliente, id_colaborador)[0]["eventos"]) == 2


def test_reenviar_una_cuenta_de_cobro(cliente, aplicacion):
    repos = aplicacion.state.contenedor.repositorios
    pedro = Escenario(repos.colaboradores, repos.contratos, repos.cuentas).colaborador(
        "Pedro Ruiz", "15000555")
    con_correo(repos, pedro, "pedro.ruiz")
    corte = cliente.post("/cuentas-cobro/cortes", json={"periodo": NOVIEMBRE}, headers=ADMIN)
    id_cuenta = corte.json()["cuentas"][0]["id_cuenta"]
    con_correo(repos, pedro, "pedro.ruiz@correo.com")

    respuesta = cliente.post(f"/documentos/cuenta-cobro/{id_cuenta}/reenvio", headers=ADMIN)

    assert respuesta.status_code == 200
    assert historial(cliente, pedro.id_colaborador)[0]["estado_envio"] == "ENVIADO"


def test_si_el_reenvio_vuelve_a_fallar_responde_502_con_el_motivo(cliente):
    ruta, _ = registrar_con_documentos(cliente, "15000555", "pedro.ruiz", "Pedro Ruiz")
    id_contrato = cliente.post(ruta, headers=ADMIN).json()["contrato"]["id_contrato"]

    respuesta = cliente.post(f"/documentos/contrato/{id_contrato}/reenvio", headers=ADMIN)

    assert respuesta.status_code == 502
    assert respuesta.json()["codigo"] == "ENVIO_FALLIDO"
    assert respuesta.json()["detalle"] == [SIN_ARROBA]


def test_reenvio_de_un_documento_que_no_existe_o_de_un_tipo_desconocido_404(cliente):
    inexistente = cliente.post("/documentos/contrato/999/reenvio", headers=ADMIN)
    tipo_desconocido = cliente.post("/documentos/factura/1/reenvio", headers=ADMIN)

    assert inexistente.status_code == 404
    assert inexistente.json()["codigo"] == "DOCUMENTO_NO_ENCONTRADO"
    assert tipo_desconocido.status_code == 404
    assert tipo_desconocido.json()["codigo"] == "DOCUMENTO_NO_ENCONTRADO"


def test_solo_el_auxiliar_puede_pedir_el_reenvio_403(cliente):
    ruta, _ = registrar_con_documentos(cliente, "15000555", "pedro.ruiz", "Pedro Ruiz")
    id_contrato = cliente.post(ruta, headers=ADMIN).json()["contrato"]["id_contrato"]

    assert cliente.post(f"/documentos/contrato/{id_contrato}/reenvio",
                        headers=DIRECCION).status_code == 403
    assert cliente.post(f"/documentos/contrato/{id_contrato}/reenvio").status_code == 403
