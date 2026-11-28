# ClientSphere — Enterprise CRM & Sales Intelligence Platform

Multi-tenant Enterprise CRM, Sales Pipeline Kanban, Lead Scoring, and Workflow Automation platform built with Next.js, Node.js/Express, Python/FastAPI, PostgreSQL 16, Redis 7, and Docker Compose.

## Architecture & Tech Stack
- **Frontend (`apps/web`):** Next.js 15 App Router, React 19, TypeScript
- **Core API (`apps/api`):** Node.js 22, Express, PostgreSQL (`pg`), optimistic locking (`version`), audit logging
- **Sales Intelligence (`services/intelligence`):** Python 3.12, FastAPI, Pydantic v2, `psycopg` pool, high-speed CSV lead deduplication & scoring
- **Automation Worker (`apps/worker`):** Node.js, Redis (`ioredis`)
- **Infrastructure:** PostgreSQL 16 (`pg_trgm`), Redis 7, Mailpit SMTP sandbox

## Quick Start (Docker Compose)

    cp .env.example .env
    docker compose up --build -d

## Local Endpoints
| Service | URL |
| --- | --- |
| ClientSphere Web UI | http://localhost:3000 |
| Express Core API | http://localhost:4000/health/ready |
| FastAPI Intelligence Docs | http://localhost:8000/docs |
| Mailpit Email Sandbox | http://localhost:8025 |
