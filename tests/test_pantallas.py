"""Las pantallas y sus archivos comunes se sirven bien (CDP-46, CDP-47)."""
from fastapi.testclient import TestClient

from app.api.main import app

cliente = TestClient(app)


def test_la_ficha_del_colaborador_se_muestra():
    respuesta = cliente.get("/ficha")

    assert respuesta.status_code == 200
    assert 'id="datos"' in respuesta.text and 'id="nuevo_proyecto"' in respuesta.text


def test_el_script_comun_tiene_el_selector_de_perfil():
    respuesta = cliente.get("/comun.js")

    assert respuesta.headers["content-type"].startswith("text/javascript")
    assert "function iniciarEncabezado" in respuesta.text


def test_los_estilos_comunes_ocultan_lo_que_no_es_del_perfil():
    respuesta = cliente.get("/comun.css")

    assert respuesta.headers["content-type"].startswith("text/css")
    assert '.solo-auxiliar' in respuesta.text


def test_la_pantalla_de_cuentas_de_cobro_se_muestra():
    respuesta = cliente.get("/cuentas")

    assert respuesta.status_code == 200
    assert "Cuentas de cobro" in respuesta.text
    for elemento in ('id="periodo"', 'id="corte"', 'id="generar"', 'id="cuentas"',
                     'id="mensaje"'):
        assert elemento in respuesta.text
    assert "Generar cuentas del corte" in respuesta.text


def test_el_boton_de_generar_el_corte_es_solo_del_auxiliar():
    pagina = cliente.get("/cuentas").text

    boton = pagina[pagina.index('id="generar"') - 80:pagina.index('id="generar"') + 80]
    assert "solo-auxiliar" in boton


def test_el_menu_comun_tiene_el_enlace_a_cuentas_de_cobro():
    respuesta = cliente.get("/comun.js")

    assert '<a href="/cuentas">Cuentas de cobro</a>' in respuesta.text


def test_los_estilos_comunes_tienen_la_etiqueta_de_la_cuenta_y_la_fila_con_error():
    respuesta = cliente.get("/comun.css")

    assert ".estado.GENERADA" in respuesta.text
    assert "tr.con-error" in respuesta.text


def test_la_ficha_tiene_el_boton_reenviar_solo_para_el_auxiliar():
    pagina = cliente.get("/ficha").text

    assert 'class="solo-auxiliar" data-reenviar' in pagina
    assert ">Reenviar<" in pagina


def test_la_pantalla_de_contratos_avisa_cuando_el_correo_no_se_pudo_enviar():
    pagina = cliente.get("/contratos").text

    assert ("Contrato generado, pero no se pudo enviar el correo. "
            "Puede reenviarlo desde el historial documental.") in pagina
