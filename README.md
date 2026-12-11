# AegisSight — Institutional CCTV Image Enhancement & Investigation Platform

AegisSight is an institutional CCTV image enhancement, forensic comparison, and investigation management platform designed for university and campus security departments.

## Key Capabilities

- **Multi-Provider Single-Active Engine Architecture**: Select exactly **one** active engine at a time in the Studio (`Local Image Processing`, `NVIDIA NIM` — Qwen Image Edit / FLUX.2 Klein 4B / FLUX.3 Image Klein, `Stability AI` — Conservative / Creative / Fast Upscaler, or `Replicate` — `nightmareai/real-esrgan` with `face_enhance=false` by default). Strict backend & frontend enforcement guarantees no parallel provider calls and no silent fallbacks.
- **Benchmarking & Telemetry**: Records input/output dimensions, file sizes, total duration, upload duration, provider inference duration (only when exposed by the provider), download duration, HTTP status, request status, and error category/details for every run.
- **Evidence Integrity & Security**: Immutable original file storage, intake SHA-256 hashing, cryptographic integrity verification, role-based access control (RBAC), JWT refresh-token session rotation, and full audit logging.
- **Honest Processing Disclosure**:
  - Local OpenCV/Pillow restoration outputs: `IMAGE RESTORED — ORIGINAL PRESERVED.`
  - External generative AI outputs: `GENERATIVE AI RECONSTRUCTION — NOT VERIFIED EVIDENCE.`
- **Investigation Management & Administration**: Auto-numbered cases (`INV-YYYY-XXXX`), internal notes, attachment lineage, evidence library with archiving, user/role management, audit explorer, and policy settings.

---

## Multi-Provider Configuration (`.env`)

Copy `.env.example` to `backend/.env` and configure only the providers you want to benchmark:

```env
NVIDIA_API_KEY=
STABILITY_API_KEY=
REPLICATE_API_TOKEN=
AI_PROVIDER_ENABLED=false
AI_ACTIVE_PROVIDER=local
AI_ACTIVE_MODEL=local-processing
AI_REQUEST_TIMEOUT=180
AI_MAX_RETRIES=2
AI_MAX_UPLOAD_MB=15
```

- Set `AI_PROVIDER_ENABLED=true` when enabling external AI providers.
- Providers with missing keys are cleanly disabled while all remaining configured engines stay operational.
- API keys are never exposed in frontend code, API responses, or logs.

---

## Local Development Setup

### 1. Backend (Python 3.13 + FastAPI)

```powershell
cd e:\cctv\backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### 2. Frontend (React + Vite + TypeScript + Tailwind CSS v4)

```powershell
cd e:\cctv\frontend
npm install
npm run dev
```

Open `http://localhost:5173` and sign in with `admin@campus-security.edu` / `ChangeMe!2026` (change immediately in production).

---

## Verification Commands

```powershell
# Backend migrations & tests
cd e:\cctv\backend
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\pytest.exe -v

# Frontend type-check & production build
cd e:\cctv\frontend
npx tsc --noEmit
npm run build
```
