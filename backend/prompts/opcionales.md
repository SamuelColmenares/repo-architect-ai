# Capacidades opcionales

El usuario puede conservar o desmarcar estas capacidades antes de crear el repositorio:

- `docker`: Contenedorización mediante `Dockerfile` y `docker-compose.yml`.
- `ci_cd`: Pipeline base en GitHub Actions mediante `.github/workflows/ci.yml`.
- `linter_formatter`: Configuración de linter y formateador según la pila; Ruff para Python, ESLint y Prettier para TypeScript, React o Angular, y Checkstyle para Java.
- `testing`: Carpeta y configuración base de pruebas automatizadas con Pytest, Vitest, Jest o JUnit según la pila.
- `openapi`: Especificación base OpenAPI/Swagger para servicios backend.
