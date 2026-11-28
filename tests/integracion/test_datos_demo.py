"""scripts/cargar_datos_demo.py: datos de la demostración del cierre (CDP-73).

Con esos datos, el corte de 2026-11 muestra en una sola pantalla los casos CP-41 a CP-49
y CP-55. El script es idempotente: si los datos ya existen, no los duplica.
"""
import httpx
import pytest

from scripts.cargar_datos_demo import cargar
from tests.integracion.test_enviador_mailpit import MAILPIT

pytestmark = pytest.mark.integracion

ADMIN = {"X-Rol": "ADMINISTRATIVO"}


@pytest.fixture
def contenedor(aplicacion_bd):
    """Servicios conectados a la base de pruebas, con Mailpit como servidor de correo."""
    httpx.delete(f"{MAILPIT}/messages", timeout=3)
    return aplicacion_bd.state.contenedor


def _ids_por_nombre(contenedor) -> dict:
    pares = contenedor.repositorios.colaboradores.vinculaciones_con_colaborador()
    return {colaborador.nombre_completo: colaborador.id_colaborador for colaborador, _ in pares}


def test_carga_los_colaboradores_de_la_demostracion(contenedor):
    resumen = cargar(contenedor)

    repos = contenedor.repositorios
    ids = _ids_por_nombre(contenedor)
    assert set(ids) == {"Laura Gómez", "Carlos Pérez", "Sofía Restrepo", "Andrés Ruiz",
                        "Marta Díaz", "Diana Mejía", "Felipe Torres", "Camila Rojas",
                        "Pedro Ruiz"}
    assert [c.consecutivo for c in repos.cuentas.del_colaborador(ids["Laura Gómez"])] == [
        1, 2, 3, 4, 5, 6]
    assert [c.periodo for c in repos.cuentas.del_colaborador(ids["Carlos Pérez"])] == [
        "2026-09", "2026-10"]
    assert len(repos.contratos.historial(ids["Laura Gómez"])) == 2
    assert repos.contratos.historial(ids["Sofía Restrepo"]) == []
    assert repos.colaboradores.buscar_por_id(ids["Andrés Ruiz"]).esta_activo() is False
    assert len(repos.colaboradores.buscar_por_id(ids["Laura Gómez"]).documentos) == 4
    assert any("Laura Gómez" in linea for linea in resumen)


def test_es_idempotente_si_se_corre_dos_veces_no_duplica_nada(contenedor):
    cargar(contenedor)
    antes = (contenedor.repositorios.colaboradores.contar(),
             len(contenedor.repositorios.contratos.numeros_por_vinculacion()),
             contenedor.repositorios.cuentas.ultimos_consecutivos())

    resumen = cargar(contenedor)

    assert (contenedor.repositorios.colaboradores.contar(),
            len(contenedor.repositorios.contratos.numeros_por_vinculacion()),
            contenedor.repositorios.cuentas.ultimos_consecutivos()) == antes
    assert antes[0] == 9
    assert all("ya existía" in linea for linea in resumen)


def test_el_corte_de_noviembre_muestra_los_casos_de_la_matriz(contenedor, cliente_bd):
    cargar(contenedor)

    corte = cliente_bd.post("/cuentas-cobro/cortes", json={"periodo": "2026-11"},
                            headers=ADMIN).json()

    filas = {(c["colaborador"], c["proyecto"]): (c["consecutivo"], c["dias"], c["valor"])
             for c in corte["cuentas"]}
    assert corte["mensaje"] == "6 cuentas generadas"
    assert corte["envios"] == {"enviados": 6, "fallidos": 0}
    assert filas == {
        ("Laura Gómez", "Conecta Futuro"): (7, 30, 3000000),     # CP-41
        ("Laura Gómez", "Soy Digital"): (8, 30, 3000000),        # CP-48
        ("Carlos Pérez", "Talento Tec"): (3, 30, 3000000),       # CP-42 y CP-49
        ("Diana Mejía", "Conecta Futuro"): (1, 15, 1500000),     # CP-43
        ("Felipe Torres", "Conecta Futuro"): (1, 10, 1000000),   # CP-44
        ("Camila Rojas", "Conecta Futuro"): (1, 1, 100000),      # CP-46
    }                # no aparecen: Marta (CP-45), Andrés (CP-47), Sofía (CP-55) ni Pedro


def test_pedro_queda_con_un_envio_fallido_listo_para_reenviar(contenedor, cliente_bd):
    cargar(contenedor)
    id_pedro = _ids_por_nombre(contenedor)["Pedro Ruiz"]

    historial = cliente_bd.get(f"/colaboradores/{id_pedro}/trazabilidad",
                               headers=ADMIN).json()["documentos"]
    laura = cliente_bd.get(
        f"/colaboradores/{_ids_por_nombre(contenedor)['Laura Gómez']}/trazabilidad",
        headers=ADMIN).json()["documentos"]

    assert [(d["tipo"], d["estado_envio"]) for d in historial] == [("CONTRATO", "ERROR")]
    assert [d["estado_envio"] for d in laura] == ["ENVIADO", "ENVIADO"]
