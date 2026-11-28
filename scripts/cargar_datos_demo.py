"""Carga en la base `cdp` los datos de la demostración del cierre (CDP-73).

    python scripts/cargar_datos_demo.py

Necesita Docker arriba (`docker compose up -d`), las tablas creadas (`alembic upgrade
head`) y CDP_BD_URL definida en la terminal o en el archivo .env. Usa los mismos servicios
que la aplicación, así que los contratos se envían por correo (quedan en Mailpit) y todo
deja su trazabilidad. Es idempotente: un colaborador cuya cédula ya existe no se toca.

Con estos datos, el corte de 2026-11 muestra en una sola pantalla los casos CP-41 a CP-49
y CP-55 de la matriz de la RTF4.
"""
import sys
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import List, Optional

# Para poder correrlo como `python scripts/cargar_datos_demo.py` desde la raíz del repositorio.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.api.contenedor import Contenedor, construir_contenedor
from app.configuracion import Configuracion
from app.dominio.entidades import (CuentaCobro, EstadoColaborador, FormaPago, Rol,
                                   TipoDocumento, TipoDocumentoGenerado, Usuario)
from app.persistencia.repositorio_colaborador import ErrorPersistencia
from app.servicios.generador_pdf import GeneradorPDF
from app.servicios.servicio_documentos import Archivo

AUXILIAR = Usuario(id_usuario=0, nombre="Carga de datos de demostración", rol=Rol.ADMINISTRATIVO)
HONORARIO = {"forma_pago": FormaPago.HONORARIO_MENSUAL, "valor_mensual": Decimal("3000000")}


def proyecto(nombre: str, inicio: date, fin: date, cargo: str = "Docente", **pago) -> dict:
    """Datos de una vinculación; por defecto, honorario mensual de 3.000.000."""
    return {"proyecto": nombre, "cargo": cargo, "fecha_inicio": inicio, "fecha_fin": fin,
            **(pago or HONORARIO)}


@dataclass
class Persona:
    """Un colaborador de la demostración y el caso de la matriz que muestra."""
    nombre: str
    cedula: str
    correo: str
    proyectos: List[dict]
    caso: str
    con_contrato: bool = True
    activo: bool = True
    historicas: int = 0
    primer_mes: int = field(default=5)   # mes de 2026 de la primera cuenta histórica


CONECTA = "Conecta Futuro"
PERSONAS = [
    Persona("Laura Gómez", "1037654321", "laura.gomez@correo.com", [
        proyecto(CONECTA, date(2026, 5, 1), date(2027, 4, 30)),
        proyecto("Soy Digital", date(2026, 6, 1), date(2027, 5, 31), "Analista de datos")],
            "CP-41 y CP-48: última cuenta 6 -> cuentas 7 y 8, una por proyecto", historicas=6),
    Persona("Carlos Pérez", "98000444", "carlos.perez@correo.com", [
        proyecto("Talento Tec", date(2026, 9, 1), date(2027, 2, 28), "Mentor",
                 forma_pago=FormaPago.VALOR_TOTAL_DIVIDIDO, valor_total=Decimal("18000000"),
                 numero_meses=6)],
            "CP-42 y CP-49: 18.000.000 a 6 meses -> cuenta 3 por 3.000.000",
            historicas=2, primer_mes=9),
    Persona("Diana Mejía", "43111222", "diana.mejia@correo.com",
            [proyecto(CONECTA, date(2026, 11, 16), date(2027, 4, 30))],
            "CP-43: inicia el 16/11 -> 15 días, 1.500.000"),
    Persona("Felipe Torres", "71222333", "felipe.torres@correo.com",
            [proyecto(CONECTA, date(2026, 5, 1), date(2026, 11, 10))],
            "CP-44: termina el 10/11 -> 10 días, 1.000.000"),
    Persona("Marta Díaz", "32000333", "marta.diaz@correo.com",
            [proyecto(CONECTA, date(2026, 5, 1), date(2026, 10, 31))],
            "CP-45: vinculación vencida el 31/10 -> no aparece en el corte"),
    Persona("Camila Rojas", "52333444", "camila.rojas@correo.com",
            [proyecto(CONECTA, date(2026, 5, 1), date(2026, 11, 1))],
            "CP-46: termina el 01/11 -> 1 día, 100.000"),
    Persona("Andrés Ruiz", "71000111", "andres.ruiz@correo.com",
            [proyecto(CONECTA, date(2026, 5, 1), date(2027, 4, 30))],
            "CP-47: colaborador inactivo -> no aparece en el corte", activo=False),
    Persona("Sofía Restrepo", "43000222", "sofia.restrepo@correo.com",
            [proyecto(CONECTA, date(2026, 5, 1), date(2027, 4, 30))],
            "CP-55: sin contrato -> no aparece en el corte", con_contrato=False),
    Persona("Pedro Ruiz", "15000555", "pedro.ruiz",
            [proyecto(CONECTA, date(2026, 12, 1), date(2027, 5, 31))],
            "CP-60 y CP-61: correo sin arroba -> contrato en ERROR, listo para reenviar"),
]
ESPERADO = """
Qué se debe ver al generar el corte de 2026-11 (pantalla Cuentas de cobro, perfil Auxiliar):
  Recuadro verde: "6 cuentas generadas"
    Laura Gómez    Conecta Futuro   cuenta 7   30 días   3.000.000   (CP-41)
    Laura Gómez    Soy Digital      cuenta 8   30 días   3.000.000   (CP-48)
    Carlos Pérez   Talento Tec      cuenta 3   30 días   3.000.000   (CP-42 y CP-49)
    Diana Mejía    Conecta Futuro   cuenta 1   15 días   1.500.000   (CP-43)
    Felipe Torres  Conecta Futuro   cuenta 1   10 días   1.000.000   (CP-44)
    Camila Rojas   Conecta Futuro   cuenta 1    1 día      100.000   (CP-46)
  No aparecen: Marta Díaz (venció el 31/10, CP-45), Andrés Ruiz (inactivo, CP-47),
  Sofía Restrepo (sin contrato, CP-55) ni Pedro Ruiz (su proyecto empieza en diciembre).
  Un segundo corte del mismo mes responde "El periodo 2026-11 ya fue procesado" (CP-50).

En la ficha de Pedro Ruiz, el historial documental muestra su contrato en ERROR con el botón
Reenviar: corrija el correo (por ejemplo, pedro.ruiz@correo.com) y pulse Reenviar (CP-61).
Los correos enviados se ven en Mailpit: http://localhost:8025
"""


def _historicas(contenedor: Contenedor, id_colaborador: int, persona: Persona) -> None:
    """Cuentas anteriores, como si vinieran del Excel que se usa hoy: no pasan por el corte."""
    vinculacion = contenedor.repositorios.colaboradores.buscar_por_id(
        id_colaborador).vinculaciones[0]
    for consecutivo in range(1, persona.historicas + 1):
        periodo = f"2026-{persona.primer_mes + consecutivo - 1:02d}"
        pdf = GeneradorPDF().generar(
            f"CUENTA DE COBRO N.° {consecutivo}",
            [f"Cuenta de cobro de {persona.nombre}, periodo {periodo}, por $3.000.000.",
             "Cuenta anterior a la entrada en uso del sistema, cargada para la demostración."])
        contenedor.repositorios.cuentas.guardar(CuentaCobro(
            id_colaborador=id_colaborador, id_vinculacion=vinculacion.id_vinculacion,
            consecutivo=consecutivo, periodo=periodo, proyecto=vinculacion.proyecto, dias=30,
            valor=Decimal("3000000"), pdf=pdf,
            fecha_generacion=date(2026, int(periodo[-2:]), 25)))


def _contratos(contenedor: Contenedor, id_colaborador: int, persona: Persona) -> Optional[str]:
    """Carga los cuatro documentos, genera el contrato de cada proyecto y lo envía por correo."""
    soporte = GeneradorPDF().generar("DOCUMENTO DE SOPORTE", [f"Soporte de {persona.nombre}."])
    for tipo in TipoDocumento:
        contenedor.documentos.cargar(id_colaborador, tipo.value,
                                     Archivo(f"{tipo.value.lower()}.pdf", soporte), AUXILIAR)
    envio = None
    for vinculacion in contenedor.repositorios.colaboradores.buscar_por_id(
            id_colaborador).vinculaciones:
        contrato = contenedor.contratos.generar_contrato(
            id_colaborador, vinculacion.id_vinculacion, AUXILIAR).datos
        envio = contenedor.envios.enviar(TipoDocumentoGenerado.CONTRATO, contrato.id_contrato,
                                         AUXILIAR.rol.value)
    return "correo enviado" if envio.exito else f"correo NO enviado ({envio.detalle[0]})"


def _cargar_persona(contenedor: Contenedor, persona: Persona) -> str:
    """Carga un colaborador completo, o no hace nada si su cédula ya existe."""
    if contenedor.repositorios.colaboradores.existe_documento(persona.cedula):
        return f"= {persona.nombre}: ya existía, no se tocó."

    datos = {"nombre_completo": persona.nombre, "numero_documento": persona.cedula,
             "correo": persona.correo, "banco": "Bancolombia", "numero_cuenta": "12345678901",
             **persona.proyectos[0]}
    id_colaborador = contenedor.colaboradores.registrar(datos, AUXILIAR).datos.id_colaborador
    for otro in persona.proyectos[1:]:
        contenedor.colaboradores.agregar_vinculacion(id_colaborador, otro, AUXILIAR)

    detalle = [f"{len(persona.proyectos)} proyecto(s)"]
    if persona.con_contrato:
        detalle.append(f"contrato generado, {_contratos(contenedor, id_colaborador, persona)}")
    if persona.historicas:
        _historicas(contenedor, id_colaborador, persona)
        detalle.append(f"{persona.historicas} cuentas históricas")
    if not persona.activo:
        contenedor.colaboradores.cambiar_estado(id_colaborador, EstadoColaborador.INACTIVO,
                                                AUXILIAR)
        detalle.append("inactivo")
    return f"+ {persona.nombre} (id {id_colaborador}): {', '.join(detalle)}. {persona.caso}"


def cargar(contenedor: Contenedor) -> List[str]:
    """Carga los colaboradores de la demostración y devuelve una línea por cada uno."""
    return [_cargar_persona(contenedor, persona) for persona in PERSONAS]


def main() -> int:
    """Carga los datos en la base que diga CDP_BD_URL."""
    configuracion = Configuracion.del_arranque()
    if not configuracion.usa_base_de_datos:
        print("Falta CDP_BD_URL: copie .env.example como .env o defina la variable. "
              "Los datos de demostración se cargan en PostgreSQL, no en memoria.")
        return 1
    try:
        lineas = cargar(construir_contenedor(configuracion))
    except ErrorPersistencia as error:
        print("No se pudo usar la base de datos. Revise que Docker esté arriba "
              "(docker compose up -d) y que las tablas existan (alembic upgrade head).")
        print(f"Detalle: {str(error).splitlines()[0]}")
        return 1
    print("Datos de demostración:")
    print("\n".join(f"  {linea}" for linea in lineas))
    print(ESPERADO)
    return 0


if __name__ == "__main__":
    sys.exit(main())
