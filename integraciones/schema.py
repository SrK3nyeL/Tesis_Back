"""Contrato de entrada compartido por la documentación JSON y el panel web."""

EXAMPLE_PAYLOAD = {
    "customerID": "EXT-0001",
    "gender": "Female",
    "SeniorCitizen": 0,
    "Partner": "Yes",
    "Dependents": "No",
    "tenure": 5,
    "PhoneService": "Yes",
    "MultipleLines": "No",
    "InternetService": "Fiber optic",
    "OnlineSecurity": "No",
    "OnlineBackup": "No",
    "DeviceProtection": "No",
    "TechSupport": "No",
    "StreamingTV": "Yes",
    "StreamingMovies": "Yes",
    "Contract": "Month-to-month",
    "PaperlessBilling": "Yes",
    "PaymentMethod": "Electronic check",
    "MonthlyCharges": 95.50,
    "TotalCharges": 477.50,
}


def _field(name, label, data_type, description, *, values=None, minimum=None, maximum=None,
           required=True, group="Servicio"):
    item = {
        "name": name,
        "label": label,
        "type": data_type,
        "required": required,
        "group": group,
        "description": description,
        "example": EXAMPLE_PAYLOAD[name],
    }
    if values is not None:
        item["allowed_values"] = values
    if minimum is not None:
        item["minimum"] = minimum
    if maximum is not None:
        item["maximum"] = maximum
    return item


DATA_FIELDS = [
    _field("customerID", "Código del cliente", "string", "Identificador externo para trazabilidad; no participa en el cálculo.", required=False, group="Identificación"),
    _field("gender", "Género", "string", "Género registrado del cliente.", values=["Female", "Male"], group="Perfil"),
    _field("SeniorCitizen", "Adulto mayor", "integer", "Indica si el cliente es adulto mayor.", values=[0, 1], group="Perfil"),
    _field("Partner", "Tiene pareja", "string", "Indica si declara pareja.", values=["Yes", "No"], group="Perfil"),
    _field("Dependents", "Tiene dependientes", "string", "Indica si tiene personas dependientes.", values=["Yes", "No"], group="Perfil"),
    _field("tenure", "Permanencia", "integer", "Meses de permanencia en la empresa.", minimum=0, maximum=100, group="Perfil"),
    _field("PhoneService", "Servicio telefónico", "string", "Indica si cuenta con telefonía.", values=["Yes", "No"]),
    _field("MultipleLines", "Múltiples líneas", "string", "Configuración de líneas telefónicas.", values=["Yes", "No", "No phone service"]),
    _field("InternetService", "Servicio de internet", "string", "Tecnología de acceso a internet.", values=["DSL", "Fiber optic", "No"]),
    _field("OnlineSecurity", "Seguridad en línea", "string", "Servicio adicional de seguridad.", values=["Yes", "No", "No internet service"]),
    _field("OnlineBackup", "Respaldo en línea", "string", "Servicio adicional de copias de seguridad.", values=["Yes", "No", "No internet service"]),
    _field("DeviceProtection", "Protección de equipo", "string", "Servicio de protección del dispositivo.", values=["Yes", "No", "No internet service"]),
    _field("TechSupport", "Soporte técnico", "string", "Servicio de soporte contratado.", values=["Yes", "No", "No internet service"]),
    _field("StreamingTV", "Streaming TV", "string", "Servicio de televisión por streaming.", values=["Yes", "No", "No internet service"]),
    _field("StreamingMovies", "Streaming películas", "string", "Servicio de películas por streaming.", values=["Yes", "No", "No internet service"]),
    _field("Contract", "Contrato", "string", "Modalidad contractual vigente.", values=["Month-to-month", "One year", "Two year"], group="Facturación"),
    _field("PaperlessBilling", "Facturación electrónica", "string", "Uso de comprobantes sin papel.", values=["Yes", "No"], group="Facturación"),
    _field("PaymentMethod", "Método de pago", "string", "Medio usado para pagar el servicio.", values=["Electronic check", "Mailed check", "Bank transfer (automatic)", "Credit card (automatic)"], group="Facturación"),
    _field("MonthlyCharges", "Cargo mensual", "number", "Importe mensual actual.", minimum=0, maximum=10000, group="Facturación"),
    _field("TotalCharges", "Cargo total", "number", "Importe acumulado durante la permanencia.", minimum=0, maximum=1000000, group="Facturación"),
]

CSV_COLUMNS = [field["name"] for field in DATA_FIELDS]


def csv_header_errors(fieldnames):
    """Valida el contrato exacto para evitar columnas omitidas o ignoradas silenciosamente."""
    names = [name.strip() for name in (fieldnames or []) if name and name.strip()]
    return {
        "missing": [column for column in CSV_COLUMNS if column not in names],
        "unexpected": [column for column in names if column not in CSV_COLUMNS],
    }


def schema_document():
    return {
        "schema_version": "1.0",
        "encoding": "UTF-8",
        "fields": DATA_FIELDS,
        "csv_columns": CSV_COLUMNS,
        "example": EXAMPLE_PAYLOAD,
        "rules": [
            "Los nombres de campos y valores categóricos distinguen mayúsculas y minúsculas.",
            "customerID es opcional, pero se recomienda para trazabilidad.",
            "Si tenure es mayor que cero, TotalCharges no puede ser cero cuando MonthlyCharges es positivo.",
            "Si InternetService es No, los servicios dependientes deben usar No internet service.",
            "Si PhoneService es No, MultipleLines debe usar No phone service.",
            "Los CSV deben usar exactamente las columnas publicadas, sin columnas desconocidas.",
            "Para una predicción individual también puede enviarse únicamente cliente con el ID interno registrado.",
        ],
    }
