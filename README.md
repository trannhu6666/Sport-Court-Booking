# Sport-Court-Booking

Sports Court Booking is a shared SOA project built with FastAPI services, separate MySQL databases, an Nginx Gateway, and a shared HTML/CSS/JavaScript frontend.

For team ownership, integration boundaries, and maintained references, see the [Team Reading Guide](docs/integration/README.md).

## Run locally

Requirements: Docker Desktop with the Docker Compose plugin.

1. Copy `.env.example` to `.env` and replace the sample database password, JWT secret, and internal token with local values. Keep `.env` private. Google OAuth, Cloudinary, SMTP, and VNPay settings are only needed for the corresponding optional integrations.
2. Validate the Compose file with `docker compose config --quiet`.
3. Build and start the services with `docker compose up -d --build`.
4. Open the frontend through the Gateway at `http://localhost:8080`. Check startup with `docker compose ps` and `docker compose logs -f auth-service court-service booking-service payment-service nginx-gateway`.

The MySQL databases are reachable by services through Compose service names and are intentionally not published on host ports. To inspect a database, use its container, for example `docker compose exec auth-db mysql -uroot -p auth_db`. Database initialization scripts run only when the corresponding MySQL data directory is first created. Named volumes persist across ordinary container restarts; `docker compose down -v` deletes project data and should not be used for routine shutdown.

Use `docker compose down` to stop the stack while retaining its volumes. The service health endpoints are `/health` on ports 8001–8004 inside the Compose network; the browser-facing entry point is the Gateway.

## Demo accounts and troubleshooting

Auth demo users are owned and seeded by TV1. Use credentials supplied by the team; do not add passwords or tokens to this repository. Optional Admin seed identity settings are listed in `.env.example`. The Court seed venue owner ID currently does not match the demo Owner identity; this unresolved mapping is recorded in [the integration issue report](docs/integration/TV2_COURT_INTEGRATION_ISSUES.md), so a demo Owner may correctly see no seeded venues until TV1/TV2 agree on the mapping.

If a service is unhealthy, inspect `docker compose ps` and then its logs with `docker compose logs <service>`. If MySQL reports healthy but a service cannot connect, confirm the configured database name and that it uses the Compose database service name rather than `localhost`. SQL initialization scripts are not re-applied to an existing volume; schema changes to existing data need a separately reviewed upgrade procedure.

## Tests

Each Python service has its own test suite under `services/<service>/tests`. Run the suite from its service directory after installing that service's `requirements.txt`, for example `python -m pytest tests -q`. The frontend JavaScript files can be syntax-checked with `node --check <path-to-script>`. Unit and mocked tests do not replace live Gateway or browser testing.
