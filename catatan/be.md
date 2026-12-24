# Analisis Cara Kerja Backend (apiSEC) — `be.md`

Dokumen ini menggambarkan **alur kerja / runtime** backend AysheD Security Gateway (`apiSEC/main.py`) — dari request masuk hingga data sampai ke mobile — sehingga jelas bagaimana seluruhnya berjalan, termasuk titik lemah yang ditemui.

---

## 1. Arsitektur Ringkas

```
[Client: Expo / Postman]
        │  HTTPS (REST + JWT)
        ▼
uvicorn ASGI (host 0.0.0.0:8001)
        │
        ▼
FastAPI app  ── include_router ──> auth_router (/auth)  +  admin_router (/admin)
        │
        ▼
dependency: get_db ──> AsyncSession (SQLAlchemy async, SQLite aiosqlite)
        │
        ▼
asyDB: ayshed_auth.db  (tabel: users, login_logs, account_locks)
```

- **`apiSEC/config.py`** memuat `Settings` dari `.env` (default: `HOST=0.0.0.0`, `PORT=8001`, `SECRET_KEY=...`, `JWT_ALGORITHM=HS256`, `ACCESS_TOKEN_EXPIRE_MINUTES=30`, `MAX_LOGIN_ATTEMPTS=5`, `LOCKOUT_DURATION_MINUTES=1`).
- **`apiSEC/database.py`** — async engine + `AsyncSessionLocal`; `lifespan` di `main.py` memanggil `init_db()` (`create_all`) saat startup, memastikan tabel `users`, `login_logs`, `account_locks` ada.
- **Router:** `auth_router` (`prefix=/auth`) dan `admin_router` (`prefix=/admin`) didaftarkan via `app.include_router(...)`.

---

## 2. Alur Autentikasi & JWT (`auth.py`)

1. **Hash:** `hash_password(pw)` memakai `CryptContext(schemes=["bcrypt"])`, password >72 byte dipotong (`_truncate_password`).
2. **Verifikasi:** `verify_password(plain, hash)` timing-safe; bila user tidak ada, dipakai `DUMMY_HASH` agar timing konsisten.
3. **Token:** `create_access_token(data={"sub": user.id, "role": role})`, kadaluarsa 30 menit.
4. **Decode:** `decode_access_token` memakai `settings.secret_key` + `settings.algorithm`; melembar `None` bila gagal.

---

## 3. Dependency Auth (`dependencies.py`)

- `get_current_user(request)` — parsing `Authorization: Bearer <token>`, decode JWT, muat `User` dari DB.
- `get_current_admin(current_user)` — memastikan `user.role == "admin"`, melempar `401/403` bila bukan admin.

Contoh proteksi:
```
GET /admin/logs  -> Depends(get_current_admin) -> hanya admin
GET /auth/me     -> Depends(get_current_user)  -> semua user yang login
```

---

## 4. Request Lifecycle (contoh: login gagal)

```
POST /auth/login
payload {"email":"superadmin@ayshed.biz.id","password":"wrongpass"}
```

1. `login()` (main.py:109):
   - Ambil IP dari `request.client.host`, UA dari header `user-agent`.
   - Cek `get_active_account_lock()` → jika akun terkunci (lockout masih aktif) → langsung buat `LoginLog(success=False, failure_reason=locked)`, commit, raise `401 Invalid credentials`.
   - Cari user; `verify_password`.
   - Jika `is_active=False` → log `admin_suspended`, kirim `401`.
   - Jika tidak cocok → `reason = bad_password | unknown_user`, buat `LoginLog(success=False, failure_reason=reason)`, commit, panggil `record_failed_attempt()`.
2. `record_failed_attempt()` (database.py:86):
   - Inkrement `failed_attempts` pada `AccountLock`; bila `>= MAX_LOGIN_ATTEMPTS (5)` — set `locked_until = now + LOCKOUT_DURATION_MINUTES` dan kembalikan lock.
3. Klien menerima `401 {"detail":"Invalid credentials"}`.

**Login sukses:** `clear_account_lock()` menghapus lock; buat `LoginLog(success=True)`; kirim `access_token`.

---

## 5. Audit Trail — `/admin/logs`

```
GET /admin/logs?limit=100  (Bearer admin token)
```

1. `get_login_logs()` (main.py:214): `select(LoginLog).order_by(LoginLog.timestamp.desc()).limit(limit)`.
2. Mengembalikan **array mentah objek ORM** (FastAPI menkonversi ke `LoginLogResponse` dengan `from_attributes=True`).
3. Urutan menurun menurut waktu → elemen pertama adalah **log terbaru**; field `id` auto-increment, jadi `id` tertinggi = rekaman terbaru.

---

## 6. Health & Threat Monitor

- `GET /admin/health` (main.py:229): menghitung uptime (`time.time() - start_time`), CPU/memori lewat `psutil`. Tidak butuh DB.
- `GET /admin/threat-logs` (main.py:243): baca file fail2ban di `settings.fail2ban_log_path` (default `/var/log/fail2ban.log`), parse regex `Ban <ip> [<jail>]`. Jika file tidak ada → kembalikan `threats: [], total: 0` (dicolang ini `pass`). Jika tidak ada izin → `503`.

---

## 7. Suspend User

```
POST /admin/suspend-user  {"user_id":"<uuid>"}
```

- Set `User.is_active=False`, melarang menonaktifkan diri sendiri, mengembalikan `SuspendUserResponse`.

---

## 8. Masalah Runtime yang Ditemukan (kritis)

Saat menjalankan server lokal dan memanggil `GET /admin/logs` dengan token admin valid:

- **Respons:** `500 Internal Server Error`, body kosong (HTML error page, sehingga `response.json()` klien gagal).
- **Akar masalah:** di `ayshed_auth.db`, tabel `login_logs` memiliki **2 baris** (`id=2`, `id=3`) dengan `failure_reason = 'Invalid credentials'`. Nilai ini **bukan** anggota enum Python `LoginFailureReason` (`bad_password`, `unknown_user`, `locked`, `admin_suspended`).
- SQLAlchemy saat memproyeksikan seluruh baris (`select(LoginLog)`) mencoba memetakan string `'Invalid credentials'` ke enum dan melempar:

```
LookupError: 'Invalid credentials' is not among the defined enum values.
Enum name: loginfailurereason.
```

```
SELECT failure_reason, COUNT(*) FROM login_logs GROUP BY failure_reason;
→ (NULL)               11
→ bad_password          2
→ Invalid credentials   2   ← nilai tak valid
```

> Data user & endpoint lain tetap **berfungsi normal** (login/me/health/threat-logs/logout semua 200). Hanya `/admin/logs` gagal karena memuat satu-satu seluruh baris termasuk yang rusak.

---

## 9. Dampak ke Mobile (`Login-logs.js`)

- `auth.getLoginLogs()` → `authApi.loginLogs(token)` → `GET /admin/logs`.
- Karena backend kembali `500`, panggilan di `useEffect` akan masuk ke blok `catch`, `logs = []`, dan UI menampilkan "Memuat…" → "Tidak ada log yang ditemukan".
- **Solusi (agar data riil tampil):** betulkan data enum, misalnya via SQL:
```bash
sqlite3 ayshed_auth.db \
  "UPDATE login_logs SET failure_reason='bad_password' WHERE failure_reason='Invalid credentials';"
```
Setelahnya, `/admin/logs` mengembalikan array dan `Login-logs.js` akan merender log dinamis; `latestLoginAttemptId` akan menjadi `id` tertinggi (13).

---

## 10. Ringkasan Runtime yang Diharapkan

1. Start: `python -m uvicorn apiSEC.main:app --host 0.0.0.0 --port 8001` → `init_db()` otomatis.
2. Client login → dapat token → panggil `/admin/logs` dengan `Authorization: Bearer <token>`.
3. Backend query DB, urutkan `timestamp DESC`, kirim array log terbaru.
4. Mobile normalisasi → render card, hitung total/success/failed, dan ambil `latestLoginAttemptId` (max `id`).
