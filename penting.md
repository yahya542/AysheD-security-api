Rencana yang sudah diterapkan (backend quick fixes) dan langkah lanjutan:

Sudah dikerjakan (kode):
- `config.py`: `SECRET_KEY` wajib dari `.env` (default ditolak, min 32 char); dibuat `.env` lokal dengan secret baru.
- `main.py`: `/auth/users` hanya admin (`get_current_admin`).
- `main.py`: M2 `calculate_delay` diselaraskan dengan `THRESHOLD_FAILURES` (delay mulai setelah threshold).
- `main.py`: ditambah `POST /admin/threat-logs` untuk menerima event Fail2ban action-hook (disimpan in-memory, max 1000).

Langkah lanjutan (butuh keputusan pembimbing / implementasi lanjutan):
1. Kunci scope M1–M2 vs M3–M4, ambang M2 (n≥1 vs n≥3), N runs, bobot/ambang M4.
2. M1: integrasikan action-hook Fail2ban ke endpoint baru (token internal), uji skenario IP/CGNAT.
3. M3 (jika tetap): pasang `@noble/curves`, alur enrollment + nonce + verifikasi signature, dokumentasi non-hardware.
4. M4 (jika tetap): modul scoring heuristik + step-up OTP.
5. Verifikasi referensi APJII 2025 & Indusface 2026.
