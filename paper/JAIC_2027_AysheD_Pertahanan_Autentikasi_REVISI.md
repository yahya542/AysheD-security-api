# DRAFT KERJA PASCA-SIDANG (JAIC 2027)
**Judul Usulan (Working Draft — Belum untuk Submit):**
*Analisis Arsitektural dan Audit Pertahanan Autentikasi Bergerak terhadap Serangan Masuk Paksa pada Jaringan Berbagi Alamat*

> **STATUS DOKUMEN:** *WORKING DRAFT — PASCA-SIDANG.* Dokumen ini **tidak** untuk disubmit sebelum hasil pengujian empiris nyata pasca-sidang skripsi tersedia. Seluruh proyeksi analitis yang belum memiliki data eksperimen langsung ditandai `[BELUM ADA DATA UJI - PASCA SIDANG]`.

**Penulis:** Muhammad Yahya Abdullahissalam¹*, `[Nama Dosen Pembimbing]`² `[PERLU VERIFIKASI]`  
**Afiliasi:** Program Studi Teknik Informatika, Fakultas Teknik, Universitas Islam Madura, Pamekasan, Indonesia  
**Korespondensi:** `[alamat email penulis korespondensi]` `[PERLU VERIFIKASI]`

---

## ABSTRAK (DRAFT KERJA)
Layanan autentikasi pada aplikasi bergerak di Indonesia beroperasi di atas jaringan seluler yang umum menerapkan berbagi alamat IP publik (*Carrier-Grade NAT*/CGNAT). Kondisi ini menimbulkan benturan antara pertahanan pemblokiran IP tunggal dan ketersediaan akses pengguna sah. Naskah kerja ini mendokumentasikan analisis arsitektural, audit kode aktual, dan kerangka evaluasi awal pada layanan **AysheD Security Gateway** dengan fokus inti pada dua mekanisme yang telah memiliki pijakan implementasi paling matang — pemblokiran IP otomatis (Fail2ban) serta penundaan bertahap dan penguncian akun sementara. Dua lapisan pelengkap (kunci terikat perangkat non-hardware berbasis `expo-secure-store` dan `@noble/curves`, serta penilaian risiko kontekstual heuristik) dicatat sebagai rancangan pengembangan lanjutan. Audit kode mengungkap dua temuan teknis penting: (1) endpoint `/admin/threat-logs` saat ini masih membaca berkas log via *regex* alih-alih menerima *action-hook*, dan (2) ambang `THRESHOLD_FAILURES = 3` di konfigurasi belum digunakan oleh fungsi penundaan yang aktif sejak `n >= 1`. Pengukuran empiris untuk seluruh skenario serangan, CGNAT, FPR, waktu deteksi, $\Delta t$, dan beban server berstatus `[BELUM ADA DATA UJI - PASCA SIDANG]`.

**Kata kunci:** autentikasi bergerak, Carrier-Grade NAT, Fail2ban, penundaan bertahap, audit keamanan, *working draft*

---

## 1. PENDAHULUAN
*(Ditulis ulang berbeda dari Proposal Skripsi — fokus pada sudut pandang audit arsitektural dan celah implementasi menuju naskah jurnal pasca-sidang.)*

Keandalan gerbang identitas aplikasi bergerak sangat ditentukan oleh konsistensi antara rancangan kebijakan keamanan dan implementasi kode aktualnya. Pada layanan **AysheD Security Gateway**, pengguna mengakses endpoint autentikasi melalui jaringan seluler yang didominasi skema *Carrier-Grade NAT* (CGNAT) [6]–[8]. Konteks ancaman di lapangan juga ditunjukkan oleh laporan industri dan statistik penetrasi internet Indonesia (APJII 2025 `[PERLU VERIFIKASI]`, Indusface 2026 `[PERLU VERIFIKASI]`).

Alih-alih langsung mengklaim efektivitas empiris empat mekanisme pertahanan, naskah kerja ini membatasi inti bahasan pada:
1. **Mekanisme 1 — Pemblokiran IP Otomatis (Fail2ban)** (target *action-hook* ke `/threat-logs`, saat ini masih *parsing regex* log).
2. **Mekanisme 2 — Penundaan Bertahap & Penguncian Akun** (jeda dasar 5 dtk, maks 60 dtk, kunci 1 mnt setelah 5 gagal; audit selisih `THRESHOLD_FAILURES = 3` vs `n >= 1`).

Mekanisme 3 (kunci terikat perangkat non-hardware) dan Mekanisme 4 (skor risiko kontekstual heuristik) diposisikan sebagai **pengembangan pasca-implementasi** yang datanya akan ditambahkan setelah sidang skripsi `[BELUM ADA DATA UJI - PASCA SIDANG]`.

---

## 2. KERANGKA EVALUASI (BERBEDA DARI PROPOSAL)
```mermaid
flowchart LR
    A["Audit Kode Aktual<br/>AysheD Security Gateway"] --> B["Fokus Inti: M1 (Fail2ban)<br/>& M2 (Backoff + Lockout)"]
    A --> C["Celah & Roadmap:<br/>M3 (@noble/curves) & M4 (Skor Risiko)"]
    B --> D["Temuan Audit:<br/>regex log vs hook; n>=1 vs 3"]
    D --> E["Eksekusi Uji Pasca-Sidang<br/>[BELUM ADA DATA UJI]"]
    C --> E
    E --> F["Naskah Final JAIC 2027"]
```

---

## 3. TEMUAN AUDIT IMPLEMENTASI SAAT INI

| Aspek | Kondisi di Kode Aktual | Status |
| :--- | :--- | :--- |
| Hashing kata sandi & timing safety | `bcrypt` 12 putaran, `DUMMY_HASH`, `calibrate_bcrypt_time()` di `auth.py` | Terverifikasi di kode |
| Token sesi | JWT `HS256`, masa berlaku 30 menit (`config.py`); belum ada *logout revocation* di server | Terverifikasi di kode (perlu penguatan) |
| M1: Fail2ban -> `/threat-logs` | `GET /admin/threat-logs` masih *regex parsing* `/var/log/fail2ban.log` (`main.py`) | `[BELUM DI KODE]` untuk *action-hook* |
| M2: Penundaan bertahap | `BASE_DELAY_SECONDS = 5`, `MAX_DELAY_SECONDS = 60`, `THRESHOLD_FAILURES = 3` di `config.py`; **tidak dipakai** di `main.py` (aktif sejak `n >= 1`) | Perlu penyelarasan `[PERLU ACC PEMBIMBING]` |
| M2: Penguncian akun | `max_login_attempts = 5`, `lockout_duration_minutes = 1` (`config.py` & `database.py`) | Terverifikasi di kode |
| M3: Kunci terikat perangkat | `expo-secure-store` sudah ada di `mobile/package.json`; `@noble/curves` & verifikasi server belum ada | `[BELUM DI KODE]` (non-hardware) |
| M4: Skor risiko kontekstual | Kolom dasar ada di `login_logs`; logika skor & ambang belum ada | `[BELUM DI KODE]` |

---

## 4. RENCANA HASIL & PEMBAHASAN (PROYEKSI PASCA-SIDANG)

| Mekanisme | Skenario Inti | Data Uji Empiris |
| :--- | :--- | :--- |
| M1 (Fail2ban) | 1 IP, multi-IP, CGNAT | `[BELUM ADA DATA UJI - PASCA SIDANG]` |
| M2 (Backoff & Lockout) | *Brute force*, *password spraying*, *low-and-slow*, *lockout DoS* | `[BELUM ADA DATA UJI - PASCA SIDANG]` |
| M3 (Kunci perangkat non-hardware) | Perangkat tak terdaftar, *replay attack* | `[BELUM ADA DATA UJI - PASCA SIDANG]` |
| M4 (Risiko kontekstual) | Login sah konteks berubah vs login penyerang | `[BELUM ADA DATA UJI - PASCA SIDANG]` |

*Catatan: Angka proyeksi analitis `76,25 detik` pada versi draf sebelumnya **tidak boleh** disajikan sebagai hasil uji empiris. Nilai tersebut hanya merupakan perhitungan matematis teoretis dengan asumsi `t_h = 0,25 s`.*

---

## 5. KESIMPULAN SEMENTARA (DRAFT KERJA)
Naskah kerja ini menegaskan bahwa sebelum pengujian empiris pasca-sidang dijalankan, AysheD Security Gateway memerlukan penyelarasan antara konfigurasi dan implementasi pada Mekanisme 1 (*action-hook* Fail2ban) serta Mekanisme 2 (ambang awal penundaan `3` vs `n >= 1`). Seluruh klaim efektivitas komparatif, nilai FPR, waktu deteksi, $\Delta t$, dan beban server ditunda hingga data eksperimen terkendali tersedia `[BELUM ADA DATA UJI - PASCA SIDANG]`.

---

## 6. AUDIT DAFTAR PUSTAKA
- **Hapus / Tandai:** `Bhatia et al. (2023)` — *Hash and Physical Unclonable Function (PUF)-Based Mutual Authentication Mechanism* (`10.3390/s23146307`) **tidak relevan** karena proyek ini menggunakan `expo-secure-store` + `@noble/curves` (non-hardware, bukan PUF) `[CEK REFERENSI]`.
- **Perlu Verifikasi Primer:** `APJII 2025` dan `Indusface 2026` `[PERLU VERIFIKASI]`.
- **Pertahankan:** Referensi inti CGNAT, Fail2ban, rate limiting, bcrypt, JWT, dan NIST SP 800-63B-4 yang ada pada `paper/referensi.ris`.
