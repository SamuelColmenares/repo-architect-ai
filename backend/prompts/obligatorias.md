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

- Los repositorios, las carpetas raíz de servicios y las rutas usan `kebab-case`.
- Python/FastAPI: módulos, paquetes y funciones en `snake_case`; clases en `PascalCase`; constantes en `UPPER_SNAKE_CASE`.
- Node/TypeScript: carpetas y archivos en `kebab-case`; clases e interfaces en `PascalCase`; funciones y variables en `camelCase`.
- Java/Spring Boot: paquetes en minúsculas invertidas, por ejemplo `com.empresa.dominio`; clases en `PascalCase`; métodos y variables en `camelCase`; estructura estándar `src/main/java` y `src/main/resources`.
- React/Vite/HeroUI v3/Tailwind v4: componentes y vistas en `PascalCase.tsx`; hooks en `useNombre.ts`; utilidades en `camelCase.ts`.
- Angular con SSR: archivos en `kebab-case` con sufijos de rol como `*.component.ts`, `*.service.ts` y `*.routes.ts`; clases en `PascalCase`; soporte explícito de `server.ts`.

## Archivos obligatorios

Todo repositorio debe incluir:

- `README.md`.
- `.gitignore`.
- `.env.example`.
- Manifiesto YAML de Service Catalog para Shopify.

## Topología obligatoria

La propuesta debe declarar explícitamente si usa `monorepo` o `multirepo`, justificar la decisión con criterios técnicos y explicar la separación por capas o por dominios.
