# TAUT-040: Riset Job Provider & Batas Kepatuhan Legal (`bertaut`)

## Tujuan
Menjamin fitur **Discover Jobs** pada `bertaut` hanya menampilkan lowongan dari sumber yang mengizinkan pencarian, caching terbatas, atribusi sumber, dan tautan apply langsung ke halaman asli (Blueprint §9).

## Aturan Kepatuhan Utama
1. **Dilarang scraping tanpa izin** (khususnya LinkedIn, portal lowongan tertutup, atau bypass anti-bot/login).
2. **Atribusi & Link-out Wajib**: setiap listing wajib menyimpan `provider_id`, `external_job_id`, `canonical_url`, `fetched_at`, `last_seen_at`, dan `expires_at`.
3. **Integritas Data**: jangan pernah mengarang gaji, lokasi, senioritas, atau tanggal terbit jika tidak disediakan oleh sumber.
4. **Degradasi Rapi**: jika provider tidak tersedia atau syarat API belum disetujui, aplikasi tetap berjalan menggunakan adapter mock/fixture untuk pengembangan, ditambah fallback link-out pencarian eksternal dan tempel JD manual.

## Status Keputusan Provider Saat Ini
- **Status**: `MockIndonesiaJobProvider` aktif untuk pengembangan & pengujian P1 (`adapter_key="mock_indonesia"`).
- **Kandidat Provider Produksi untuk Evaluasi Legal Berikutnya**:
  - **Remotive / Arbeitnow / Adzuna** (remote/internasional; cek batas rate limit & syarat atribusi).
  - **Aggregator/Mitra Lokal Indonesia** (membutuhkan perjanjian akses API tertulis sebelum diaktifkan di produksi).
- **Secrets**: kunci API provider produksi wajib disimpan di environment/secret manager, bukan di database atau frontend.
