"""Reglas semanticas compartidas por API, dashboard y cargas masivas."""

INTERNET_DEPENDENT_FIELDS = (
    "OnlineSecurity",
    "OnlineBackup",
    "DeviceProtection",
    "TechSupport",
    "StreamingTV",
    "StreamingMovies",
)


def validate_telco_consistency(payload):
    """Devuelve errores de coherencia sin depender de Django ni del modelo ML."""
    errors = {}
    internet = payload.get("InternetService")
    if internet == "No":
        for field in INTERNET_DEPENDENT_FIELDS:
            if payload.get(field) != "No internet service":
                errors[field] = "Debe ser 'No internet service' cuando el cliente no tiene internet."
    elif internet in {"DSL", "Fiber optic"}:
        for field in INTERNET_DEPENDENT_FIELDS:
            if payload.get(field) == "No internet service":
                errors[field] = "No puede indicar 'No internet service' cuando existe servicio de internet."

    phone = payload.get("PhoneService")
    multiple_lines = payload.get("MultipleLines")
    if phone == "No" and multiple_lines != "No phone service":
        errors["MultipleLines"] = "Debe ser 'No phone service' cuando no existe servicio telefonico."
    elif phone == "Yes" and multiple_lines == "No phone service":
        errors["MultipleLines"] = "No puede indicar 'No phone service' cuando existe servicio telefonico."

    return errors
