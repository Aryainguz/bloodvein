"""Three pretend services that log through the official OpenTelemetry Python SDK.

Nothing here knows about chvein: the exporter is configured with the standard OTEL_* variables.
The messages contain made-up personal data on purpose, so you can see it masked in the UI.
"""
import logging
import random
import time

from opentelemetry.exporter.otlp.proto.http.log_exporter import OTLPLogExporter
from opentelemetry.instrumentation.logging.handler import LoggingHandler
from opentelemetry.sdk.logs import LoggerProvider
from opentelemetry.sdk.logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.resources import Resource


def service(name):
    provider = LoggerProvider(resource=Resource.create({"service.name": name, "deployment.environment.name": "demo"}))
    provider.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter(), schedule_delay_millis=500))
    log = logging.getLogger(name)
    log.setLevel(logging.DEBUG)
    log.propagate = False
    log.addHandler(LoggingHandler(logger_provider=provider))
    return log


checkout, payments, auth = service("checkout"), service("payments"), service("auth")
print("sending logs; open http://localhost:8080")
while True:
    user = f"{random.choice(['ada', 'grace', 'linus', 'margaret'])}{random.randint(1, 99)}@example.com"
    order, ms = random.randint(10000, 99999), int(random.lognormvariate(4, 0.8))
    path = {"http.route": "/api/checkout", "duration_ms": ms}
    checkout.info("order %d placed by %s", order, user, extra={**path, "http.response.status_code": 200})
    auth.info("session opened with Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.%d.demo", order, extra={"user.email": user})
    if random.random() < 0.2:
        payments.warning("retrying card processor for order %d, api_key=sk_live_%d", order, order, extra=path)
    if random.random() < 0.08:
        try:
            raise TimeoutError(f"card processor did not answer in {ms * 20} ms")
        except TimeoutError:
            payments.exception("payment failed for %s", user, extra={**path, "http.response.status_code": 502})
    time.sleep(random.uniform(0.05, 0.4))
