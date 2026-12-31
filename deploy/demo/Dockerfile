FROM python:3.15-slim
RUN pip install --no-cache-dir opentelemetry-sdk==1.46.2 opentelemetry-exporter-otlp-proto-http==1.46.2 \
    opentelemetry-instrumentation-logging==0.67b2
COPY app.py /app.py
USER nobody
CMD ["python", "-u", "/app.py"]
