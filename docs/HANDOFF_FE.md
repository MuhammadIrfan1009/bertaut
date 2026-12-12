# Serah-Terima Backend P0 + P1 ke Frontend (`bertaut`)

Dokumen ini merangkum kontrak API, cara menjalankan lokal, kode error, dan aturan UX untuk tahap **P0 (`B0`–`B4`)** dan **P1 (`B5`–`B7`)** pada `bertaut`.

## 1. Cara Menjalankan Lokal

### Backend (FastAPI)
```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe scripts\seed_db.py
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```
- Docs interaktif (Swagger): `http://127.0.0.1:8000/api/v1/docs`
- Skema OpenAPI JSON: [openapi.json](file:///d:/laragon/www/bertaut/docs/openapi.json)
- Contoh payload hasil analisis (tanpa perlu memanggil LLM): [sample_analysis_fixture.json](file:///d:/laragon/www/bertaut/docs/sample_analysis_fixture.json)
- Catatan riset & kepatuhan job provider: [JOB_PROVIDER_REVIEW.md](file:///d:/laragon/www/bertaut/docs/JOB_PROVIDER_REVIEW.md)

### Frontend (Next.js)
```powershell
cd frontend
Copy-Item .env.local.example .env.local -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force .next -ErrorAction SilentlyContinue
npm run dev
```
- Generate ulang TypeScript client setelah ada perubahan API backend:
  `npm run gen:api` (membaca `../docs/openapi.json` ke `src/lib/api/schema.d.ts`).

## 2. Daftar Endpoint P0 + P1 (`/api/v1`)

### P0 — Guest Analysis & Reports (`B0`–`B4`)
- `GET /health`
- `POST /guest-sessions`
- `POST /resumes/upload`, `POST /resumes/manual`, `GET /resumes/{resume_id}`
- `POST /resumes/{resume_id}/parse` (`202` + `task_id`), `GET /tasks/{task_id}`, `PUT /resume-versions/{version_id}`
- `POST /analyses` (`202`, dukung `Idempotency-Key`), `GET /analyses/{analysis_id}`
- `POST /analyses/{analysis_id}/report` (`202`), `GET /reports/{report_id}/download`, `GET /reports/{report_id}/file`

### P1 — Job Discovery (`B5`)
- `GET /jobs` (`q`, `location`, `work_mode`, `employment_type`, `include_stale`, `page`, `limit`)
- `GET /jobs/{job_id}`
- `POST /jobs/{job_id}/match` (`202` + `analysis_id`)

### P1 — Akun, Workspace, Saved Jobs & Tracker (`B6`)
- `POST /auth/register`, `POST /auth/login`, `GET /auth/me`
- `PATCH /account/profile`, `POST /account/transfer-guest-data`, `GET /workspace`, `DELETE /account/data`
- `POST /jobs/{job_id}/save`, `DELETE /jobs/{job_id}/save`, `GET /saved-jobs`
- `GET /applications`, `POST /applications`, `PATCH /applications/{application_id}`, `DELETE /applications/{application_id}`

### P1 — CV Studio (`B7`)
- `GET /cv-templates`
- `POST /cv-documents`, `GET /cv-documents`, `GET /cv-documents/{id}`, `PATCH /cv-documents/{id}`
- `POST /cv-documents/{id}/tailor`
- `POST /cv-documents/{id}/optimize`
- `POST /cv-documents/{id}/export` (`202`), `GET /cv-documents/{id}/export/download`, `GET /cv-documents/{id}/export/file`

## 3. Cara Polling Task (`202 Accepted`)
- Endpoint async mengembalikan `202` dengan `task_id` dan `status_url`.
- Interval polling yang disarankan: **800 ms** (`pollTaskUntilDone` di `frontend/src/lib/api/client.ts`), berhenti saat `completed` atau `failed`.

## 4. Daftar Kode Error Tambahan P1
| Code | HTTP | Arti |
| --- | --- | --- |
| `EMAIL_ALREADY_REGISTERED` | 409 | Email sudah digunakan akun lain |
| `INVALID_CREDENTIALS` | 401 | Email atau kata sandi salah |
| `USER_AUTH_REQUIRED` | 401 | Fitur khusus akun terdaftar |
| `CONSENT_REQUIRED` | 400 | Persetujuan eksplisit wajib dicentang sebelum transfer data tamu |
| `GUEST_STUDIO_LIMIT_REACHED` | 403 | Tamu dibatasi 2 dokumen CV Studio |
| `JOB_NOT_FOUND` | 404 | Lowongan tidak ditemukan |

## 5. Aturan UX yang Wajib Dijaga (Appendix A)
1. Skor keselarasan bukan probabilitas diterima kerja.
2. `not_found_in_resume` tetap dilabeli **"Tidak ditemukan di CV"**.
3. Saran AI/optimize tidak menimpa CV sebelum disetujui user; klaim baru wajib penanda konfirmasi.
4. Lowongan wajib menampilkan atribusi provider & link apply asli.
