"""Configuración por variables de entorno (BD-02, CDP-59)."""
import os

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

def test_al_arrancar_carga_el_archivo_env_sin_pisar_lo_ya_definido(tmp_path, monkeypatch):
    archivo = tmp_path / ".env"
    archivo.write_text("CDP_SMTP_HOST=desde_archivo\nCDP_SMTP_PUERTO=2525\n"
                       "CDP_BD_URL=postgresql+psycopg://cdp:clave@localhost:5433/cdp\n",
                       encoding="utf-8")
    monkeypatch.setenv("CDP_SMTP_HOST", "se quita enseguida")
    monkeypatch.delenv("CDP_SMTP_HOST")
    monkeypatch.setenv("CDP_SMTP_PUERTO", "1026")
    monkeypatch.setenv("CDP_BD_URL", "")

    configuracion = Configuracion.del_arranque(archivo)

    assert configuracion.smtp_host == "desde_archivo"     # no estaba definida: sale del .env
    assert configuracion.smtp_puerto == 1026               # ya estaba definida: no se pisa
    assert configuracion.usa_base_de_datos is False        # vacía en la terminal: memoria


def test_al_arrancar_con_env_y_sin_variables_usa_la_base_del_archivo(tmp_path, monkeypatch):
    archivo = tmp_path / ".env"
    archivo.write_text("CDP_BD_URL=postgresql+psycopg://cdp:clave@localhost:5433/cdp\n",
                       encoding="utf-8")
    monkeypatch.setenv("CDP_BD_URL", "se quita enseguida")
    monkeypatch.delenv("CDP_BD_URL")

    configuracion = Configuracion.del_arranque(archivo)

    assert configuracion.bd_url == "postgresql+psycopg://cdp:clave@localhost:5433/cdp"


def test_al_arrancar_sin_archivo_env_solo_lee_el_entorno(tmp_path, monkeypatch):
    monkeypatch.setenv("CDP_CORREO_REMITENTE", "pruebas@critertec.com")

    configuracion = Configuracion.del_arranque(tmp_path / "no_existe.env")

    assert configuracion.correo_remitente == "pruebas@critertec.com"
    assert configuracion.usa_base_de_datos is False


def test_la_aplicacion_de_las_pruebas_queda_en_memoria_aunque_exista_un_env():
    """tests/conftest.py deja CDP_BD_URL vacía, y el .env no pisa lo que ya está definido."""
    assert os.environ["CDP_BD_URL"] == ""
    assert Configuracion.del_arranque().usa_base_de_datos is False
