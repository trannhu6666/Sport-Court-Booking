from time import perf_counter

from prometheus_client import Counter, Histogram, make_asgi_app

HTTP_REQUESTS = Counter(
    "service_http_requests_total",
    "Total HTTP requests handled by this service.",
    ["method", "handler", "status"],
)
HTTP_REQUEST_DURATION = Histogram(
    "service_http_request_duration_seconds",
    "HTTP request duration in seconds.",
    ["method", "handler"],
)


def setup_metrics(app):
    @app.middleware("http")
    async def collect_http_metrics(request, call_next):
        if request.url.path == "/metrics":
            return await call_next(request)

        started = perf_counter()
        route = request.scope.get("route")
        handler = getattr(route, "path", "unmatched")
        status = "500"
        try:
            response = await call_next(request)
            status = str(response.status_code)
            return response
        finally:
            HTTP_REQUESTS.labels(request.method, handler, status).inc()
            HTTP_REQUEST_DURATION.labels(request.method, handler).observe(perf_counter() - started)

    app.mount("/metrics", make_asgi_app(), name="metrics")
