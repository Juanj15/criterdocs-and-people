"""Configuración por variables de entorno (BD-02, CDP-59)."""
import pytest

from app.configuracion import Configuracion, ConfiguracionInvalida


def test_sin_variables_la_aplicacion_usa_memoria():
    configuracion = Configuracion.desde_entorno({})

    assert configuracion.bd_url is None
    assert configuracion.usa_base_de_datos is False
    assert configuracion.smtp_host == "localhost"
    assert configuracion.smtp_puerto == 1025
    assert configuracion.correo_remitente == "no-responder@critertec.com"


def test_lee_las_cuatro_variables_del_entorno():
    configuracion = Configuracion.desde_entorno({
        "CDP_BD_URL": "postgresql+psycopg://cdp:clave@localhost:5433/cdp",
        "CDP_SMTP_HOST": "correo.interno",
        "CDP_SMTP_PUERTO": "2525",
        "CDP_CORREO_REMITENTE": "contratacion@critertec.com",
    })

    assert configuracion.bd_url == "postgresql+psycopg://cdp:clave@localhost:5433/cdp"
    assert configuracion.usa_base_de_datos is True
    assert configuracion.smtp_host == "correo.interno"
    assert configuracion.smtp_puerto == 2525
    assert configuracion.correo_remitente == "contratacion@critertec.com"


def test_una_url_vacia_cuenta_como_no_definida():
    configuracion = Configuracion.desde_entorno({"CDP_BD_URL": "   "})

    assert configuracion.bd_url is None
    assert configuracion.usa_base_de_datos is False


def test_un_puerto_que_no_es_numero_se_rechaza_con_un_mensaje_claro():
    with pytest.raises(ConfiguracionInvalida, match="CDP_SMTP_PUERTO"):
        Configuracion.desde_entorno({"CDP_SMTP_PUERTO": "mil"})


def test_por_defecto_lee_las_variables_del_sistema(monkeypatch):
    monkeypatch.setenv("CDP_SMTP_HOST", "mailpit")

    assert Configuracion.desde_entorno().smtp_host == "mailpit"
