# PadeeL-WeldForge v1.1.0

Dua model las baru untuk menambah pilihan detail pada pipa, rangka, mesin, dan prop industrial:

- **Smooth Bead** — tonjolan membulat yang menyatu, peralihan lembut, dan tepi sedikit berombak.
- **Stacked Dimes** — sisik C yang bertumpuk rapat, dengan alur belakang yang lebih tegas.
- **Polished Steel** — finish logam netral mengilap untuk memperjelas bentuk las.

Sekarang tersedia **10 gaya las dan 6 finish material**. Kedua gaya baru memiliki thumbnail hasil render Blender dan tetap mendukung jalur terbuka, loop, pengaturan ukuran/pola, serta pengeditan prosedural. Saat mengganti gaya, Width, Height, Length, Roll, Seed, Quality, taper, dan material yang sudah diatur tetap dipertahankan. Pilih **Material → Finish → Polished Steel** secara terpisah untuk mencoba finish baru.

## Pilih ZIP sesuai Blender

| Blender | File |
|---|---|
| **2.82–4.1**, termasuk **3.6** | `PadeeL-WeldForge_v1.1.0.zip` |
| **4.2–5.3.1** | `PadeeL-WeldForge_v1.1.0_Extension.zip` |
| Source untuk pengembangan | `PadeeL-WeldForge_GitHub_Source_v1.1.0.zip` |

ZIP instalasi tidak perlu diekstrak. Nonaktifkan versi sebelumnya, pasang satu format yang sesuai, lalu restart Blender. `SHA256SUMS.txt` tersedia untuk memeriksa keutuhan berkas unduhan.

## Acuan bentuk

Model baru adalah rekonstruksi visual dari dua gambar, bukan salinan mesh asli. Kecocokan 100% tidak dapat dipastikan dari gambar saja. Ukuran, kerapatan pola, material, kamera, dan cahaya tetap bisa disesuaikan dengan kebutuhan scene.

Panduan lengkap tersedia di `docs/MODEL_BARU_ID.md`. Hasil pengujian pada executable Blender asli dan batas pengujiannya dicatat di `docs/COMPATIBILITY_ID.md` serta `docs/validation_results.json`. Source menyertakan script untuk membuat ulang render dan scene contoh.

**Pengembang dan pengelola: PadeeL.** Atribusi sumber awal tetap tercatat di `CREDITS.md`. Lisensi: **GPL-3.0-or-later**.

- [Profil Discord PadeeL](https://discord.com/users/1153742490659205220)
- [Server Discord](https://discord.gg/FUQxM5mER6)
