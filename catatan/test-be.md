# Gambaran Backend API SEC (apiSEC) — `be.md`

Ringkasan hasil investigasi terhadap backend **AysheD Security Gateway (apiSEC)** di `apiSEC/`, tanpa perlu dijalankan secara langsung oleh pembaca.

---

## 1. Teknologi & Konfigurasi

- **Framework:** FastAPI `0.141.1` + SQLAlchemy `2.1.1` (async) + SQLite (`ayshed_auth.db`).
- **Server:** uvicorn, host/port default `0.0.0.0:8001` (dapat dioverride via `.env`).
- **Auth:** JWT (`PyJWT`) dengan algoritma `HS256`, `secret_key` default `your-super-secret-key-change-in-production-min-32-chars`, masa berlaku token 30 menit.
- **Hashing:** `bcrypt` (passlib) — passlib 1.7.4 mencatat warning `bcrypt.__about__ version`, namun **tidak mengganggu** fungsi login (hashing/verifikasi tetap berjalan).
- **DB:** `ayshed_auth.db` sudah ada dan berisi data: **2 user** (`superadmin@ayshed.biz.id` role `admin`, `user1@g.com` role `user`), **13 login_logs**, **account_locks**.

> Catatan port: pada `mobile/src/services/api.js`, base URL dev diarahkan ke `voting-duta.biz.id:8069`, **bukan** `127.0.0.1:8001`. Untuk lokal testing pakai `127.0.0.1:8001`.

---

## 2. Endpoint

### Autentikasi (`/auth`)
| Method | Path | Auth | Keterangan |
|--------|------|------|------------|
| POST | `/auth/register` | – | Registrasi user baru (role default `user`) |
| POST | `/auth/login` | – | Login → kembalikan `access_token` + `token_type` |
| GET  | `/auth/me` | Bearer | Profil user/login saat ini |
| POST | `/auth/logout` | Bearer | Logout |

**Login contoh:**
```
POST /auth/login
{"email":"superadmin@ayshed.biz.id","password":"superadmin123"}

200 OK
{"access_token":"<jwt>","token_type":"bearer"}
```
- Login sukses selalu mencatat `LoginLog(success=True)` & membersihkan `account_locks`.
- Login gagal (password salah) → `401 Invalid credentials`, mencatat `LoginLog(success=False)`.

### Admin (`/admin`) — butuh role `admin`
| Method | Path | Keterangan |
|--------|------|------------|
| GET | `/admin/logs` | Daftar log login (limit default 100), urut `timestamp DESC` |
| GET | `/admin/health` | Health, uptime, CPU/memori |
| GET | `/admin/threat-logs` | Log fail2ban bans |
| POST | `/admin/suspend-user` | Suspend user (`user_id`) |

**Health contoh:**
```
GET /admin/health   (Bearer token)
200 OK
{"status":"healthy","uptime_seconds":54.4,"cpu_percent":25.0,"memory_percent":37.8,"memory_available_mb":9457.3}
```

**Threat logs contoh:**
```
GET /admin/threat-logs
200 OK
{"threats":[],"total":0}
```

---

## 3. Skema Respons — `LoginLogResponse` (schemas.py:165)

```json
{
  "id": 13,
  "email": "superadmin@ayshed.biz.id",
  "ip_address": "127.0.0.1",
  "user_agent": "PostmanRuntime/7.39.1",
  "success": true,
  "failure_reason": null,
  "timestamp": "2026-09-20T15:08:22.418431Z"
}
```

Field penting:
- `id` (int) — ID rekaman log (auto-increment). Log terbaru = ID terbesar.
- `success` (bool) — `true` berhasil, `false` gagal.
- `failure_reason` (enum | null) — hanya berisi saat `success=false`.

### Nilai enum `LoginFailureReason` (database.py:18)
`bad_password`, `unknown_user`, `locked`, `admin_suspended` — **hanya ini yang valid**.

---

## 4. Cara Pakai dari Mobile

`mobile/src/services/auth.js` sudah menyediakan `getLoginLogs()` → memanggil `authApi.loginLogs(token)` → `GET /admin/logs` (`/admin/logs`, bukan `/admin/login-logs`).

- Token diambil otomatis dari `expo-secure-store` (`ayshed_access_token`).
- `Login-logs.js` kini memetakan field API ke UI via `normalizeLog()`:
  - `ip_address` → `ip`
  - `user_agent` → `agent`
  - `timestamp` → `date`
  - `failure_reason` → `reason`
  - `success` → badge Sukses/Gagal
- ID percobaan login terbaru dihitung di komponen:
```js
const latestLoginAttemptId = [...logs]
  .map((l) => l.id)
  .filter((id) => id != null)
  .sort((a, b) => Number(b) - Number(a))[0] ?? null;
// Nilai: 13
```

---

## 5. Masalah Ditemukan — `/admin/logs` mengembalikan HTTP 500

**Gejala:** `GET /admin/logs` (dengan token admin yang valid) → `500 Internal Server Error`, body kosong (FastAPI menghasilkan HTML error, jadi `response.json()` gagal di klien).

**Akar masalah:** Di dalam `ayshed_auth.db`, tabel `login_logs` mengandung **2 baris** dengan `failure_reason = 'Invalid credentials'` (id 2 dan 3), yang **bukan** anggota valid enum `LoginFailureReason`.

```
SELECT failure_reason, COUNT(*) FROM login_logs GROUP BY failure_reason;
| failure_reason   | count |
| (NULL)           | 11    |
| bad_password     | 2     |
| Invalid credentials | 2  |   <-- nilai tidak valid
```

Saat SQLAlchemy mengeksekusi `select(LoginLog).order_by(...)` (main.py:220), ia mencoba memetakan seluruh baris termasuk `failure_reason` ke tipe enum, dan melempar:

```
LookupError: 'Invalid credentials' is not among the defined enum values.
Enum name: loginfailurereason.
Possible values: bad_password, unknown_user, locked, admin_suspended
```

Hal ini **tidak berkaitan** dengan field yang dipilih (`GET /admin/suspend-user` memakai `user_id`), namun `GET /admin/logs` gagal karena memuat seluruh rekaman termasuk baris rusak.

**Data lain tetap sehat:**
- `POST /auth/login` → 200 (token diterima) ✅
- `GET /auth/me` → 200 ✅
- `GET /admin/health` → 200 ✅
- `GET /admin/threat-logs` → 200 ✅
- `POST /auth/logout` → 200 ✅
- Login dengan password salah → 401 + mencatat log baru ✅

---

## 6. Rekomendasi Perbaikan (Backend)

Agar `Login-logs.js` dapat menampilkan data riil di `/admin/logs`:

1. **Bersihkan data salah pada DB** (opsi cepat, non-kode):
```bash
cd apiSEC
sqlite3 ayshed_auth.db \
  "UPDATE login_logs SET failure_reason='bad_password' WHERE failure_reason IN ('Invalid credentials');"
```
2. **Atau tambahkan guard pada query** untuk melewati/memperbaiki nilai enum tidak valid, dan gunakan `response_model_exclude_unset` / `pydantic` `use_enum_values`.
3. **Deploy backend** (`uvicorn apiSEC.main:app --host 0.0.0.0 --port 8001`) dan pastikan `.env` produksi memakai `SECRET_KEY` yang stok enkrip dan port yang sesuai.
4. Pada mobile, pastikan `api.js` prod `APISEC_BASE_URL` (`https://api.ayshed.biz.id`) mengarah ke backend terdeploy.

Setelah langkah 1–3, endpoint `GET /admin/logs` akan mengembalikan daftar log terbaru (terurut waktu menurun) yang siap dirender di `Login-logs.js`.
