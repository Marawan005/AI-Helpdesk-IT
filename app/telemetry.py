"""OpenTelemetry traces, metrics and logs. Text is redacted before it leaves the process.

Spans are always written to a local JSONL file (used for drift and trace export) and,
when OTLP_ENDPOINT is set, also sent to Grafana (Tempo, Prometheus, Loki).
"""
import json
import logging
import pathlib
import threading
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.logs import SeverityNumber
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor, SpanExporter, SpanExportResult

from app import guards

VERSION = "0.1.0"
MAX_TRACE_BYTES = 50_000_000


class JsonlExporter(SpanExporter):
    def __init__(self, path: str):
        self.path, self.lock = pathlib.Path(path), threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def export(self, spans):
        lines = [json.dumps({"name": s.name, "trace_id": f"{s.context.trace_id:032x}",
                             "span_id": f"{s.context.span_id:016x}",
                             "parent_id": f"{s.parent.span_id:016x}" if s.parent else None,
                             "start": s.start_time / 1e9, "ms": round((s.end_time - s.start_time) / 1e6, 2),
                             "attributes": dict(s.attributes or {})}) for s in spans]
        with self.lock:
            if self.path.exists() and self.path.stat().st_size > MAX_TRACE_BYTES:
                self.path.replace(self.path.with_suffix(".jsonl.1"))
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write("\n".join(lines) + "\n")
        return SpanExportResult.SUCCESS


class OtelHandler(logging.Handler):
    """Forwards Python log records to OpenTelemetry (the SDK no longer ships such a handler)."""

    LEVELS = {logging.DEBUG: SeverityNumber.DEBUG, logging.INFO: SeverityNumber.INFO,
              logging.WARNING: SeverityNumber.WARN, logging.ERROR: SeverityNumber.ERROR,
              logging.CRITICAL: SeverityNumber.FATAL}

    def __init__(self, target):
        super().__init__()
        self.target = target

    def emit(self, record: logging.LogRecord) -> None:
        self.target.emit(timestamp=int(record.created * 1e9), severity_text=record.levelname,
                         severity_number=self.LEVELS.get(record.levelno, SeverityNumber.INFO),
                         body=record.getMessage(), attributes={"logger": record.name})


class Telemetry:
    def __init__(self, trace_file: str, otlp_endpoint: str = "", names: tuple[str, ...] = ()):
        resource = Resource.create({"service.name": "smartenroll", "service.version": VERSION})
        self.names, self.log_provider = names, None
        self.provider = TracerProvider(resource=resource)
        self.provider.add_span_processor(SimpleSpanProcessor(JsonlExporter(trace_file)))
        readers = []
        if otlp_endpoint:
            self._otlp_logs(otlp_endpoint, resource)
            from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
            self.provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(f"{otlp_endpoint}/v1/traces")))
            readers = [PeriodicExportingMetricReader(OTLPMetricExporter(f"{otlp_endpoint}/v1/metrics"),
                                                     export_interval_millis=10_000)]
        self.tracer = self.provider.get_tracer("smartenroll")
        self.meters = MeterProvider(resource=resource, metric_readers=readers)
        meter = self.meters.get_meter("smartenroll")
        self.counters = {n: meter.create_counter(f"se_{n}") for n in (
            "requests", "tool_calls", "tool_errors", "guard_blocks", "escalations", "proposals",
            "commits", "unauthorized_blocked", "ungrounded", "tokens")}
        self.histograms = {n: meter.create_histogram(f"se_{n}", unit="s") for n in (
            "turn_duration", "llm_duration", "tool_duration", "queue_wait")}
        self.gauge = meter.create_gauge("se_drift_psi")
        self.log = logging.getLogger("smartenroll")

    def _otlp_logs(self, endpoint, resource):
        from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
        from opentelemetry.sdk.logs import LoggerProvider
        from opentelemetry.sdk.logs.export import BatchLogRecordProcessor
        self.log_provider = LoggerProvider(resource=resource)
        self.log_provider.add_log_record_processor(
            BatchLogRecordProcessor(OTLPLogExporter(f"{endpoint}/v1/logs")))
        logger = logging.getLogger("smartenroll")
        logger.setLevel(logging.INFO)
        logger.addHandler(OtelHandler(self.log_provider.get_logger("smartenroll")))

    def clean(self, value):
        if isinstance(value, str):
            return guards.redact(value, self.names)[:2000]
        return value

    @contextmanager
    def span(self, name: str, **attributes):
        """Attributes may also be added later through the yielded function."""
        with self.tracer.start_as_current_span(name) as span:
            def add(**more):
                for key, value in more.items():
                    if value is not None:
                        span.set_attribute(key, self.clean(value))
            add(**attributes)
            try:
                yield add
            except BaseException as exc:
                span.set_status(trace.StatusCode.ERROR, type(exc).__name__)
                raise

    def count(self, name: str, amount: int = 1, **labels) -> None:
        self.counters[name].add(amount, labels)

    def record(self, name: str, seconds: float, **labels) -> None:
        self.histograms[name].record(seconds, labels)

    def trace_id(self) -> str:
        return f"{trace.get_current_span().get_span_context().trace_id:032x}"

    def info(self, event: str, **fields) -> None:
        self.log.info("%s %s", event, json.dumps({k: self.clean(v) for k, v in fields.items()}))

    def flush(self) -> None:
        self.provider.force_flush()
        self.meters.force_flush()
        if self.log_provider:
            self.log_provider.force_flush()
