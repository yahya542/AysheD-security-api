# EVALUASI KOMPARATIF MEKANISME PERTAHANAN SERANGAN MASUK PAKSA PADA LAYANAN AUTENTIKASI BERGERAK DI BAWAH SKENARIO JARINGAN BERBAGI ALAMAT DAN SERANGAN TERDISTRIBUSI
**(Proposal Skripsi — Hasil Perombakan & Penyelarasan Kode Aktual)**

Oleh:
| Atribut | Keterangan |
| :--- | :--- |
| Nama | Muhammad Yahya Abdullahissalam |
| NPM | 202302000125 |
| Program Studi | Teknik Informatika |

**FAKULTAS TEKNIK UIM — PAMEKASAN — 2026**

---

## HALAMAN REKOMENDASI
- Nama Calon Dosen Pembimbing: `[Nama Calon Dosen Pembimbing]` `[PERLU VERIFIKASI]`
- NIDN Calon Dosen Pembimbing: `[NIDN Calon Dosen Pembimbing]` `[PERLU VERIFIKASI]`
- Ka. Prodi Teknik Informatika: Miftahul Walid, MT — NIDN: `[NIDN Ka. Prodi]` `[PERLU VERIFIKASI]`
- Tanggal Rekomendasi: `………………………… 2026`

---

## BAB I — PENDAHULUAN

### 1.1. Latar Belakang
Transformasi digital menempatkan perangkat bergerak sebagai titik akses utama berbagai layanan informasi dan transaksi. Pada ekosistem aplikasi bergerak, sistem autentikasi terpusat dibutuhkan untuk memverifikasi identitas pengguna sebelum hak akses diberikan [1]. Penelitian ini berfokus pada layanan autentikasi terpusat **AysheD Security Gateway** beserta klien Android yang memproses verifikasi identitas, penerbitan token sesi berbatas waktu (JWT), pengaturan peran (`user`/`admin`), dan pencatatan jejak audit setiap percobaan masuk.

Kondisi ideal menuntut mekanisme pertahanan autentikasi mampu menahan serangan masuk paksa (*brute force*) tanpa mengganggu pengguna sah, serta tidak membocorkan status keberadaan akun melalui pesan kesalahan maupun selisih waktu respons. Akan tetapi, pertahanan konvensional berbasis pemblokiran satu alamat IP mengasumsikan satu alamat IP mewakili satu sumber aktivitas. Di Indonesia, jaringan data seluler umumnya menerapkan *Carrier-Grade NAT* (CGNAT), sehingga satu alamat IP publik dapat dipakai bersama oleh banyak pelanggan sekaligus. Akibatnya, pemblokiran IP tunggal berisiko memutus akses pengguna sah dalam jumlah besar, sedangkan serangan terdistribusi lintas banyak alamat IP dapat menghindari ambang batas deteksi per sumber tunggal [2], [3].

Urgensi konteks tersebut merujuk pada data sekunder:
- Survei APJII 2025 (229,4 juta pengguna internet, penetrasi 80,66%, 83,39% melalui telepon pintar, 74,27% jaringan seluler) [4] `[PERLU VERIFIKASI - lengkapi URL/halaman resmi sumber primer]`.
- Laporan Indusface 2026 (kenaikan serangan 27% tahunan, 9 dari 10 situs mengalami serangan otomatis) [5] `[PERLU VERIFIKASI - lengkapi URL/tautan laporan resmi sumber primer]`.

Penelitian terdahulu cenderung menguji satu mekanisme pertahanan secara terpisah pada layanan web umum [6]–[14]. Oleh karena itu, terdapat kesenjangan evaluasi komparatif beberapa mekanisme pertahanan secara seragam pada satu layanan autentikasi bergerak di bawah simulasi CGNAT dan serangan terdistribusi. Proposal ini merencanakan perancangan, penyelarasan implementasi, dan evaluasi komparatif **empat mekanisme pertahanan** pada AysheD Security Gateway:
1. Pemblokiran IP otomatis (Fail2ban).
2. Penundaan bertahap dan penguncian akun sementara.
3. Kunci kriptografi terikat perangkat (versi sederhana non-hardware).
4. Penilaian risiko kontekstual (heuristik).

Seluruh mekanisme tersebut direncanakan untuk diuji dalam satu lingkungan tertutup secara mandiri maupun gabungan (*ensemble*), menggunakan skenario, dataset/akun uji, jumlah pengulangan (*runs*), dan metrik evaluasi yang seragam. **Tidak ada hasil uji empiris yang diklaim telah selesai pada tahap proposal ini.**

### 1.2. Rumusan Masalah
1. Bagaimana merancang dan memverifikasi penguatan autentikasi pada AysheD Security Gateway guna menutup celah kebocoran status akun dan perbedaan waktu respons ($\Delta t$)?
2. Bagaimana efektivitas pemblokiran IP otomatis (Fail2ban dengan *action-hook* ke `/threat-logs`) serta dampaknya terhadap pengguna sah di balik CGNAT?
3. Bagaimana efektivitas penundaan eksponensial bertahap dan penguncian akun sementara dalam menahan *brute force*, *password spraying*, *low-and-slow*, serta risikonya terhadap *account lockout DoS*?
4. Bagaimana efektivitas kunci terikat perangkat berbasis `expo-secure-store` dan `@noble/curves` (non-hardware) dalam menahan penggunaan kredensial valid dari perangkat tak terdaftar dan *replay attack*?
5. Bagaimana rancangan penilaian risiko kontekstual (heuristik) beserta perbandingan kinerja keempat mekanisme secara mandiri dan gabungan dalam satu lingkungan pengujian seragam?

### 1.3. Batasan Masalah
1. Fokus penelitian pada subsistem autentikasi, pengelolaan identitas, dan pencatatan jejak audit pada AysheD Security Gateway.
2. Klien bergerak dibatasi pada platform Android (Expo/React Native).
3. Mekanisme kunci terikat perangkat **tidak** mengklaim pembuatan, penyimpanan, maupun eksekusi kunci di dalam perangkat keras khusus (*hardware* / TEE / *Secure Enclave* / PUF).
4. Seluruh pengujian dilakukan secara tertutup pada infrastruktur milik peneliti sendiri tanpa mengganggu layanan publik.
5. Penilaian keberhasilan didasarkan pada metrik kuantitatif terukur (serangan tertahan, FPR, waktu deteksi, $\Delta t$, dan beban server), bukan survei persepsi pengguna akhir.

### 1.4. Tujuan dan Manfaat Penelitian
**Tujuan:**
1. Mengaudit dan memperkuat keseragaman pesan kesalahan serta waktu verifikasi akun ($\Delta t$).
2. Merancang dan menguji mekanisme 1 (Fail2ban *action-hook* `[BELUM DI KODE]`) pada skenario 1 IP, multi-IP, dan CGNAT.
3. Menyelaraskan ambang penundaan bertahap (audit `THRESHOLD_FAILURES = 3` vs eksekusi aktual `n >= 1`) dan menguji mekanisme 2 pada skenario *brute force*, *password spraying*, *low-and-slow*, dan *account lockout DoS*.
4. Merancang dan menguji mekanisme 3 (kunci terikat perangkat non-hardware via `expo-secure-store` dan `@noble/curves` `[BELUM DI KODE]`), termasuk alur *enrollment* dan penggantian/pemulihan perangkat.
5. Merancang dan menguji mekanisme 4 (skor risiko kontekstual heuristik `[BELUM DI KODE]`) beserta membandingkan seluruh mekanisme secara mandiri dan gabungan.

---

## BAB II — TINJAUAN PUSTAKA

### 2.1. Landasan Teori (4 Mekanisme Pertahanan)

#### 2.1.1. Pemblokiran IP Otomatis (Fail2ban)
Fail2ban memantau aktivitas gagal login dan memblokir alamat IP sumber setelah melewati ambang batas. Pada rancangan AysheD, integrasi target adalah mengirim *event ban* langsung ke endpoint `/threat-logs` melalui *action-hook* (bukan *parsing regex* berkas `/var/log/fail2ban.log`). Pada kode aktual saat ini (`main.py`), `GET /admin/threat-logs` masih membaca dan melakukan *regex parsing* terhadap berkas log Fail2ban, sehingga integrasi *action-hook* berstatus `[BELUM DI KODE]`.

#### 2.1.2. Penundaan Bertahap dan Penguncian Akun
Berdasarkan `config.py` aktual:
- `BASE_DELAY_SECONDS = 5`
- `MAX_DELAY_SECONDS = 60`
- `THRESHOLD_WINDOW_MINUTES = 15`
- `THRESHOLD_FAILURES = 3`
- `max_login_attempts = 5`
- `lockout_duration_minutes = 1`

**Temuan Audit Kode:** Pada fungsi `calculate_delay(failure_count)` di `main.py`, penundaan eksponensial `5 * 2^(failure_count - 1)` diterapkan sejak `failure_count >= 1`, **bukan** setelah `THRESHOLD_FAILURES = 3`. Selisih ini wajib diklarifikasi dan dikunci sebelum pengujian `[PERLU ACC PEMBIMBING]`.

#### 2.1.3. Kunci Terikat Perangkat (Versi Sederhana Non-Hardware)
Mekanisme ini menggunakan pasangan kunci asimetris untuk memverifikasi kepemilikan perangkat:
- Kunci privat disimpan pada `expo-secure-store` (`mobile/package.json` sudah memuat `expo-secure-store ~57.0.4`).
- Penandatanganan *nonce*/tantangan sekali pakai dilakukan menggunakan pustaka `@noble/curves` `[BELUM DI KODE — belum ada di mobile/package.json]`.
- Kunci publik disimpan dan diverifikasi pada server backend `[BELUM DI KODE]`.
- **Batasan Wajib:** Kunci **tidak** dibuat, disimpan, atau dieksekusi di dalam hardware/TEE/Secure Enclave/PUF. Dokumen ini juga mencakup perancangan alur *enrollment* awal serta mekanisme penggantian/pemulihan perangkat apabila perangkat hilang atau aplikasi dipasang ulang `[PERLU ACC PEMBIMBING]`.

#### 2.1.4. Penilaian Risiko Kontekstual (Heuristik)
Penilaian risiko kontekstual menghitung skor berdasarkan lima atribut konteks login (sebagian atribut seperti `ip_address`, `user_agent`, `device_id`, dan riwayat kegagalan sudah tersedia pada tabel `login_logs` di `database.py`, namun logika skor risiko sendiri berstatus `[BELUM DI KODE]`).

Usulan bobot dan ambang awal beserta rasionalnya `[PERLU ACC PEMBIMBING]`:

| Sinyal Konteks | Usulan Bobot Awal | Rasional |
| :--- | :---: | :--- |
| Perangkat baru (`device_id` belum terdaftar) | +30 | Indikator kuat akses dari luar perangkat tepercaya |
| Perubahan IP (`ip_address` berbeda dari riwayat terakhir) | +15 | Diberi bobot sedang karena IP seluler/CGNAT sering berubah |
| Perubahan `User-Agent` | +15 | Menangkap anomali pergantian klien/skrip otomatis |
| Jam login di luar pola kebiasaan | +10 | Sinyal pendukung berisiko *false positive* rendah |
| Akumulasi kegagalan login terkini | +30 | Menunjukkan indikasi kuat upaya penebakan kredensial |

Usulan ambang keputusan (total skor 0–100) `[PERLU ACC PEMBIMBING]`:
- **Skor 0–39 (Rendah):** Izinkan login.
- **Skor 40–69 (Sedang):** Wajibkan verifikasi tambahan (*step-up*).
- **Skor ≥ 70 (Tinggi):** Tolak sementara dan catat sebagai anomali.

### 2.2. Penelitian Terdahulu & Catatan Referensi
Referensi terkait CGNAT, pembatasan laju, Fail2ban, hashing adaptif bcrypt, JWT, dan NIST SP 800-63B-4 tetap dipertahankan sesuai `paper/referensi.ris`.
- **Catatan Penting Referensi [15]:** `Bhatia et al. (2023)` tentang *Physical Unclonable Function (PUF)* **tidak relevan** dengan rancangan kunci terikat perangkat berbasis `expo-secure-store` dan `@noble/curves` (non-hardware). Referensi ini ditandai untuk **dihapus atau diganti** pada revisi akhir `[CEK REFERENSI]`.

---

## BAB III — METODE PENELITIAN (PEROMBAKAN UTAMA)

### 3.1. Waktu dan Tempat Penelitian
Direncanakan Januari–Juni 2027 di lingkungan uji tertutup milik peneliti dan Program Studi Teknik Informatika FT-UIM, Pamekasan `[PERLU ACC PEMBIMBING]`.

### 3.2. Alat, Bahan, dan Status Implementasi Kode
Status aktual komponen sistem AysheD Security Gateway:
- **Sudah Ada di Kode:** FastAPI backend (`main.py`), `bcrypt` (12 putaran) + `DUMMY_HASH` + kalibrasi waktu (`auth.py`), JWT `HS256` 30 menit (`config.py`), tabel `users`, `login_logs`, `account_locks` (`database.py`), `expo-secure-store ~57.0.4` (`mobile/package.json`), dan endpoint `GET /admin/threat-logs` berbasis *parsing regex*.
- **Belum Ada di Kode `[BELUM DI KODE]`:**
  1. Integrasi Fail2ban *action-hook* ke `POST /threat-logs`.
  2. Pustaka `@noble/curves`, *endpoint* *challenge/nonce*, *enrollment* perangkat, dan verifikasi tanda tangan di server.
  3. Modul skor risiko kontekstual (heuristik).
  4. *Endpoint* pencabutan token (*logout blacklist/revocation*) di sisi server.
  5. Penyelarasan ambang `THRESHOLD_FAILURES = 3` vs eksekusi `failure_count >= 1`.

### 3.3. Matriks Skenario Uji Seragam
Seluruh pengujian dijalankan pada **dataset akun uji, spesifikasi server, lingkungan jaringan tertutup, dan jumlah pengulangan (`runs`) yang sama** `[PERLU ACC PEMBIMBING — usulan awal: 5–10 runs per skenario]`.

| Kode | Mekanisme yang Diuji | Skenario Uji | Dataset / Akun Uji | Jumlah Runs | Metrik Utama |
| :--- | :--- | :--- | :--- | :---: | :--- |
| M1-A | Fail2ban (*action-hook*) | Serangan 1 IP tunggal | Akun uji tetap | *N* `[ACC]` | Serangan tertahan, waktu deteksi, beban server |
| M1-B | Fail2ban (*action-hook*) | Serangan multi-IP (terdistribusi) | Akun uji tetap | *N* `[ACC]` | Serangan tertahan, waktu deteksi, beban server |
| M1-C | Fail2ban (*action-hook*) | Pengguna sah di balik CGNAT (IP sama) | Akun uji sah + penyerang | *N* `[ACC]` | FPR, serangan tertahan |
| M2-A | Penundaan & kunci akun | *Brute force* 1 akun | Akun uji tetap | *N* `[ACC]` | Serangan tertahan, waktu deteksi, $\Delta t$ |
| M2-B | Penundaan & kunci akun | *Password spraying* banyak akun | Kumpulan akun uji | *N* `[ACC]` | Serangan tertahan, waktu deteksi |
| M2-C | Penundaan & kunci akun | *Low-and-slow* (di bawah jendela 15 mnt) | Akun uji tetap | *N* `[ACC]` | Serangan tertahan, waktu deteksi |
| M2-D | Penundaan & kunci akun | *Account lockout DoS* (sengaja kunci korban) | Akun uji korban | *N* `[ACC]` | FPR / durasi gangguan korban |
| M3-A | Kunci terikat perangkat | Kredensial valid dari perangkat tak terdaftar | Akun terdaftar | *N* `[ACC]` | Serangan tertahan, waktu deteksi |
| M3-B | Kunci terikat perangkat | *Replay attack* (tanda tangan *nonce* lama) | Akun terdaftar | *N* `[ACC]` | Serangan tertahan, waktu deteksi |
| M4-A | Risiko kontekstual | Login sah dengan konteks berubah (mis. IP baru) | Akun uji sah | *N* `[ACC]` | FPR, beban server |
| M4-B | Risiko kontekstual | Login penyerang (multi-anomali) | Akun uji korban | *N* `[ACC]` | Serangan tertahan, waktu deteksi |
| E-ALL | Gabungan (*Ensemble*) | Pengulangan skenario utama M1–M4 terintegrasi | Dataset seragam | *N* `[ACC]` | Seluruh 5 metrik seragam |

### 3.4. Metrik Evaluasi Seragam
1. **Serangan tertahan** (rasio percobaan serangan yang berhasil ditolak/dibatasi).
2. **False Positive Rate (FPR)**: $\text{FPR} = \frac{FP}{FP + TN} \times 100\%$.
3. **Waktu deteksi** (detik dari awal serangan hingga aksi mitigasi aktif).
4. **Selisih waktu respons ($\Delta t$)**: $|\bar{t}_{\text{terdaftar}} - \bar{t}_{\text{tidak terdaftar}}|$.
5. **Beban server** (penggunaan CPU dan memori selama eksekusi skenario uji, dipantau via `/admin/health`).

### 3.5. Rencana Pengujian Mandiri vs. Gabungan
- **Tahap Mandiri:** Setiap mekanisme (M1, M2, M3, M4) diuji terpisah dengan mekanisme lain dinonaktifkan agar kontribusi dan kelemahan masing-masing dapat diukur secara murni.
- **Tahap Gabungan (*Ensemble*):** Seluruh mekanisme diaktifkan bersamaan pada skenario uji yang sama untuk menilai efektivitas pertahanan berlapis, interaksi antar-ambang, dan tambahan beban server.

---

## DAFTAR PUSTAKA (RINGKASAN AUDIT)
Mengacu pada `paper/referensi.ris` (20 entri) ditambah `[4] APJII 2025 [PERLU VERIFIKASI]` dan `[5] Indusface 2026 [PERLU VERIFIKASI]`.
- Entri `Bhatia et al. (2023)` (PUF, DOI: `10.3390/s23146307`) ditandai `[CEK REFERENSI - tidak relevan dengan @noble/curves non-hardware]`.
