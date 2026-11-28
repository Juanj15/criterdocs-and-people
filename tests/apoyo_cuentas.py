"""Datos de prueba de la HU-04: colaboradores con contrato y cuentas históricas.

Se arman directamente en los repositorios, como si vinieran del Excel que se usa hoy.
Sirve igual con los repositorios en memoria y con los de PostgreSQL.
"""
from datetime import date
from decimal import Decimal

from app.dominio.entidades import (Colaborador, Contrato, CuentaCobro, EstadoColaborador,
                                   FormaPago, Vinculacion)

PDF = b"%PDF-1.4 documento de prueba"
NOVIEMBRE = "2026-11"


def proyecto(nombre="Conecta Futuro", inicio=date(2026, 5, 1), fin=date(2027, 4, 30),
             **cambios) -> Vinculacion:
    """Proyecto con honorario mensual de 3.000.000, vigente todo noviembre de 2026."""
    datos = {"proyecto": nombre, "cargo": "Docente", "fecha_inicio": inicio, "fecha_fin": fin,
             "forma_pago": FormaPago.HONORARIO_MENSUAL, "valor_mensual": Decimal("3000000")}
    return Vinculacion(**{**datos, **cambios})


def proyecto_valor_total(nombre="Talento Tec", **cambios) -> Vinculacion:
    """Proyecto de valor total de 18.000.000 a 6 meses."""
    return proyecto(nombre, forma_pago=FormaPago.VALOR_TOTAL_DIVIDIDO, valor_mensual=None,
                    valor_total=Decimal("18000000"), numero_meses=6, **cambios)


class Escenario:
    """Arma colaboradores, contratos y cuentas históricas en los repositorios."""

    def __init__(self, colaboradores, contratos, cuentas) -> None:
        self.colaboradores = colaboradores
        self.contratos = contratos
        self.cuentas = cuentas

    def colaborador(self, nombre: str, cedula: str, *vinculaciones: Vinculacion,
                    activo: bool = True, con_contrato: bool = True,
                    historicas: int = 0) -> Colaborador:
        """Guarda un colaborador con sus proyectos, sus contratos y sus cuentas anteriores."""
        guardado = self.colaboradores.guardar(Colaborador(
            nombre_completo=nombre, numero_documento=cedula,
            correo=f"{nombre.split()[0].lower()}@correo.com", banco="Bancolombia",
            numero_cuenta="12345678901",
            estado=EstadoColaborador.ACTIVO if activo else EstadoColaborador.INACTIVO,
            vinculaciones=list(vinculaciones) or [proyecto()]))
        if con_contrato:
            for vinculacion in guardado.vinculaciones:
                self.contrato(guardado, vinculacion)
        self.historicas(guardado, historicas)
        return guardado

    def contrato(self, colaborador: Colaborador, vinculacion: Vinculacion) -> Contrato:
        """Contrato ya generado para la vinculación."""
        return self.contratos.guardar(Contrato(
            id_colaborador=colaborador.id_colaborador,
            id_vinculacion=vinculacion.id_vinculacion,
            numero=f"PS-2026-{vinculacion.id_vinculacion:04d}", proyecto=vinculacion.proyecto,
            forma_pago=vinculacion.forma_pago, pdf=PDF, fecha_generacion=date(2026, 5, 2)))

    def historicas(self, colaborador: Colaborador, cantidad: int) -> None:
        """Cuentas anteriores del colaborador: la última es la de octubre de 2026."""
        vinculacion = colaborador.vinculaciones[0]
        for consecutivo in range(1, cantidad + 1):
            mes = 10 - cantidad + consecutivo
            self.cuentas.guardar(CuentaCobro(
                id_colaborador=colaborador.id_colaborador,
                id_vinculacion=vinculacion.id_vinculacion, consecutivo=consecutivo,
                periodo=f"2026-{mes:02d}", proyecto=vinculacion.proyecto, dias=30,
                valor=Decimal("3000000"), pdf=PDF, fecha_generacion=date(2026, mes, 25)))
