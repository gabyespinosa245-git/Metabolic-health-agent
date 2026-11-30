"""OpenTelemetry distributed tracing setup for ADK agents and tools."""

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SimpleSpanProcessor,
)

from ..config.settings import get_settings

_INITIALIZED = False


def init_tracing(service_name: str = "metabolic-health-adk-agent") -> trace.Tracer:
    """Initialize OpenTelemetry TracerProvider once per process.

    Supports local console/quiet tracing for development & tests, or Google Cloud Trace
    when TRACE_EXPORT_MODE='gcp'.

    Args:
        service_name: OpenTelemetry resource service.name attribute.

    Returns:
        Configured OpenTelemetry Tracer.
    """
    global _INITIALIZED
    if not _INITIALIZED:
        settings = get_settings()
        resource = Resource.create({"service.name": service_name})
        provider = TracerProvider(resource=resource)

        mode = settings.trace_export_mode.lower()
        if mode == "gcp" and settings.gcp_project_id:
            try:
                from opentelemetry.exporter.cloud_trace import (  # type: ignore[import-untyped]
                    CloudTraceSpanExporter,
                )

                exporter = CloudTraceSpanExporter(project_id=settings.gcp_project_id)
                provider.add_span_processor(BatchSpanProcessor(exporter))
            except Exception:
                provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
        elif mode == "console":
            provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
        # When mode == "none", provider still generates valid trace/span IDs without stdout noise.

        trace.set_tracer_provider(provider)
        _INITIALIZED = True

    return trace.get_tracer(service_name)


def get_tracer(name: str = "metabolic_health_agent") -> trace.Tracer:
    """Return an OpenTelemetry Tracer, initializing tracing if needed."""
    init_tracing()
    return trace.get_tracer(name)
