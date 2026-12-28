# Kompatibilitas PadeeL-WeldForge 1.0.1

Tanggal pemeriksaan: **29 Desember 2026**. Target: **Blender 2.82 sampai 5.3.1**.

Nama pengembang pada metadata add-on dan maintainer Extension: **PadeeL**. Versi produk tetap **1.0.1**.

## Hasil pada Blender asli

Semua pemeriksaan berikut dijalankan dengan executable Blender dalam mode background pada Linux x86-64. Paket resmi yang diunduh untuk pengujian tambahan diverifikasi menggunakan checksum SHA256 dari direktori rilis Blender. Blender 4.3.2 menggunakan executable yang tersedia di lingkungan kerja.

| Blender yang dijalankan | Fungsi utama | Grafis/material | Draw workflow | Size/Roll & pembatalan |
|---|---:|---:|---:|---:|
| 2.82a, terlapor `2.82 (sub 7)` | 7/7 lulus | 5/5 lulus | 10/10 lulus | 7/7 lulus |
| 2.93.18 | 7/7 lulus | 5/5 lulus | — | — |
| 3.6.23 | 7/7 lulus | 5/5 lulus | 10/10 lulus | 7/7 lulus |
| 4.2.23 LTS | 7/7 lulus | 5/5 lulus | — | — |
| 4.3.2 | 7/7 lulus | 5/5 lulus | — | — |
| 4.5.18 LTS | 7/7 lulus | 5/5 lulus | — | — |
| 5.3.1 | 7/7 lulus | 5/5 lulus | 10/10 lulus | 7/7 lulus |

Angka menghitung kelompok pemeriksaan pada setiap suite, bukan jumlah seluruh assertion. Tanda **—** berarti suite tambahan tersebut tidak dijalankan pada versi itu. Semua proses di tabel berakhir dengan exit code 0.

### Tujuh kelompok fungsi utama

1. Registrasi awal add-on, metadata, properti RNA, dan enum gaya.
2. Delapan gaya las pada jalur terbuka dan tertutup, geometri manifold, orientasi permukaan/volume, UV, dan material.
3. Curve → Generate → Update → Refresh Source → Path to Curve → Apply → Remove.
4. Selected Edges → Generate dan Refresh Source.
5. Deteksi sambungan dua mesh → Generate dan Refresh Source.
6. Ray cast pada permukaan dengan modifier/transform, referensi Draw, Refresh, serta save/reopen `.blend`.
7. Pelepasan handler/properti dan registrasi kembali.

Suite: `tests/test_cross_version.py`. Kelompok pertama memeriksa registrasi awal, sedangkan kelompok terakhir memastikan siklus teardown dan registrasi berikutnya tetap bersih.

### Lima kelompok grafis/material

- Material milik tiap hasil, Glow on/off dan intensitasnya, serta isolasi material pada data bersama.
- Pemulihan state GPU modern maupun legacy setelah gambar selesai atau terjadi exception.
- Pilihan shader, uniform polyline, dan signature ukuran font BLF lama/baru.
- Lifecycle overlay: jalur tidak berubah saat digambar, error terlihat, dan cleanup berulang aman.
- Keberadaan simbol/API GPU dan BLF pada executable Blender yang diuji.

Material dibuat dengan node Blender asli. State GPU, pemanggilan shader, dan sebagian konteks overlay memakai test double agar dapat diperiksa dalam background. Hasil ini tidak berarti preview telah dirender dan diperiksa secara visual pada semua backend GPU.

Suite: `tests/test_graphics_compat.py`.

### Workflow Draw dan penyesuaian

Sepuluh kasus Draw menguji multi-stroke, celah permukaan, koordinat sidebar, Backspace/C, navigasi, pemulihan setelah stroke invalid, Create → Size → Roll → Commit, pembatalan, Refresh, ekspor Curve, save/reopen, serta cleanup ketika add-on dinonaktifkan.

Tujuh kasus Interaction memeriksa commit/cancel, isolasi mesh/material pada data bersama, nilai panel yang belum diterapkan, perubahan live update yang tertunda, penyesuaian batch relatif, pemulihan seleksi/Edit Mode, dan target yang dihapus.

Geometri, material, BVH, serta penyimpanan memakai Blender asli. Event mouse dan konteks viewport dikendalikan oleh test harness. Pengujian ini bukan rekaman pemakaian mouse fisik di desktop.

Suite: `tests/test_drawing_workflow.py` dan `tests/test_interaction.py`. File `tests/test_integration.py` disertakan sebagai helper dan suite regresi tambahan; suite integration lengkap tidak dijalankan ulang untuk laporan ini.

## Penyesuaian lintas versi

| Bagian | Penyesuaian pada rilis ini |
|---|---|
| Metadata | Minimum add-on klasik 2.82, nama PadeeL-WeldForge, author PadeeL, versi 1.0.1. |
| Pemilihan gaya | Enum statis yang diisi setelah thumbnail tersedia, dengan default TIG yang valid di Blender 2.82. |
| Collection | Traversal collection tanpa bergantung pada API rekursif yang hanya tersedia pada versi lebih baru. |
| Normal permukaan | Menggunakan corner normals pada API baru dan split/loop normals pada API lama. |
| Draw / BVH | Ray cast dan pencarian permukaan memakai jarak terbatas berdasarkan ukuran/posisi sumber; mengatasi hasil ray yang tidak tepat pada executable 5.3.1 saat jarak default digunakan. |
| Overlay | Adapter state GPU modern dan BGL legacy, pemulihan state, polyline dengan lebar melalui uniform pada backend baru, serta laporan error overlay. |
| Font | Penyesuaian signature `blf.size` lama dan baru. |
| Material | Penyesuaian socket Principled BSDF; jalur emission terpisah untuk versi yang belum memiliki socket Emission Strength. |
| Kemasan | Paket klasik serta paket Extension dengan manifest untuk Blender 4.2 ke atas. |

Operator dan identifier data `pws_*` sengaja dipertahankan untuk membaca hasil tersimpan dan menjaga perilaku proyek. Nama-nama internal tersebut tidak mengubah author yang ditampilkan.

## Format instalasi

| Rentang yang disarankan | File |
|---|---|
| Blender 2.82–4.1 | `PadeeL-WeldForge_v1.0.1.zip` |
| Blender 4.2–5.3.1 | `PadeeL-WeldForge_v1.0.1_Extension.zip` |

Format klasik memiliki folder `padeel_weldforge/` dengan `bl_info`. Format Extension memiliki `__init__.py` dan `blender_manifest.toml` pada root ZIP; metadata `bl_info` dihapus hanya dari salinan untuk Extension. Kode fungsional kedua paket berasal dari source yang sama.

## Uji instalasi ZIP

ZIP dipasang melalui installer native Blender dalam direktori konfigurasi terpisah. Pengujian mengimpor salinan yang benar-benar terpasang, memeriksa metadata PadeeL, membuat las dari Curve, menonaktifkan add-on, lalu menghapus instalasinya.

| Format | Blender | Hasil |
|---|---|---:|
| Klasik | 2.82a | 6/6 lulus |
| Klasik | 3.6.23 | 6/6 lulus |
| Klasik | 5.3.1 | 6/6 lulus |
| Extension | 4.2.23 LTS | 6/6 lulus |
| Extension | 5.3.1 | 6/6 lulus |

Enam pemeriksaan meliputi instalasi, aktivasi, metadata, pembuatan las, penonaktifan, dan penghapusan. Format klasik masih berhasil dalam uji 5.3.1; paket Extension tetap menjadi pilihan yang disarankan untuk Blender 4.2 ke atas.

Manifest dan ZIP Extension juga lulus validator native Blender 4.3.2. Struktur arsip, integritas ZIP, dan tautan Markdown lokal diperiksa. Source hasil ekstraksi dapat membangun ulang ketiga format. Kode serta aset paket final diperiksa tetap sama dengan yang diuji; dokumentasi hasil pengujian disinkronkan setelah tes selesai.

Ringkasan hasil yang dapat dibaca mesin tersedia dalam source repository pada `docs/validation_results.json`. Suite instalasi: `tests/test_install_zip.py`.

## Menjalankan ulang pengujian

Dari root source repository, ganti `blender` dengan path executable versi yang ingin diuji:

```bash
blender --background --factory-startup --threads 3 --python-exit-code 1 --python tests/test_cross_version.py
blender --background --factory-startup --threads 3 --python-exit-code 1 --python tests/test_graphics_compat.py
blender --background --factory-startup --threads 3 --python-exit-code 1 --python tests/test_drawing_workflow.py
blender --background --factory-startup --threads 3 --python-exit-code 1 --python tests/test_interaction.py
```

Jalankan suite pada sesi Blender yang terpisah. Gunakan file contoh yang boleh diubah; tes membuat dan menghapus objek untuk memeriksa perilakunya. Script instalasi ZIP tersedia di `tests/test_install_zip.py`; baca argumen dan pengaturan direktori terisolasinya sebelum menjalankan.

## Batas hasil pengujian

- Rentang **2.82–5.3.1** adalah target kompatibilitas. Tidak setiap versi minor/patch di dalam rentang tersebut dijalankan satu per satu.
- Runtime yang dijalankan adalah Linux x86-64. Paket memakai Python dan API Blender tanpa library native tambahan, tetapi Windows, macOS, serta setiap kombinasi driver dan backend GPU belum diuji langsung.
- Pengujian background tidak membuktikan tampilan overlay desktop atau kesamaan visual material antar renderer dan color management.
- Build alpha/beta/eksperimental setelah 5.3.1 belum menjadi target rilis ini.
- Jalur sangat tajam atau las terlalu lebar tetap dapat saling menembus; ubah ukuran atau rapikan jalur. Perubahan sumber yang jauh dari referensi Draw bisa memerlukan stroke baru.

## Referensi Blender

Rilis stabil yang dipakai sebagai batas atas pada tanggal laporan adalah **5.3.1**. Format Extension diperkenalkan pada lini 4.2.

- [Daftar rilis Blender](https://www.blender.org/download/releases/)
- [Direktori resmi Blender 5.3](https://download.blender.org/release/Blender5.3/)
- [Blender Builds — label Stable dan Alpha](https://builder.blender.org/download/daily/)
- [Blender Manual — membuat Extension](https://docs.blender.org/manual/en/4.2/advanced/extensions/getting_started.html)

Catatan asal kode dan lisensi ada di CREDITS.md dan LICENSE. Petunjuk penggunaan ada di PANDUAN_ID.md.
