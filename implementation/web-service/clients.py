"""HTTP client for the prediction service (standard library only).

Every call has a timeout. If a service cannot be reached, ServiceUnavailable is raised
and the web service shows a friendly 503 page instead of crashing.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

URLS = {"prediction": os.environ.get("PREDICTION_URL", "http://127.0.0.1:5002")}
INTERNAL_KEY = os.environ.get("INTERNAL_API_KEY", "")
TIMEOUT = float(os.environ.get("SERVICE_TIMEOUT", "5"))
# a service that sleeps (free hosts) needs about a minute to wake up: raise this there
HEALTH_TIMEOUT = float(os.environ.get("HEALTH_TIMEOUT", "2"))


class ServiceUnavailable(Exception):
    def __init__(self, service):
        super().__init__(f"{service} service is not available")
        self.service = service


def call(service, method, path, payload=None, params=None, timeout=None):
    """Return (status_code, json_body). Raises ServiceUnavailable on network errors."""
    url = URLS[service].rstrip("/") + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json", "X-Internal-Key": INTERNAL_KEY}
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout or TIMEOUT) as resp:
            return resp.status, _json(resp.read())
    except urllib.error.HTTPError as e:   # the service answered with 4xx/5xx
        if e.code in (502, 503, 504):     # the platform's proxy answers this while a service is down or waking up
            raise ServiceUnavailable(service) from e
        return e.code, _json(e.read())
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ServiceUnavailable(service) from e


def _json(raw):
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None


# ---- prediction ----
_cache = {}


def _get(path, key):
    """GET from the prediction service and return body[key]; any bad answer means 'not available'."""
    status, body = call("prediction", "GET", path)
    if status != 200 or not isinstance(body, dict) or key not in body:
        raise ServiceUnavailable("prediction")
    return body[key]


def symptoms():
    """The symptom list never changes while the service runs, so keep it in memory."""
    if "symptoms" not in _cache:
        _cache["symptoms"] = _get("/symptoms", "symptoms")
    return _cache["symptoms"]


def diseases():
    if "diseases" not in _cache:
        _cache["diseases"] = _get("/diseases", "diseases")
    return _cache["diseases"]


def disease(name):
    return diseases().get(name) or _get("/diseases/" + urllib.parse.quote(name), "info")


def predict(chosen):
    status, body = call("prediction", "POST", "/predict", {"symptoms": chosen})
    if status not in (200, 400) or not isinstance(body, dict):
        raise ServiceUnavailable("prediction")
    return status, body


def model_accuracy():
    return _get("/model", "accuracy") * 100


# ---- health ----
def health(service="prediction"):
    """'ok' or 'down' for one service."""
    try:
        status, _ = call(service, "GET", "/health", timeout=HEALTH_TIMEOUT)
        return "ok" if status == 200 else "down"
    except ServiceUnavailable:
        return "down"
