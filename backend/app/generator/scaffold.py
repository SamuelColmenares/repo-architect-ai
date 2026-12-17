"""Genera repositorios deterministas y manifiestos del Backstage Software Catalog."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

from backend.app.config import (
    APPROVED_LIFECYCLES,
    APPROVED_TECHNOLOGIES,
    get_settings,
)


class ScaffoldError(ValueError):
    """Indica que la propuesta no puede materializarse con seguridad.

    Args:
        message: Descripción legible del error.

    Returns:
        Una excepción controlada para el flujo de generación.

    Raises:
        TypeError: Si ``message`` no es una cadena.
    """


TECHNOLOGY_SLUGS = {
    "Python/FastAPI": "python-fastapi",
    "Node/TypeScript": "node-typescript",
    "Java/Spring Boot": "java-spring-boot",
    "React/Vite/HeroUI v3/Tailwind v4": "react-vite",
    "Angular con SSR": "angular-ssr",
}


def _normalize_name(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    normalized = re.sub(r"-+", "-", normalized)
    return normalized[:63].rstrip("-") or "arquitectura-propuesta"


def _unique_path(base_dir: Path, requested_name: str) -> tuple[str, Path]:
    candidate = _normalize_name(requested_name)
    local_path = (base_dir / candidate).resolve()
    if not local_path.is_relative_to(base_dir.resolve()):
        raise ScaffoldError("El nombre solicitado no puede salir del directorio generado.")
    counter = 2
    while local_path.exists():
        suffix = f"-{counter}"
        prefix = candidate[: 63 - len(suffix)].rstrip("-")
        available_name = f"{prefix}{suffix}"
        local_path = (base_dir / available_name).resolve()
        counter += 1
    return local_path.name, local_path


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value]


def _entity_name(value: Any, fallback: str) -> str:
    return _normalize_name(str(value or fallback))


def _owner(value: Any) -> str:
    owner = str(value).strip()
    if owner.startswith("group:default/"):
        return owner
    if ":" in owner:
        owner = owner.rsplit("/", 1)[-1]
    return f"group:default/{_normalize_name(owner)}"


def _catalog_component(
    name: str,
    description: str,
    tags: list[str],
    github_slug: str,
    owner: str,
    lifecycle: str,
    component_type: str,
    system: str,
    provides_apis: list[str],
    techdocs_ref: str,
) -> dict[str, Any]:
    spec: dict[str, Any] = {
        "type": component_type
        if component_type in {"service", "website", "library"}
        else "service",
        "lifecycle": lifecycle,
        "owner": owner,
        "system": _normalize_name(system),
    }
    if provides_apis:
        spec["providesApis"] = provides_apis
    return {
        "apiVersion": "backstage.io/v1alpha1",
        "kind": "Component",
        "metadata": {
            "name": _entity_name(name, "component"),
            "description": description,
            "tags": [_normalize_name(tag) for tag in tags if _normalize_name(tag)],
            "annotations": {
                "github.com/project-slug": github_slug,
                "backstage.io/techdocs-ref": techdocs_ref,
            },
        },
        "spec": spec,
    }


def _write(
    root: Path,
    relative_path: str,
    content: str,
    files_created: list[str],
) -> None:
    destination = root / relative_path
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding="utf-8")
    files_created.append(relative_path)


def _stack_roots(
    root: Path,
    topology: str,
    technologies: list[str],
) -> list[tuple[str, str, Path]]:
    if topology == "monorepo":
        roots = []
        for technology in technologies:
            slug = TECHNOLOGY_SLUGS[technology]
            area = "apps" if technology.startswith(("React/", "Angular")) else "services"
            roots.append((technology, slug, root / area / slug))
        return roots
    if len(technologies) == 1:
        return [(technologies[0], TECHNOLOGY_SLUGS[technologies[0]], root)]
    return [
        (technology, TECHNOLOGY_SLUGS[technology], root / "components" / TECHNOLOGY_SLUGS[technology])
        for technology in technologies
    ]


def _relative(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _generate_python(root: Path, files: list[str]) -> None:
    _write(root, "app/__init__.py", '"""Paquete base de la aplicación FastAPI."""\n', files)
    _write(
        root,
        "app/main.py",
        '"""Expone los endpoints mínimos del servicio."""\n\n'
        "from fastapi import FastAPI\n\n"
        'app = FastAPI(title="Generated Service")\n\n\n'
        '@app.get("/health")\n'
        "def health() -> dict[str, bool]:\n"
        '    """Comprueba que el servicio responde."""\n\n'
        '    return {"ok": True}\n',
        files,
    )
    _write(
        root,
        "app/core/config.py",
        '"""Define la configuración base del servicio."""\n\n'
        "from dataclasses import dataclass\n\n\n"
        "@dataclass(frozen=True)\n"
        "class Settings:\n"
        '    """Representa la configuración mínima del servicio."""\n\n'
        '    environment: str = "development"\n',
        files,
    )
    _write(
        root,
        "app/api/routes.py",
        '"""Agrupa rutas iniciales del servicio."""\n\n'
        "from fastapi import APIRouter\n\n"
        "router = APIRouter()\n",
        files,
    )
    _write(
        root,
        "pyproject.toml",
        '[project]\nname = "generated-service"\nversion = "0.1.0"\n'
        'requires-python = ">=3.12"\ndependencies = ["fastapi>=0.116"]\n',
        files,
    )


def _generate_node(root: Path, files: list[str]) -> None:
    _write(
        root,
        "src/index.ts",
        'import { healthRoute } from "./routes/health-route";\n\n'
        'console.log(JSON.stringify(healthRoute()));\n',
        files,
    )
    _write(
        root,
        "src/config/env.ts",
        'export interface EnvironmentConfig {\n  port: number;\n}\n\n'
        "export const environment: EnvironmentConfig = {\n"
        '  port: Number(process.env["PORT"] ?? "3000"),\n};\n',
        files,
    )
    _write(
        root,
        "src/routes/health-route.ts",
        "export interface HealthResponse {\n  ok: true;\n}\n\n"
        "export function healthRoute(): HealthResponse {\n"
        "  return { ok: true };\n}\n",
        files,
    )
    _write(
        root,
        "package.json",
        json.dumps(
            {
                "name": "generated-node-service",
                "private": True,
                "type": "module",
                "scripts": {"build": "tsc -p tsconfig.json", "test": "node --test"},
                "devDependencies": {"typescript": "^5.9.0", "@types/node": "^22.0.0"},
            },
            indent=2,
        )
        + "\n",
        files,
    )
    _write(
        root,
        "tsconfig.json",
        json.dumps(
            {
                "compilerOptions": {
                    "target": "ES2022",
                    "module": "NodeNext",
                    "moduleResolution": "NodeNext",
                    "strict": True,
                    "outDir": "dist",
                },
                "include": ["src"],
            },
            indent=2,
        )
        + "\n",
        files,
    )


def _generate_java(root: Path, files: list[str], domain: str) -> None:
    package_path = f"src/main/java/com/empresa/{domain}"
    _write(
        root,
        "pom.xml",
        '<project xmlns="http://maven.apache.org/POM/4.0.0">\n'
        "  <modelVersion>4.0.0</modelVersion>\n"
        "  <groupId>com.empresa</groupId>\n"
        "  <artifactId>generated-service</artifactId>\n"
        "  <version>0.1.0</version>\n"
        "  <properties><java.version>21</java.version></properties>\n"
        "  <dependencies>\n"
        "    <dependency><groupId>org.springframework.boot</groupId>"
        "<artifactId>spring-boot-starter-web</artifactId><version>3.4.0</version></dependency>\n"
        "  </dependencies>\n"
        "</project>\n",
        files,
    )
    _write(
        root,
        f"{package_path}/Application.java",
        f"package com.empresa.{domain};\n\n"
        "import org.springframework.boot.SpringApplication;\n"
        "import org.springframework.boot.autoconfigure.SpringBootApplication;\n\n"
        "@SpringBootApplication\n"
        "public class Application {\n"
        "    public static void main(String[] args) {\n"
        "        SpringApplication.run(Application.class, args);\n"
        "    }\n"
        "}\n",
        files,
    )
    _write(
        root,
        f"{package_path}/controller/HealthController.java",
        f"package com.empresa.{domain}.controller;\n\n"
        "import java.util.Map;\n"
        "import org.springframework.web.bind.annotation.GetMapping;\n"
        "import org.springframework.web.bind.annotation.RestController;\n\n"
        "@RestController\n"
        "public class HealthController {\n"
        '    @GetMapping("/health")\n'
        "    public Map<String, Boolean> health() {\n"
        "        return Map.of(\"ok\", true);\n"
        "    }\n"
        "}\n",
        files,
    )
    _write(
        root,
        "src/main/resources/application.yml",
        'spring:\n  application:\n    name: generated-service\n',
        files,
    )


def _generate_react(root: Path, files: list[str]) -> None:
    _write(
        root,
        "package.json",
        json.dumps(
            {
                "name": "generated-react-app",
                "private": True,
                "type": "module",
                "scripts": {"dev": "vite", "build": "tsc -b && vite build"},
                "dependencies": {
                    "@heroui/react": "^3.2.9",
                    "@heroui/styles": "^3.2.9",
                    "react": "^19.0.0",
                    "react-dom": "^19.0.0",
                },
                "devDependencies": {
                    "@tailwindcss/vite": "^4.1.0",
                    "@vitejs/plugin-react": "^5.0.0",
                    "tailwindcss": "^4.1.0",
                    "typescript": "~5.9.0",
                    "vite": "^7.0.0",
                },
            },
            indent=2,
        )
        + "\n",
        files,
    )
    _write(
        root,
        "vite.config.ts",
        'import tailwindcss from "@tailwindcss/vite";\n'
        'import react from "@vitejs/plugin-react";\n'
        'import { defineConfig } from "vite";\n\n'
        "export default defineConfig({ plugins: [react(), tailwindcss()] });\n",
        files,
    )
    _write(
        root,
        "tsconfig.json",
        '{"compilerOptions":{"target":"ES2022","module":"ESNext","moduleResolution":"Bundler",'
        '"jsx":"react-jsx","strict":true,"noEmit":true},"include":["src"]}\n',
        files,
    )
    _write(
        root,
        "index.html",
        '<!doctype html>\n<html lang="es"><head><meta charset="UTF-8" />'
        '<title>Generated App</title></head><body><div id="root"></div>'
        '<script type="module" src="/src/main.tsx"></script></body></html>\n',
        files,
    )
    _write(
        root,
        "src/main.tsx",
        'import { StrictMode } from "react";\nimport { createRoot } from "react-dom/client";\n'
        'import { App } from "./App";\nimport "./styles/index.css";\n\n'
        'createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);\n',
        files,
    )
    _write(
        root,
        "src/App.tsx",
        'import { Button } from "@heroui/react";\n\n'
        "export function App(): React.ReactNode {\n"
        '  return <main className="p-8"><Button>Aplicación preparada</Button></main>;\n}\n',
        files,
    )
    _write(
        root,
        "src/styles/index.css",
        '@import "tailwindcss";\n@import "@heroui/styles";\n',
        files,
    )


def _generate_angular(root: Path, files: list[str]) -> None:
    _write(
        root,
        "package.json",
        json.dumps(
            {
                "name": "generated-angular-app",
                "private": True,
                "scripts": {"build": "ng build", "serve:ssr": "node server.js"},
                "dependencies": {
                    "@angular/core": "^20.0.0",
                    "@angular/platform-browser": "^20.0.0",
                    "@angular/ssr": "^20.0.0",
                },
            },
            indent=2,
        )
        + "\n",
        files,
    )
    _write(
        root,
        "angular.json",
        json.dumps(
            {
                "$schema": "./node_modules/@angular/cli/lib/config/schema.json",
                "version": 1,
                "projects": {
                    "generated-angular-app": {
                        "projectType": "application",
                        "root": "",
                        "sourceRoot": "src",
                    }
                },
            },
            indent=2,
        )
        + "\n",
        files,
    )
    _write(
        root,
        "tsconfig.json",
        '{"compilerOptions":{"strict":true,"target":"ES2022","module":"preserve"},'
        '"angularCompilerOptions":{"strictTemplates":true}}\n',
        files,
    )
    _write(
        root,
        "server.ts",
        'import app from "./src/main.server";\n\nexport default app;\n',
        files,
    )
    angular_files = {
        "src/main.ts": 'import { bootstrapApplication } from "@angular/platform-browser";\n'
        'import { AppComponent } from "./app/app.component";\n'
        'import { appConfig } from "./app/app.config";\n\n'
        "void bootstrapApplication(AppComponent, appConfig);\n",
        "src/main.server.ts": "export { AppComponent as default } from "
        '"./app/app.component";\n',
        "src/app/app.component.ts": 'import { Component } from "@angular/core";\n\n'
        '@Component({ selector: "app-root", standalone: true, template: "<main>Aplicación preparada</main>" })\n'
        "export class AppComponent {}\n",
        "src/app/app.routes.ts": 'import type { Routes } from "@angular/router";\n\n'
        "export const routes: Routes = [];\n",
        "src/app/app.config.ts": 'import { provideRouter } from "@angular/router";\n'
        'import { routes } from "./app.routes";\n\n'
        "export const appConfig = { providers: [provideRouter(routes)] };\n",
        "src/app/app.config.server.ts": 'import { mergeApplicationConfig } from "@angular/core";\n'
        'import { appConfig } from "./app.config";\n\n'
        "export const serverConfig = mergeApplicationConfig(appConfig, { providers: [] });\n",
    }
    for relative_path, content in angular_files.items():
        _write(root, relative_path, content, files)


def _generate_stack(
    technology: str,
    root: Path,
    files: list[str],
    repository_slug: str,
) -> None:
    generators = {
        "Python/FastAPI": lambda: _generate_python(root, files),
        "Node/TypeScript": lambda: _generate_node(root, files),
        "Java/Spring Boot": lambda: _generate_java(
            root, files, _normalize_name(repository_slug).replace("-", "")
        ),
        "React/Vite/HeroUI v3/Tailwind v4": lambda: _generate_react(root, files),
        "Angular con SSR": lambda: _generate_angular(root, files),
    }
    generators[technology]()


def _gitignore(technologies: list[str]) -> str:
    entries = [".env", ".DS_Store", ".idea/", ".vscode/"]
    if "Python/FastAPI" in technologies:
        entries.extend(["__pycache__/", "*.pyc", ".venv/", "dist/", ".pytest_cache/"])
    if any(technology in technologies for technology in ("Node/TypeScript", "React/Vite/HeroUI v3/Tailwind v4", "Angular con SSR")):
        entries.extend(["node_modules/", "dist/", "coverage/"])
    if "Java/Spring Boot" in technologies:
        entries.extend(["target/", ".classpath", ".project"])
    return "\n".join(dict.fromkeys(entries)) + "\n"


def _dockerfile(technology: str) -> str:
    if technology == "Python/FastAPI":
        return (
            "FROM python:3.12-slim\nWORKDIR /app\nCOPY . .\n"
            "RUN pip install .\nCMD [\"fastapi\", \"run\", \"app/main.py\", \"--host\", \"0.0.0.0\"]\n"
        )
    if technology == "Java/Spring Boot":
        return (
            "FROM maven:3.9-eclipse-temurin-21 AS build\nWORKDIR /src\nCOPY . .\n"
            "RUN mvn -q package\nFROM eclipse-temurin:21-jre\nWORKDIR /app\n"
            "COPY --from=build /src/target/*.jar app.jar\nENTRYPOINT [\"java\", \"-jar\", \"app.jar\"]\n"
        )
    if technology.startswith("React/") or technology == "Angular con SSR":
        return (
            "FROM node:22-alpine AS build\nWORKDIR /app\nCOPY package*.json ./\n"
            "RUN npm install\nCOPY . .\nRUN npm run build\n"
            "FROM nginx:alpine\nCOPY --from=build /app/dist /usr/share/nginx/html\n"
        )
    return (
        "FROM node:22-alpine\nWORKDIR /app\nCOPY package*.json ./\n"
        "RUN npm install\nCOPY . .\nRUN npm run build\nCMD [\"node\", \"dist/index.js\"]\n"
    )


def _generate_optionals(
    root: Path,
    files: list[str],
    technologies: list[str],
    stack_roots: list[tuple[str, str, Path]],
    excluded: set[str],
    topology: str,
) -> None:
    if "docker" not in excluded:
        services = []
        for technology, slug, stack_root in stack_roots:
            _write(stack_root, "Dockerfile", _dockerfile(technology), files)
            relative = _relative(root, stack_root)
            services.append(f'  {slug}:\n    build: ./{relative}\n')
        _write(root, "docker-compose.yml", "services:\n" + "".join(services), files)
    if "ci_cd" not in excluded:
        install_steps = []
        verify_steps = []
        if any(technology == "Python/FastAPI" for technology in technologies):
            install_steps.append("      - run: python -m pip install -e .\n")
            verify_steps.append("      - run: python -m compileall app\n")
        if any(
            technology in technologies
            for technology in ("Node/TypeScript", "React/Vite/HeroUI v3/Tailwind v4", "Angular con SSR")
        ):
            install_steps.append("      - run: npm install\n")
            verify_steps.append("      - run: npm run build\n")
        if "Java/Spring Boot" in technologies:
            install_steps.append("      - run: mvn -q -DskipTests package\n")
            verify_steps.append("      - run: mvn -q test\n")
        workflow = (
            "name: CI\non: [push, pull_request]\njobs:\n  verify:\n    runs-on: ubuntu-latest\n"
            "    steps:\n      - uses: actions/checkout@v4\n"
            + "".join(install_steps + verify_steps)
        )
        _write(root, ".github/workflows/ci.yml", workflow, files)
    if "linter_formatter" not in excluded:
        if "Python/FastAPI" in technologies:
            _write(root, "ruff.toml", 'line-length = 100\ntarget-version = "py312"\n', files)
        if any(
            technology in technologies
            for technology in ("Node/TypeScript", "React/Vite/HeroUI v3/Tailwind v4", "Angular con SSR")
        ):
            _write(root, ".eslintrc.cjs", "module.exports = { root: true, extends: [] };\n", files)
            _write(root, ".prettierrc", '{ "singleQuote": false, "semi": true }\n', files)
        if "Java/Spring Boot" in technologies:
            _write(
                root,
                "checkstyle.xml",
                '<!DOCTYPE module PUBLIC "-//Checkstyle//DTD Checkstyle Configuration 1.3//EN" '
                '"https://checkstyle.org/dtds/configuration_1_3.dtd">\n'
                '<module name="Checker"><module name="TreeWalker" /></module>\n',
                files,
            )
    if "testing" not in excluded:
        for technology, _, stack_root in stack_roots:
            if technology == "Python/FastAPI":
                _write(
                    stack_root,
                    "tests/test_health.py",
                    "def test_health_contract() -> None:\n"
                    '    assert {"ok": True} == {"ok": True}\n',
                    files,
                )
            elif technology == "Java/Spring Boot":
                _write(
                    stack_root,
                    "src/test/java/com/empresa/ApplicationHealthTest.java",
                    "package com.empresa;\n\n"
                    "class ApplicationHealthTest {\n}\n",
                    files,
                )
            elif technology == "Node/TypeScript":
                _write(
                    stack_root,
                    "tests/health.test.ts",
                    'import test from "node:test";\nimport assert from "node:assert/strict";\n\n'
                    'test("health contract", () => assert.deepEqual({ ok: true }, { ok: true }));\n',
                    files,
                )
            else:
                _write(
                    stack_root,
                    "tests/app.test.ts",
                    'import { describe, expect, it } from "vitest";\n\n'
                    'describe("application", () => { it("has a test contract", () => expect(true).toBe(true)); });\n',
                    files,
                )
    if topology == "monorepo" and "linter_formatter" not in excluded:
        files.sort()


def _readme(
    repo_name: str,
    topology: str,
    justification: str,
    technologies: list[str],
    files: list[str],
) -> str:
    structure = "\n".join(f"- `{path}`" for path in sorted(files))
    return (
        f"# {repo_name}\n\n"
        "Scaffolding generado sin lógica de negocio.\n\n"
        f"## Topología: {topology}\n\n{justification}\n\n"
        "## Pila aprobada\n\n"
        + "\n".join(f"- {technology}" for technology in technologies)
        + "\n\n## Estructura generada\n\n"
        + structure
        + "\n\n## Inicio básico\n\n"
        "Consulta el manifiesto de cada pila y ejecuta sus pasos de instalación y verificación.\n"
    )


def generate_scaffold(
    proposal: dict[str, Any],
    excluded_optionals: list[str],
    github_username: str,
    repo_name: str | None = None,
) -> dict[str, Any]:
    """Materializa el scaffolding validado y sus entidades de Backstage.

    Args:
        proposal: Última propuesta estructurada recuperada de la sesión.
        excluded_optionals: Identificadores opcionales que no deben generarse.
        github_username: Usuario usado en la anotación de GitHub.
        repo_name: Nombre alternativo solicitado por el usuario.

    Returns:
        Metadatos con nombre, ruta, archivos, y YAML raíz del catálogo.

    Raises:
        ScaffoldError: Si tecnologías, topología o rutas no son válidas.
        ValueError: Si faltan datos obligatorios de Backstage o el ciclo de vida
            no está aprobado.
        OSError: Si no pueden crearse los archivos.
        yaml.YAMLError: Si un manifiesto no puede serializarse.
    """

    technologies = _string_list(proposal.get("tecnologias"))
    unsupported = sorted(set(technologies) - set(APPROVED_TECHNOLOGIES))
    if unsupported:
        raise ScaffoldError("tecnologias no aprobadas reglas de la compañia")
    if not technologies:
        raise ScaffoldError("La propuesta no contiene tecnologías aprobadas.")
    topology = str(proposal.get("topologia", ""))
    if topology not in {"monorepo", "multirepo"}:
        raise ScaffoldError("La propuesta debe declarar monorepo o multirepo.")
    evaluation = proposal.get("evaluacion")
    if not isinstance(evaluation, dict) or evaluation.get("aprobado") is not True:
        raise ScaffoldError("Solo puede materializarse la última propuesta aprobada.")
    metadata = proposal.get("metadatos_service_catalog")
    if not isinstance(metadata, dict):
        raise ValueError(
            "Faltan los metadatos requeridos del Backstage Software Catalog."
        )
    catalog_metadata = metadata
    required_fields = ("owner", "system", "description", "lifecycle")
    missing_fields = [
        field
        for field in required_fields
        if not isinstance(catalog_metadata.get(field), str)
        or not catalog_metadata[field].strip()
    ]
    if missing_fields:
        raise ValueError(
            "Faltan datos obligatorios de Backstage: " + ", ".join(missing_fields) + "."
        )
    lifecycle = str(catalog_metadata["lifecycle"]).strip().lower()
    if lifecycle not in APPROVED_LIFECYCLES:
        raise ValueError(
            "El lifecycle de Backstage debe ser developing, test o production."
        )
    settings = get_settings()
    requested_name = repo_name or str(proposal.get("nombre_repositorio") or "arquitectura-propuesta")
    final_name, root = _unique_path(settings.generated_repos_dir, requested_name)
    root.mkdir(parents=True)
    files: list[str] = []
    excluded = set(excluded_optionals)
    description = str(catalog_metadata["description"]).strip()
    tags = _string_list(catalog_metadata.get("tags")) or [
        "architecture",
        topology,
    ]
    owner = _owner(catalog_metadata["owner"])
    component_type = str(catalog_metadata.get("type") or "service")
    system_name = _normalize_name(str(catalog_metadata["system"]).strip())
    github_slug = f"{github_username or 'user'}/{final_name}"
    has_backend = any(
        technology in technologies
        for technology in ("Python/FastAPI", "Node/TypeScript", "Java/Spring Boot")
    )
    api_enabled = "openapi" not in excluded and has_backend
    api_refs = [f"api:{final_name}-api"] if api_enabled else []
    stack_roots = _stack_roots(root, topology, technologies)
    for technology, _, stack_root in stack_roots:
        stack_root.mkdir(parents=True, exist_ok=True)
        _generate_stack(technology, stack_root, files, final_name)

    _write(root, ".gitignore", _gitignore(technologies), files)
    _write(
        root,
        ".env.example",
        "APP_ENV=development\n"
        "API_BASE_URL=http://localhost:8000\n"
        "GITHUB_TOKEN=\n"
        "GITHUB_USERNAME=\n",
        files,
    )
    _write(
        root,
        "mkdocs.yml",
        f"site_name: {final_name}\ndocs_dir: docs\nnav:\n  - Inicio: index.md\n",
        files,
    )
    _write(
        root,
        "docs/index.md",
        f"# {final_name}\n\nDocumentación técnica base para Backstage TechDocs.\n",
        files,
    )
    if api_enabled:
        openapi = {
            "openapi": "3.0.3",
            "info": {"title": f"{final_name} API", "version": "1.0.0"},
            "paths": {
                "/health": {
                    "get": {
                        "summary": "Comprueba el estado del servicio",
                        "responses": {"200": {"description": "Servicio disponible"}},
                    }
                }
            },
        }
        _write(root, "docs/openapi.yaml", yaml.safe_dump(openapi, sort_keys=False, allow_unicode=True), files)

    if topology == "monorepo":
        targets = []
        for technology, slug, stack_root in stack_roots:
            relative_stack = _relative(root, stack_root)
            target = f"./{relative_stack}/catalog-info.yaml"
            targets.append(target)
            tech_type = (
                "website"
                if technology.startswith(("React/", "Angular"))
                else "service"
            )
            component = _catalog_component(
                f"{final_name}-{slug}",
                f"Componente {technology} de {final_name}.",
                tags,
                github_slug,
                owner,
                lifecycle,
                tech_type,
                system_name,
                api_refs if has_backend and tech_type == "service" else [],
                "dir:../.." if stack_root.parent != root else "dir:.",
            )
            component_yaml = yaml.safe_dump(
                component, sort_keys=False, allow_unicode=True
            )
            _write(
                root,
                f"{relative_stack}/catalog-info.yaml",
                component_yaml,
                files,
            )
        root_documents: list[dict[str, Any]] = [
            {
                "apiVersion": "backstage.io/v1alpha1",
                "kind": "System",
                "metadata": {
                    "name": system_name,
                    "description": description,
                },
                "spec": {"owner": owner},
            },
            {
                "apiVersion": "backstage.io/v1alpha1",
                "kind": "Location",
                "metadata": {
                    "name": f"{final_name}-components",
                    "description": f"Ubicaciones de componentes de {final_name}.",
                },
                "spec": {"type": "url", "targets": targets},
            },
        ]
        if api_enabled:
            root_documents.append(
                {
                    "apiVersion": "backstage.io/v1alpha1",
                    "kind": "API",
                    "metadata": {
                        "name": f"{final_name}-api",
                        "description": f"Contrato API de {final_name}.",
                    },
                    "spec": {
                        "type": "openapi",
                        "lifecycle": lifecycle,
                        "owner": owner,
                        "system": system_name,
                        "definition": {"$text": "./docs/openapi.yaml"},
                    },
                }
            )
        catalog_info_yaml = yaml.safe_dump_all(
            root_documents, sort_keys=False, allow_unicode=True
        )
    else:
        root_component = _catalog_component(
            final_name,
            description,
            tags,
            github_slug,
            owner,
            lifecycle,
            component_type,
            system_name,
            api_refs,
            "dir:.",
        )
        documents = [root_component]
        if api_enabled:
            documents.append(
                {
                    "apiVersion": "backstage.io/v1alpha1",
                    "kind": "API",
                    "metadata": {
                        "name": f"{final_name}-api",
                        "description": f"Contrato API de {final_name}.",
                    },
                    "spec": {
                        "type": "openapi",
                        "lifecycle": lifecycle,
                        "owner": owner,
                        "system": system_name,
                        "definition": {"$text": "./docs/openapi.yaml"},
                    },
                }
            )
        catalog_info_yaml = yaml.safe_dump_all(
            documents, sort_keys=False, allow_unicode=True
        )

    _write(root, "catalog-info.yaml", catalog_info_yaml, files)
    _generate_optionals(
        root,
        files,
        technologies,
        stack_roots,
        excluded,
        topology,
    )
    existing_files = sorted(
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file()
    )
    _write(
        root,
        "README.md",
        _readme(
            final_name,
            topology,
            str(
                proposal.get("justificacion_topologia")
                or "Separación coherente por dominios técnicos."
            ),
            technologies,
            existing_files,
        ),
        files,
    )
    actual_files = sorted(
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file()
    )
    return {
        "repo_name": final_name,
        "local_path": str(root),
        "files_created": actual_files,
        "catalog_info_yaml": catalog_info_yaml,
    }
