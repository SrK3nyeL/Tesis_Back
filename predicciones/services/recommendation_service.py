"""Reglas que convierten una prediccion en acciones explicables de retencion."""

from predicciones.models import Prediccion


def _accion(codigo, titulo, motivo, accion, indicador):
    return {
        "codigo": codigo,
        "titulo": titulo,
        "motivo": motivo,
        "accion": accion,
        "indicador": indicador,
    }


def generar_plan_accion(datos, nivel_riesgo):
    """Sugiere acciones sin presentar las señales del modelo como causas."""
    datos = datos or {}
    if nivel_riesgo == Prediccion.NivelRiesgo.ALTO:
        prioridad = "urgente"
        plazo = "Contactar dentro de las proximas 24 horas"
        resumen = (
            "Existe una señal elevada de abandono. Prioriza una conversación de "
            "retención, confirma el motivo real y acuerda una solución concreta."
        )
    elif nivel_riesgo == Prediccion.NivelRiesgo.MEDIO:
        prioridad = "preventiva"
        plazo = "Contactar durante los proximos 7 dias"
        resumen = (
            "Hay señales que conviene atender antes de que aumente el riesgo. "
            "Realiza una revisión preventiva del servicio y registra el resultado."
        )
    else:
        prioridad = "seguimiento"
        plazo = "Revisar en el siguiente contacto programado"
        resumen = (
            "El riesgo actual es bajo. Mantén la calidad del servicio y monitorea "
            "cambios en facturación, uso o solicitudes de soporte."
        )

    acciones = []
    if nivel_riesgo in {Prediccion.NivelRiesgo.ALTO, Prediccion.NivelRiesgo.MEDIO}:
        acciones.append(_accion(
            "contacto_retencion",
            "Confirmar el motivo con el cliente",
            "La probabilidad indica riesgo, pero el modelo no conoce por sí solo la causa real.",
            "Contactar por el canal preferido, preguntar por facturación, calidad, soporte y competencia; registrar el motivo declarado.",
            "Contacto realizado y motivo registrado",
        ))

    if datos.get("Contract") == "Month-to-month":
        acciones.append(_accion(
            "contrato",
            "Proponer una alternativa de permanencia",
            "El contrato mes a mes aporta menor estabilidad que los contratos de mayor plazo.",
            "Presentar una opción anual con beneficio transparente. No aplicar descuentos sin validar interés y condiciones.",
            "Oferta presentada y respuesta del cliente",
        ))

    tenure = datos.get("tenure")
    if isinstance(tenure, (int, float)) and tenure <= 6:
        acciones.append(_accion(
            "onboarding",
            "Reforzar el acompañamiento inicial",
            f"El cliente registra {int(tenure)} meses de permanencia y todavía está en una etapa temprana.",
            "Revisar instalación, comprensión del plan, primer recibo y canales de ayuda; resolver pendientes de incorporación.",
            "Pendientes de incorporación resueltos",
        ))

    internet = datos.get("InternetService")
    if internet != "No" and datos.get("TechSupport") == "No":
        acciones.append(_accion(
            "soporte",
            "Ofrecer soporte preventivo",
            "El cliente tiene internet, pero no cuenta con soporte técnico contratado.",
            "Realizar un diagnóstico breve de estabilidad y explicar una opción de soporte o asistencia sin imponerla.",
            "Diagnóstico realizado o soporte activado",
        ))

    missing_services = [
        label for field, label in (
            ("OnlineSecurity", "seguridad en línea"),
            ("OnlineBackup", "respaldo"),
            ("DeviceProtection", "protección del equipo"),
        )
        if internet != "No" and datos.get(field) == "No"
    ]
    if len(missing_services) >= 2:
        acciones.append(_accion(
            "servicios_valor",
            "Revisar servicios que aporten valor",
            f"No tiene activos: {', '.join(missing_services)}.",
            "Identificar si alguno resuelve una necesidad real y ofrecer una prueba o paquete simple; evitar agregar servicios no solicitados.",
            "Servicio relevante evaluado por el cliente",
        ))

    monthly_charges = datos.get("MonthlyCharges")
    if isinstance(monthly_charges, (int, float)) and monthly_charges >= 80:
        acciones.append(_accion(
            "facturacion",
            "Revisar factura y valor percibido",
            f"El cargo mensual registrado es {monthly_charges:.2f}, por lo que conviene confirmar que el plan siga siendo adecuado.",
            "Explicar los conceptos del recibo, detectar cargos poco utilizados y comparar un plan ajustado al consumo real.",
            "Factura explicada y plan confirmado o ajustado",
        ))

    if datos.get("PaymentMethod") == "Electronic check":
        acciones.append(_accion(
            "pago",
            "Facilitar un medio de pago estable",
            "El pago mediante cheque electrónico puede requerir más intervención que un débito automático.",
            "Ofrecer pago automático solo con autorización y explicar fechas, alertas y procedimiento de cancelación.",
            "Método de pago confirmado o actualizado",
        ))

    if datos.get("SeniorCitizen") == 1:
        acciones.append(_accion(
            "atencion_asistida",
            "Usar atención asistida y lenguaje claro",
            "El registro indica que el cliente es adulto mayor.",
            "Confirmar su canal preferido, explicar cambios paso a paso y verificar comprensión antes de cerrar la atención.",
            "Preferencia de atención registrada",
        ))

    if not acciones:
        acciones.append(_accion(
            "seguimiento",
            "Mantener seguimiento de satisfacción",
            "No se detectó una condición operativa específica dentro de las reglas disponibles.",
            "Confirmar satisfacción en el siguiente contacto y monitorear cambios relevantes en servicio o facturación.",
            "Satisfacción registrada",
        ))

    limit = 5 if nivel_riesgo == Prediccion.NivelRiesgo.ALTO else 4
    return {
        "prioridad": prioridad,
        "plazo": plazo,
        "resumen": resumen,
        "acciones": acciones[:limit],
        "nota": (
            "Estas acciones se basan en señales del modelo y reglas operativas. "
            "No prueban causalidad ni garantizan que el cliente permanezca."
        ),
    }
