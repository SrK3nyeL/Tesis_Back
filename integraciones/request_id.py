import hashlib
import json
import re
import uuid


def get_request_id(request):
    """Conserva un identificador seguro del consumidor o genera uno nuevo."""
    supplied = request.headers.get("X-Request-ID", "") if request is not None else ""
    if re.fullmatch(r"[A-Za-z0-9._-]{1,100}", supplied):
        return supplied
    return str(uuid.uuid4())


def payload_hash(value):
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
