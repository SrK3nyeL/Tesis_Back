from rest_framework import serializers
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from ml.validation import validate_telco_consistency

from .models import Cliente


class ClienteSerializer(serializers.ModelSerializer):
    creado_por_nombre = serializers.CharField(source="creado_por.username", read_only=True)
    ultima_prediccion = serializers.SerializerMethodField()

    class Meta:
        model = Cliente
        exclude = ("creado_por",)
        read_only_fields = ("id", "creado_en", "actualizado_en", "creado_por_nombre", "ultima_prediccion")

    def validate(self, attrs):
        tenure = attrs.get("tenure", getattr(self.instance, "tenure", 0))
        monthly = attrs.get("monthly_charges", getattr(self.instance, "monthly_charges", 0))
        total = attrs.get("total_charges", getattr(self.instance, "total_charges", 0))
        if tenure > 0 and total == 0 and monthly > 0:
            raise serializers.ValidationError({"total_charges": "Debe ser mayor que cero cuando existe permanencia."})
        current = lambda name, default=None: attrs.get(name, getattr(self.instance, name, default))
        yes_no = lambda value: "Yes" if value else "No"
        payload = {
            "PhoneService": yes_no(current("phone_service", False)),
            "MultipleLines": current("multiple_lines"),
            "InternetService": current("internet_service"),
            "OnlineSecurity": current("online_security"),
            "OnlineBackup": current("online_backup"),
            "DeviceProtection": current("device_protection"),
            "TechSupport": current("tech_support"),
            "StreamingTV": current("streaming_tv"),
            "StreamingMovies": current("streaming_movies"),
        }
        field_map = {
            "MultipleLines": "multiple_lines", "OnlineSecurity": "online_security",
            "OnlineBackup": "online_backup", "DeviceProtection": "device_protection",
            "TechSupport": "tech_support", "StreamingTV": "streaming_tv",
            "StreamingMovies": "streaming_movies",
        }
        consistency_errors = validate_telco_consistency(payload)
        if consistency_errors:
            raise serializers.ValidationError({field_map.get(key, key): value for key, value in consistency_errors.items()})
        return attrs

    @extend_schema_field(OpenApiTypes.OBJECT)
    def get_ultima_prediccion(self, obj):
        prediction = obj.predicciones.order_by("-creado_en").first()
        if not prediction:
            return None
        return {"id": prediction.id, "probabilidad": prediction.probabilidad,
                "nivel_riesgo": prediction.nivel_riesgo, "creado_en": prediction.creado_en}
