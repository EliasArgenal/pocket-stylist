# Pocket Stylist

AI stylist agent layered on a digital closet — CSCI 4390 Senior Project.

**Team:** Elias Argenal, Irineo Delgado, Andres Cazares
**Adviser:** Joselito Guardado

## Stack

- **Frontend:** React (Vite)
- **Backend:** Django + Django REST Framework
- **Database:** PostgreSQL
- **Tagging:** rembg (background removal) — classifier/VLM for category/color/pattern is TBD
- **Dev tools:** Claude Code, ChatGPT (for boilerplate/debugging — architecture, reasoning logic, and the gap-analysis algorithm are ours)

## Project layout

```
pocket-stylist/
├── backend/            Django project
│   ├── config/         settings, urls, wsgi/asgi
│   ├── closet/         ClothingItem model, upload + tagging pipeline
│   └── outfits/        Outfit model, matching logic, feedback
├── frontend/           React app (Vite)
│   └── src/pages/      Home, Upload, Outfit screens
└── docker-compose.yml  local Postgres
```

Roughly maps to the team split: **Irineo** → `frontend/`, **Andres** → `backend/closet/`, **Elias** → `backend/outfits/`.

## Setup

### 1. Environment variables
```bash
cp .env.example .env
# fill in a real DJANGO_SECRET_KEY and Postgres password
```

### 2. Database
```bash
docker compose up -d
```

### 3. Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser   # optional, for /admin/
python manage.py runserver
```
Backend runs at `http://localhost:8000`. API lives under `/api/closet/` and `/api/outfits/`.

### 4. Frontend
```bash
cd frontend
npm install
npm run dev
```
Frontend runs at `http://localhost:5173`.

## Current status (Sprint 1)

This is a bones-only scaffold — project setup, folder structure, and dependencies
are in place, but the actual feature code is left as TODOs for the team to build
(see Team Roles in Notion / the proposal):

- [x] Django + DRF + Postgres project wired up and running
- [x] React + Vite frontend wired up and running, routed to 3 pages
- [ ] **Andres** — `backend/closet/`: ClothingItem model, tagging pipeline (rembg + classifier), upload endpoint
- [ ] **Elias** — `backend/outfits/`: Outfit model, matching logic, suggest endpoint
- [ ] **Irineo** — `frontend/src/pages/`: Home, Upload, Outfit screens
- [ ] Weather + occasion-aware reasoning (later sprint)
- [ ] Gap analysis / next purchase recommendation (later sprint)

Target: working end-to-end flow (upload → tag → suggest) by the Second Report, Sept 21–25.
