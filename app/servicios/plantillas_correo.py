"""Plantillas de correo: una por tipo de documento, con asunto, cuerpo y el PDF adjunto (EN-03).

El destinatario es el correo que el colaborador tiene registrado en ese momento: si lo
corrigió en la ficha, el reenvío usa el nuevo (EN-07).
"""
from app.dominio.entidades import Colaborador, Contrato, CuentaCobro
from app.servicios.enviador_correo import Correo
from app.servicios.formato import pesos

DESPEDIDA = "Este es un mensaje automático de CriterDocs and People. CRITERTEC."


def correo_del_contrato(colaborador: Colaborador, contrato: Contrato) -> Correo:
    """Correo con el contrato de prestación de servicios."""
    return Correo(
        destinatario=colaborador.correo,
        asunto=f"Su contrato de prestación de servicios N.° {contrato.numero}",
        cuerpo=(f"Hola, {colaborador.nombre_completo}.\n\n"
                f"Adjunto encontrará su contrato de prestación de servicios N.° "
                f"{contrato.numero} del proyecto {contrato.proyecto}.\n\n{DESPEDIDA}"),
        nombre_adjunto=contrato.nombre_archivo, adjunto=contrato.pdf)


def correo_de_la_cuenta(colaborador: Colaborador, cuenta: CuentaCobro) -> Correo:
    """Correo con la cuenta de cobro del periodo."""
    return Correo(
        destinatario=colaborador.correo,
        asunto=f"Cuenta de cobro N.° {cuenta.consecutivo}, periodo {cuenta.periodo}",
        cuerpo=(f"Hola, {colaborador.nombre_completo}.\n\n"
                f"Adjunto encontrará su cuenta de cobro N.° {cuenta.consecutivo} del periodo "
                f"{cuenta.periodo}, por ${pesos(cuenta.valor)}, del proyecto {cuenta.proyecto}."
                f"\n\n{DESPEDIDA}"),
        nombre_adjunto=cuenta.nombre_archivo, adjunto=cuenta.pdf)
