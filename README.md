<div align="center">

<img src="apps/web/public/logo.svg" alt="Claustrum Logo" width="88" height="88" />

# Claustrum

**Plataforma académica integral y de código abierto para estudiantes del Instituto Tecnológico de Costa Rica.**

Diseñada para simplificar la planificación de horarios, el seguimiento de la malla curricular, la consulta de profesores y el acceso colaborativo a evaluaciones pasadas mediante una interfaz de alto rendimiento.

[![Turborepo](https://img.shields.io/badge/Monorepo-Turborepo-ef4444?style=flat-square&logo=turborepo)](https://turbo.build/)
[![React](https://img.shields.io/badge/React-19-61dafb?style=flat-square&logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-7.0-3178c6?style=flat-square&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Vite](https://img.shields.io/badge/Vite-8-646cff?style=flat-square&logo=vite)](https://vite.dev/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-v4-38bdf8?style=flat-square&logo=tailwindcss)](https://tailwindcss.com/)
[![Cloudflare Workers](https://img.shields.io/badge/API-Cloudflare_Workers-f38020?style=flat-square&logo=cloudflare)](https://workers.cloudflare.com/)
[![Supabase](https://img.shields.io/badge/Database-Supabase-3ecf8e?style=flat-square&logo=supabase)](https://supabase.com/)
[![pnpm](https://img.shields.io/badge/pnpm-v12-f69220?style=flat-square&logo=pnpm)](https://pnpm.io/)

[Características](#características-principales) • [Arquitectura](#arquitectura-del-sistema) • [Estructura](#estructura-del-monorepo) • [Requisitos](#requisitos-previos) • [Inicio rápido](#inicio-rápido) • [Variables de entorno](#variables-de-entorno) • [Scripts](#scripts-disponibles) • [Documentación](#documentación)

</div>

> [!NOTE]
> Claustrum es una iniciativa comunitaria e independiente desarrollada por y para estudiantes. No está respaldada, afiliada ni representa de forma oficial al Instituto Tecnológico de Costa Rica.

---

## Características principales

- **Malla curricular interactiva**: Navegación visual del plan de estudios con trazado dinámico de requisitos, correquisitos, equivalencias y seguimiento de cursos aprobados o en curso.
- **Planificador inteligente de horarios**: Exploración de oferta académica oficial por periodo y campus, detección automática de colisiones horarias y guardado de combinaciones de matrícula.
- **Directorio de profesores y reseñas**: Métricas comunitarias (calidad, dificultad, claridad y asistencia) con filtros por curso, moderación de contenido y prevención anti-spam.
- **Banco de evaluaciones en PDF**: Consulta y carga comunitaria de exámenes y pruebas anteriores mediante almacenamiento seguro en Cloudflare R2, visor integrado y flujo de moderación.
- **Autenticación flexible y robusta**: Gestión de identidad impulsada por Better Auth con soporte para correo institucional, enlaces mágicos (magic links), Google OAuth, doble factor (2FA) y recuperación de contraseñas.
- **Experiencia de usuario refinada**: Construida con componentes accesibles sobre shadcn/ui y Base UI, temas claro/oscuro con detección del sistema y transiciones fluidas.

---

## Arquitectura del sistema

El proyecto opera como un monorepo administrado por Turborepo, integrando servicios serverless de alto rendimiento y una base de datos relacional con seguridad a nivel de filas (RLS).

```mermaid
flowchart TD
    subgraph Cliente["Frontend (Cloudflare Pages)"]
        UI["React 19 + TanStack Router + Tailwind v4"]
        Docs["Fumadocs Engine (/docs)"]
    end

    subgraph Backend["API & Edge (Cloudflare Workers)"]
        API["Hono API Worker (/v1)"]
        Auth["Better Auth Handler"]
        Storage["Cloudflare R2 (PDFs de evaluaciones)"]
    end

    subgraph BaseDeDatos["Persistencia (Supabase PostgreSQL)"]
        Catalog["Catálogo Académico & Oferta Semestral"]
        UserData["Perfiles, Horarios & Progreso"]
        Community["Reseñas, Evaluaciones & Moderación"]
        RLS["Row Level Security (RLS)"]
    end

    subgraph SyncEngine["Pipeline TEC (Python + uv)"]
        Scraper["Extracción de Oferta & Mallas TEC"]
        SeedGen["Generador de Seeds SQL & Manifests"]
    end

    UI -->|Consultas y Mutaciones| API
    UI -->|Sesiones & Auth| Auth
    API -->|Consultas Seguras con RLS| BaseDeDatos
    API -->|Carga / Descarga de PDFs| Storage
    SyncEngine -->|Sincronización Periódica| Catalog
```

---

## Estructura del monorepo

```
horarios/
├── apps/
│   ├── web/               # SPA React 19, TanStack Router/Query, Fumadocs y Tailwind v4
│   └── api/               # Cloudflare Worker con Effect TS (HttpApi), Alchemy y Better Auth
├── data/
│   ├── migrations/        # Migraciones SQL versionadas
│   ├── seeds/             # Seeds deterministas para catálogo y datos iniciales
│   └── itcr/              # CLI en Python (uv) para extracción y sincronización académica
├── scripts/               # Utilidades TypeScript para migraciones, seeds y Drizzle Studio
├── compose.yaml           # Contenedor PostgreSQL 17 local
├── alchemy.run.ts         # Infraestructura como Código (IaC) en TypeScript con Alchemy
├── turbo.json             # Configuración de pipeline de Turborepo
└── package.json           # Dependencias raíz del workspace (pnpm)
```

---

## Requisitos previos

Asegúrate de contar con las siguientes herramientas en tu entorno local:

- **Node.js**: `v24.0.0` o superior (Active LTS)
- **pnpm**: `v12.0.0` o superior (gestor de paquetes obligatorio)
- **Docker**: Para ejecutar PostgreSQL localmente (`docker compose`)
- **Python** (Opcional): `3.14+` y [`uv`](https://docs.astral.sh/uv/) únicamente si requieres ejecutar el pipeline de datos en `data/itcr`

---

## Inicio rápido

### 1. Clonar el repositorio e instalar dependencias

```bash
git clone https://github.com/mau671/horarios.git
cd horarios
pnpm install
```

### 2. Configurar variables de entorno

Copia las plantillas correspondientes para desarrollo local y producción:

```bash
# Variables locales (base de datos local, Better Auth, Turnstile)
cp .env.dev.example .env.dev

# Variables locales del API worker
cp apps/api/.dev.vars.example apps/api/.dev.vars

# Variables de producción (para migraciones y seeds remotos con --prod)
cp .env.prod.example .env.prod
```

### 3. Iniciar la base de datos local

Inicia el contenedor local de PostgreSQL y aplica las migraciones y seeds:

```bash
pnpm run db:start
pnpm run db:migrate
pnpm run db:seed
```

> [!NOTE]
> `pnpm run db:seed` aplica por defecto los resúmenes de IA de `data/seeds/review_summaries`. Las reseñas y evaluaciones se importan exclusivamente por API (`POST /api/v1/reviews` y `POST /api/v1/evaluations`). Usa `pnpm run db:seed -- --dir <path>` para otro directorio y añade `-- --dry-run` para previsualizar sin escribir.

> [!IMPORTANT]
> **Nunca ejecutes comandos destructivos** en la base de datos. Utiliza siempre `pnpm run db:migrate` para aplicar cambios de esquema pendientes de forma transaccional sin perder datos. Para explorar la base de datos visualmente, ejecuta `pnpm run db:studio`.

### 4. Iniciar el entorno de desarrollo

Ejecuta toda la infraestructura (Workers, simuladores R2 y Vite HMR) con Alchemy:

```bash
pnpm run dev
```

---

## Variables de entorno

### Frontend (`apps/web/.env.local`)

| Variable                        | Descripción                                                             |
| ------------------------------- | ----------------------------------------------------------------------- |
| `VITE_SUPABASE_URL`             | URL base de Supabase (`http://127.0.0.1:54321` en local).               |
| `VITE_SUPABASE_PUBLISHABLE_KEY` | Clave pública de Supabase para operaciones en el cliente.               |
| `VITE_API_BASE_URL`             | Endpoint base del Cloudflare Worker (`http://localhost:8787` en local). |
| `VITE_TURNSTILE_SITE_KEY`       | Clave pública de Cloudflare Turnstile para protección contra bots.      |

### Backend API (`apps/api/.dev.vars`)

| Variable               | Descripción                                                                         |
| ---------------------- | ----------------------------------------------------------------------------------- |
| `SUPABASE_URL`         | URL de la instancia de Supabase.                                                    |
| `SUPABASE_SECRET_KEY`  | Clave de servicio para consultas administrativas y moderación.                      |
| `DATABASE_URL`         | Cadena de conexión directa de PostgreSQL para Better Auth.                          |
| `BETTER_AUTH_SECRET`   | Secreto criptográfico para firma de tokens de sesión.                               |
| `BETTER_AUTH_URL`      | URL base pública de autenticación (`http://localhost:8787`).                        |
| `TURNSTILE_SECRET_KEY` | Clave privada de validación de tokens de Cloudflare Turnstile.                      |
| `RESEND_API_KEY`       | Clave de Resend para envío de correos transaccionales (magic links y verificación). |
| `CORS_ORIGINS`         | Orígenes permitidos separados por coma (ej. `http://localhost:3000`).               |

---

## Scripts disponibles

Los comandos se ejecutan desde la raíz del proyecto usando `pnpm`:

### Desarrollo y compilación

| Comando            | Descripción                                                                  |
| ------------------ | ---------------------------------------------------------------------------- |
| `pnpm run dev`     | Inicia todos los servicios del monorepo (`web` y `api`) con Turbo.           |
| `pnpm run dev:web` | Inicia el frontend de Vite en `http://localhost:3000`.                       |
| `pnpm run dev:api` | Inicia el servidor local de Wrangler para el API Worker.                     |
| `pnpm run build`   | Compila la documentación con Fumadocs, valida TypeScript y empaqueta la app. |

### Calidad de código y formato

| Comando              | Descripción                                                    |
| -------------------- | -------------------------------------------------------------- |
| `pnpm run lint`      | Ejecuta el análisis estático en todo el monorepo con `oxlint`. |
| `pnpm run lint:fix`  | Aplica correcciones automáticas de linting.                    |
| `pnpm run fmt`       | Aplica formateo de código con `oxfmt`.                         |
| `pnpm run fmt:check` | Verifica que el código cumpla con el estándar de formato.      |

### Base de datos (Supabase)

| Comando                         | Descripción                                                      |
| ------------------------------- | ---------------------------------------------------------------- |
| `pnpm run supabase:start`       | Levanta los contenedores locales de Supabase vía Docker.         |
| `pnpm run supabase:stop`        | Detiene los contenedores locales de Supabase.                    |
| `pnpm run supabase:status`      | Muestra el estado y puertos de los servicios locales.            |
| `pnpm run supabase:migrate-dev` | Aplica las migraciones SQL pendientes al entorno local.          |
| `pnpm run supabase:seed`        | Carga los datos base del catálogo académico y planes de estudio. |
| `pnpm run supabase:setup`       | Configura el entorno local completo (start + migrate + seed).    |

---

## Documentación

El proyecto cuenta con documentación técnica exhaustiva impulsada por **Fumadocs**, accesible directamente en la ruta `/docs` al ejecutar la aplicación o explorando los archivos en `apps/web/content/docs/`:

- [Esquema de base de datos](apps/web/content/docs/database/schema-overview.mdx): Diagrama entidad-relación, dominios y principios de modelado.
- [Migraciones y políticas RLS](apps/web/content/docs/database/migrations-rls.mdx): Mecanismos de seguridad y permisos por rol.
- [Pipeline de extracción TEC](apps/web/content/docs/tec-data/pipeline.mdx): Funcionamiento de `itcr`, publicación por API y sincronización periódica.
- [Despliegue y operaciones](apps/web/content/docs/deployment-env.mdx): Flujos de CI/CD en GitHub Actions y publicación en Cloudflare.
