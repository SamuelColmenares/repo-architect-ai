# Reglas obligatorias de arquitectura

Estas reglas se aplican a toda propuesta de scaffolding. Las propuestas no deben incluir lógica de negocio.

## Tecnologías aprobadas

La lista es cerrada:

1. Python/FastAPI.
2. Node/TypeScript.
3. Java/Spring Boot.
4. React/Vite/HeroUI v3/Tailwind v4.
5. Angular con SSR, usando arquitectura moderna con standalone components, signals, control de flujo nativo y configuración SSR.

Ante cualquier tecnología solicitada que no pertenezca a la lista, se debe responder exactamente `tecnologias no aprobadas reglas de la compañia` y no se debe proponer una estructura.

## Convenciones obligatorias de nombramiento

* Los repositorios, las carpetas raíz de servicios y las rutas usan `kebab-case`.
* Python/FastAPI: módulos, paquetes y funciones en `snake_case`; clases en `PascalCase`; constantes en `UPPER_SNAKE_CASE`.
* Node/TypeScript: carpetas y archivos en `kebab-case`; clases e interfaces en `PascalCase`; funciones y variables en `camelCase`.
* Java/Spring Boot: paquetes en minúsculas invertidas, por ejemplo `com.empresa.dominio`; clases en `PascalCase`; métodos y variables en `camelCase`; estructura estándar `src/main/java` y `src/main/resources`.
* React/Vite/HeroUI v3/Tailwind v4: componentes y vistas en `PascalCase.tsx`; hooks en `useNombre.ts`; utilidades en `camelCase.ts`.
* Angular con SSR: archivos en `kebab-case` con sufijos de rol como `*.component.ts`, `*.service.ts` y `*.routes.ts`; clases en `PascalCase`; soporte explícito de `server.ts`.

## Archivos obligatorios

Todo repositorio debe incluir:

* `README.md`.
* `.gitignore`.
* `.env.example`.
* `catalog-info.yaml` en la raíz, siguiendo el formato oficial de Backstage Software Catalog (`apiVersion: backstage.io/v1alpha1`).
* `mkdocs.yml` y `docs/index.md` base para habilitar TechDocs en Backstage.

## Reglas del Backstage Software Catalog

* Toda entidad debe declarar `apiVersion: backstage.io/v1alpha1` y un `metadata.name` único en `kebab-case` de máximo 63 caracteres.
* Los campos `owner`, `lifecycle`, `system` y `description` son estrictamente requeridos y deben ser entregados de forma explícita por el usuario. Está prohibido asumir, deducir o inventar cualquiera de estos valores.
* Los únicos valores aprobados para `lifecycle` son exactamente tres: `developing`, `test` y `production`. Cualquier otro valor queda rechazado.
* La entidad principal `kind: Component` debe incluir `metadata.description`, `metadata.tags`, anotaciones `github.com/project-slug` y `backstage.io/techdocs-ref: dir:.`, y en `spec` los campos obligatorios `type` (`service`, `website` o `library`), `lifecycle` (`developing`, `test` o `production`), `owner` (referencia de grupo como `group:default/<equipo>`) y `system`.
* Si la topología elegida es `monorepo`, la raíz debe declarar una entidad `kind: System` y `kind: Location` apuntando a los subcomponentes, y cada servicio o aplicación debe tener su propio `catalog-info.yaml`.
* Si la capacidad opcional `openapi` permanece activa, el catálogo debe incluir una entidad `kind: API` referenciando la especificación OpenAPI y enlazada desde `spec.providesApis` del componente.

## Topología obligatoria

La propuesta debe declarar explícitamente si usa `monorepo` o `multirepo`, justificar la decisión con criterios técnicos y explicar la separación por capas o por dominios.