# PadeeL-WeldForge v1.2.0

Rilis ini menambahkan **Titanium Heat Tint** dan memperbaiki navigasi saat menggambar las.

## Yang baru

- **Titanium Heat Tint:** finish logam dengan pita emas, ungu, biru, dan cyan yang mengikuti mesh las. Tersedia kontrol **Band Width** dan **Color Variation**, selain Heat Tint, Roughness, serta Micro Detail.
- **Navigasi saat Draw Weld:** gunakan MMB untuk orbit, Shift+MMB untuk pan, serta roda mouse atau Ctrl+MMB untuk zoom. Sesi gambar tetap terbuka dan stroke yang sudah selesai tetap tersimpan.
- **Pemulihan setelah navigasi:** klik gambar berikutnya dapat melanjutkan sesi walaupun operator navigasi Blender menangani pelepasan tombol mouse lebih dahulu.
- **Petunjuk lebih jelas:** kontrol Orbit/Pan/Zoom ditampilkan pada header, status bar, overlay, dan Draw Settings.

Sekarang tersedia **10 gaya las dan 7 finish material**. Enam finish sebelumnya tetap tersedia dengan urutan dan perilaku yang sama. Material titanium bekerja pada objek las; finishing badan pipa tetap mengikuti material objek pipanya.

## Pilih paket

| Blender | ZIP |
|---|---|
| **2.82–4.1**, termasuk **3.6** | `PadeeL-WeldForge_v1.2.0.zip` |
| **4.2–5.3.1** | `PadeeL-WeldForge_v1.2.0_Extension.zip` |
| Source untuk pengembangan | `PadeeL-WeldForge_GitHub_Source_v1.2.0.zip` |

ZIP instalasi tidak perlu diekstrak. Nonaktifkan instalasi sebelumnya, pasang satu format yang sesuai, lalu restart Blender. Berkas `SHA256SUMS.txt` tersedia untuk memeriksa keutuhan unduhan.

Panduan penggunaan ada di `docs/TITANIUM_DAN_NAVIGASI_ID.md`. Preview dibuat dari material dan mesh add-on di Blender. Source menyertakan generator demo dan pengujian; hasil serta batas pengujian dicatat dalam `docs/COMPATIBILITY_ID.md`.

**Pengembang dan pengelola: PadeeL.** Kredit sumber awal tetap tercatat di `CREDITS.md`. Lisensi: **GPL-3.0-or-later**.

- [Profil Discord PadeeL](https://discord.com/users/1153742490659205220)
- [Server Discord](https://discord.gg/FUQxM5mER6)
