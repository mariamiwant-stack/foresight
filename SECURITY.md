# Security Policy

## Scope

Foresight is a predictive-maintenance service for industrial equipment. It
runs locally or in a controlled deployment and exposes a FastAPI service.

## Secrets

- Configuration lives in `.env` or environment variables.
- `.env` is excluded from git.
- Demo databases, trained models and generated reports are excluded.
- Do not commit real equipment identifiers, customer data or credentials.

## API

- Demo deployments use token-based API auth.
- Do not expose the service without authentication and network controls.
- Restrict CORS and allowed hosts for production deployments.

## Dependencies

Runtime dependencies are listed in `pyproject.toml` and `requirements.txt`.
Optional integrations (OPC UA, MQTT, Modbus, PostgreSQL) are extras.

## Reporting

Open a private GitHub Security Advisory for vulnerabilities in Foresight.
