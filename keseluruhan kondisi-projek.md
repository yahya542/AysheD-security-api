# Keseluruhan Kondisi Projek AysheD Security Gateway (Audit Jujur)

> Dokumen ini ditulis berdasarkan inspeksi langsung kode aktual di repository `c:\ayshed` per 24 Desember 2026. Tidak ada klaim fitur yang belum ada di kode.

---

## 1. Ringkasan Eksekutif

Proyek **AysheD Security Gateway** saat ini sudah memiliki **fondasi backend autentikasi yang rapi dan serius** (FastAPI async, `bcrypt` 12 putaran, mitigasi *timing attack* via `DUMMY_HASH` + kalibrasi runtime, JWT `HS256`, pencatatan audit login, dan logika *account lockout* + *progressive delay*).

Namun, untuk kebutuhan penelitian skripsi dan jurnal dengan tema **4 mekanisme pertahanan autentikasi di skenario CGNAT**, posisi proyek saat ini **belum siap untuk pengujian komparatif penuh**. Dari 4 mekanisme utama:
- **1 mekanisme (M2)** sudah berjalan penuh di kode, **tetapi memiliki bug/selisih ambang konfigurasi** (`THRESHOLD_FAILURES = 3` tidak terpakai).
- **1 mekanisme (M1)** baru sebatas **baca log via regex**, belum *action-hook*.
- **2 mekanisme (M3 & M4)** **belum diimplementasikan** secara fungsional di kode.

---

## 2. Kondisi Backend (`apiSEC`)

### Kelebihan Saat Ini
- **Arsitektur modern & bersih:** FastAPI + SQLAlchemy Async + Pydantic schemas (`main.py`, `database.py`, `schemas.py`).
- **Hashing & mitigasi *timing attack* sudah baik:**
  - `bcrypt` 12 putaran dengan pemotongan aman 72 bita (`auth.py`).
  - `DUMMY_HASH` untuk user yang tidak ditemukan + `calibrate_bcrypt_time()` saat startup untuk menyamakan waktu respons (`auth.py`, `main.py`).
  - Verifikasi dijalankan via `asyncio.to_thread(...)` agar tidak memblokir event loop.
- **Pesan error login seragam:** `"Invalid credentials"` untuk akun tidak ada, password salah, maupun akun terkunci (`main.py`).
- **Skema audit siap dikembangkan:** Tabel `login_logs` sudah menyimpan `user_id`, `email`, `ip_address`, `user_agent`, `device_id`, `request_id`, `success`, `failure_reason`, dan `timestamp` (UTC) yang diserialisasi ke WIB pada response (`database.py`, `schemas.py`).
- **Endpoint monitoring dasar tersedia:** `/admin/health` (CPU/RAM via `psutil`), `/admin/logs`, `/admin/threat-logs`, dan `/admin/ufw-logs`.

### Kekurangan & Risiko Teknis
- **Belum ada *server-side logout/revocation*:** `POST /auth/logout` hanya mengembalikan pesan sukses (`main.py`). Token JWT tetap valid sampai masa berlaku 30 menit habis.
- **Secret key default masih hardcoded:** Di `config.py`, `secret_key` memiliki default string `"your-super-secret-key-change-in-production-min-32-chars"` — berbahaya jika dijalankan tanpa `.env` produksi.
- **Endpoint `/auth/users` bisa diakses user biasa:** `get_users` hanya memakai `get_current_user`, bukan `get_current_admin` (`main.py`). Ini celah *privilege escalation* ringan / kebocoran daftar pengguna.
- **Belum ada mekanisme challenge/nonce & verifikasi tanda tangan perangkat:** Tidak ada tabel maupun endpoint untuk menyimpan *public key* perangkat dan memverifikasi signature.
- **Belum ada modul penilaian risiko kontekstual:** Data ada di `login_logs`, tetapi tidak ada fungsi scoring maupun aksi *allow / step-up / block*.

---

## 3. Kondisi Mobile (`c:\ayshed\mobile`)

### Kelebihan Saat Ini
- **Stack modern:** Expo SDK `~57.0.23`, React Native `0.86.3`, `expo-router`, TypeScript siap dipakai.
- **Penyimpanan aman tersedia:** `expo-secure-store` (`~57.0.4`) sudah terpasang di `mobile/package.json` untuk menyimpan token/kunci privat di sisi klien.

### Kekurangan Saat Ini
- **`@noble/curves` belum terpasang:** Tidak ada pustaka kriptografi kurva eliptik di `mobile/package.json`.
- **Belum ada alur *device binding*:** Belum ada generasi pasangan kunci saat *enrollment*, pengiriman *public key* ke server, maupun penandatanganan *nonce* saat login.
- **Keterbatasan jujur non-hardware:** Penyimpanan via `expo-secure-store` **tidak boleh** diklaim setara *hardware* / TEE / *Secure Enclave* / PUF.

---

## 4. Evaluasi Jujur 4 Metode Pertahanan CGNAT

### Mekanisme 1: Pemblokiran IP Otomatis (Fail2ban)
- **Status Kode:** **Parsial (belum sesuai rancangan *action-hook*).**
- **Fakta Aktual:** Di `main.py`, `GET /admin/threat-logs` membaca berkas `/var/log/fail2ban.log` dan melakukan *regex parsing* hingga 1000 baris terakhir. Belum ada endpoint `POST /threat-logs` yang menerima event langsung dari *action-hook* Fail2ban.
- **Kelebihan:** Sudah bisa menampilkan riwayat ban jika Fail2ban aktif di server Linux yang sama dan file log bisa dibaca.
- **Kekurangan untuk Penelitian:**
  - Rentan *PermissionError* atau *FileNotFoundError* jika dijalankan di container/non-root.
  - Field `failures` selalu di-hardcode `0` (`main.py`).
  - Pada CGNAT, 1 IP yang diblokir akan langsung memutus akses semua pengguna sah di balik IP publik yang sama (FPR berpotensi tinggi).
  - Tidak efektif terhadap serangan terdistribusi (multi-IP).
- **Yang Harus Dikerjakan:** Buat endpoint penerima event *action-hook* (`POST /threat-logs` dengan autentikasi internal/token rahasia), lalu uji skenario 1 IP, multi-IP, dan CGNAT.

### Mekanisme 2: Penundaan Bertahap & Penguncian Akun
- **Status Kode:** **Sudah berjalan penuh, tetapi ada selisih konfigurasi.**
- **Fakta Aktual:**
  - `config.py`: `BASE_DELAY_SECONDS = 5`, `MAX_DELAY_SECONDS = 60`, `THRESHOLD_WINDOW_MINUTES = 15`, `THRESHOLD_FAILURES = 3`, `max_login_attempts = 5`, `lockout_duration_minutes = 1`.
  - `main.py`: `calculate_delay(failure_count)` menerapkan jeda `5 * 2^(failure_count - 1)` (maks 60 dtk) sejak **`failure_count >= 1`**, bukan setelah `THRESHOLD_FAILURES = 3`.
- **Kelebihan:**
  - Aman terhadap CGNAT karena bekerja **per akun**, bukan per IP.
  - Tidak membocorkan status akun karena tetap ada `asyncio.sleep(get_bcrypt_time())` saat akun sedang terkena jeda atau terkunci.
- **Kekurangan untuk Penelitian:**
  - **Bug/inkonsistensi ambang:** `THRESHOLD_FAILURES = 3` di `config.py` sama sekali tidak dipakai di `main.py`. Wajib diputuskan dan diselaraskan sebelum ambil data.
  - **Rentan *account lockout DoS*:** Penyerang yang tahu email korban bisa sengaja memicu 5 gagal untuk mengunci akun korban selama 1 menit berulang-ulang.
  - **Lemah terhadap *password spraying* & *low-and-slow*:** Karena counter per akun, percobaan 1 password ke 1.000 akun berbeda atau 1 percobaan per >15 menit tidak akan memicu jeda maupun kunci.
- **Yang Harus Dikerjakan:** Kunci keputusan ambang (`n >= 1` vs `n >= 3` dengan ACC pembimbing), lalu uji 4 skenario wajib (*brute force*, *password spraying*, *low-and-slow*, *lockout DoS*).

### Mekanisme 3: Kunci Terikat Perangkat (Versi Sederhana Non-Hardware)
- **Status Kode:** **Belum ada (`[BELUM DI KODE]`).**
- **Fakta Aktual:** Hanya `expo-secure-store` yang sudah terpasang di mobile dan kolom `device_id` (header `x-device-id`) di `login_logs` backend.
- **Kelebihan Potensial:** Jika selesai dibangun, mekanisme ini sangat kuat untuk memisahkan identitas pengguna dari IP di balik CGNAT, karena penyerang dengan password valid pun tidak bisa login dari perangkat tak terdaftar.
- **Kekurangan Saat Ini:**
  - `@noble/curves` belum terpasang di mobile.
  - Belum ada endpoint *enrollment*, pembuatan *nonce* sekali pakai, maupun verifikasi *signature* di backend.
  - Header `x-device-id` saat ini **tidak terverifikasi secara kriptografis** (bisa dipalsukan siapa saja).
  - Wajib dijelaskan jujur sebagai **non-hardware** (bukan TEE/Secure Enclave/PUF) dan wajib mendokumentasikan skenario penggantian/pemulihan perangkat jika HP hilang/reset.
- **Yang Harus Dikerjakan:** Pasang `@noble/curves`, bangun alur *enrollment* + *challenge-response nonce*, simpan *public key* di DB, dan uji login dari perangkat tak terdaftar + *replay attack*.

### Mekanisme 4: Penilaian Risiko Kontekstual (Heuristik)
- **Status Kode:** **Belum ada (`[BELUM DI KODE]`).**
- **Fakta Aktual:** Atribut dasar (`ip_address`, `user_agent`, `device_id`, `timestamp`, `success`) sudah direkam di tabel `login_logs`, tetapi tidak ada logika kalkulasi skor maupun pengambilan keputusan.
- **Kelebihan Potensial:** Fleksibel untuk CGNAT karena tidak langsung memblokir hanya karena IP berubah — skor bisa mengombinasikan beberapa sinyal (perangkat baru + perubahan UA + jam tidak wajar + gagal login).
- **Kekurangan Saat Ini:**
  - Bobot dan ambang skor belum ada di kode dan belum disetujui pembimbing.
  - Belum ada mekanisme *step-up verification* (misalnya OTP/verifikasi tambahan) untuk skor risiko sedang.
- **Yang Harus Dikerjakan:** Sepakati bobot & ambang dengan pembimbing, implementasikan modul scoring heuristik di backend, lalu uji skenario login sah dengan konteks berubah (mis. pindah IP seluler) vs login penyerang (multi-anomali).

---

## 5. Prioritas Pengerjaan Sebelum Pengambilan Data Skripsi

1. **Perbaiki bug & celah cepat di backend (1–2 jam):**
   - Putuskan dan selaraskan `THRESHOLD_FAILURES = 3` vs `n >= 1` di `main.py`.
   - Batasi `/auth/users` khusus `get_current_admin`.
   - Tambahkan validasi `SECRET_KEY` wajib dari environment.
2. **Selesaikan Mekanisme 1 (*action-hook* Fail2ban):** Tambah `POST /threat-logs` (atau putuskan apakah tetap memakai log parsing dan jujur menuliskannya di naskah).
3. **Selesaikan Mekanisme 3 (versi minimal yang bisa diuji):** `@noble/curves` + `expo-secure-store` + endpoint *nonce* & verifikasi *public key*.
4. **Selesaikan Mekanisme 4 (heuristik sederhana):** Fungsi skor risiko berbasis riwayat `login_logs` dengan 3 output (*allow / step-up / reject*).
5. **Baru jalankan eksperimen seragam:** Dataset akun uji tetap, jumlah `runs` seragam, ukur 5 metrik (serangan tertahan, FPR, waktu deteksi, $\Delta t$, beban server) untuk masing-masing mekanisme secara mandiri lalu gabungan (*ensemble*).
