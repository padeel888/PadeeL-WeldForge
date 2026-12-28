# Kompatibilitas PadeeL-WeldForge 1.1.0

Tanggal pemeriksaan: **29 Desember 2026**. Target: **Blender 2.82–5.3.1**. Metadata pengembang dan maintainer Extension: **PadeeL**.

## Hasil fungsi utama

Pemeriksaan rilis ini dijalankan pada executable Blender asli dalam mode background di Linux x86-64. Angka di tabel menghitung kelompok pemeriksaan, bukan seluruh assertion.

| Blender yang dijalankan | Fungsi utama, 10 gaya | Grafis/material | Preset & penyimpanan | Geometri dua model baru |
|---|---:|---:|---:|---|
| 2.82a, terlapor `2.82 (sub 7)` | 7/7 lulus | 5/5 lulus | 4/4 lulus | Lulus |
| 2.93.18 | 7/7 lulus | 5/5 lulus | — | Melalui suite utama |
| 3.6.23 | 7/7 lulus | 5/5 lulus | 4/4 lulus | Lulus |
| 4.2.23 LTS | 7/7 lulus | 5/5 lulus | — | Melalui suite utama |
| 4.3.2 | 7/7 lulus | 5/5 lulus | — | Melalui suite utama |
| 4.5.18 LTS | 7/7 lulus | 5/5 lulus | — | Melalui suite utama |
| 5.3.1 | 7/7 lulus | 5/5 lulus | 4/4 lulus | Lulus |

Seluruh proses di tabel berakhir dengan exit code 0. Tanda **—** berarti suite tambahan itu tidak dijalankan pada runtime tersebut. Suite utama tetap membuat kedua model baru pada seluruh tujuh runtime.

### Fungsi utama: 7 kelompok per runtime

Suite `tests/test_cross_version.py` memeriksa:

1. Registrasi, metadata, properti RNA, default TIG, serta 10 identifier gaya yang stabil.
2. Sepuluh gaya pada jalur terbuka dan tertutup: geometri manifold, orientasi, UV, dan node material.
3. Curve → Generate → Update → Refresh Source → Path to Curve → Apply → Remove.
4. Selected Edges → Generate dan Refresh Source.
5. Deteksi sambungan dua mesh → Generate dan Refresh Source.
6. Ray cast pada permukaan dengan modifier/transform, referensi Draw, Refresh, serta save/reopen `.blend`.
7. Pelepasan handler/properti dan registrasi kembali.

Suite utama memakai kepadatan ringan untuk memeriksa banyak alur. Kepadatan preset baru yang sebenarnya diperiksa dalam suite khusus berikut.

### Geometri Smooth Bead dan Stacked Dimes

Suite `tests/test_reference_geometry.py` dijalankan pada **2.82a, 3.6.23, dan 5.3.1**, setelah bentuk akhir disetujui melalui pemeriksaan render. Setiap runtime meluluskan:

- **10 kasus mesh:** kedua gaya pada jalur terbuka/loop, preset final 32/144 pada Balanced dalam dua jenis jalur, dan stress test High dengan 400 pengulangan.
- **2 kelompok kontrol:** ukuran, kerapatan, spacing, profile, variasi/seed, normal offset, roll, flip, dan taper.
- **1 kelompok periodisitas:** profil dan loop tidak memerlukan potongan sambungan tambahan.
- **16 perbandingan legacy:** delapan gaya v1.0.1 pada jalur terbuka dan loop dibandingkan dengan source v1.0.1.

Pemeriksaan mesh mencakup manifold, satu komponen yang tersambung, orientasi volume keluar, bidang yang tidak degenerat, UV yang valid, serta batas vertex. Perbandingan legacy menghasilkan vertex, urutan/topologi face, UV, dan smoothing flag yang identik pada kasus yang diuji. Fungsi generator lama tetap dipertahankan.

| Preset Balanced | Jalur terbuka | Loop |
|---|---:|---:|
| Smooth Bead, 32 ripple | 18.458 vertex | 18.432 vertex |
| Stacked Dimes, 144 ripple | 138.266 vertex | 138.240 vertex |

Angka tersebut berasal dari fixture jalur pengujian; jumlah sampel sumber dapat memengaruhi geometri. Stress test menghasilkan 172.800 vertex, masih di bawah batas mesh dasar 180.000. Modifier Subdivision dapat menambah geometri di atas batas mesh dasar.

### Preset dan data tersimpan

Suite `tests/test_reference_presets.py` meluluskan empat kelompok per runtime pada **2.82a, 3.6.23, dan 5.3.1**:

- Pemilihan model baru memakai default 32/144 sambil mempertahankan ukuran, panjang, orientasi, seed, quality, taper, dan material.
- Polished Steel dipilih secara eksplisit; perilaku lima finish lama tetap dipertahankan.
- Identifier numerik gaya/material lama serta pengaturan khusus dua model baru tetap terbaca sesudah save/reopen `.blend`.
- Registrasi ulang mempertahankan data; scene baru tetap memakai TIG sebagai default.

Delapan style ID lama tetap 0–7; Smooth Bead dan Stacked Dimes ditambahkan sebagai 8 dan 9. Lima finish lama tetap pada urutannya; Polished Steel ditambahkan di akhir. Identifier data `pws_*` dipertahankan.

### Grafis, Draw, dan penyesuaian

Suite `tests/test_graphics_compat.py` meluluskan **5 kelompok pada masing-masing tujuh runtime**: node material dan Glow, isolasi material, pemulihan state GPU, pilihan shader/polyline, signature BLF, serta lifecycle overlay. Node material memakai datablock Blender asli; sebagian pemanggilan grafis memakai adapter terkontrol agar dapat diperiksa dalam background.

Pada rilis ini, `tests/test_drawing_workflow.py` juga diulang di **3.6.23** dengan **10/10 kasus lulus**, dan `tests/test_interaction.py` dengan **7/7 kasus lulus**. Kasus mencakup multi-stroke, celah permukaan, navigasi, pembatalan, Size/Roll, data bersama, pending live update, save/reopen, dan cleanup. Event mouse serta konteks layar disimulasikan; ini bukan rekaman penggunaan mouse fisik.

Pengujian v1.0.1 sebelumnya tersedia pada tag rilis tersebut. Angka di halaman ini hanya menyatakan suite yang dijalankan ulang untuk source v1.1.0; suite integration lengkap tidak diulang.

## Instalasi paket

| Blender | Paket yang disarankan |
|---|---|
| 2.82–4.1, termasuk 3.6 | `PadeeL-WeldForge_v1.1.0.zip` |
| 4.2–5.3.1 | `PadeeL-WeldForge_v1.1.0_Extension.zip` |

Paket klasik memiliki folder `padeel_weldforge/` dan metadata `bl_info`. Paket Extension menempatkan `__init__.py` serta `blender_manifest.toml` pada root ZIP. Kode fungsional berasal dari source yang sama; `bl_info` dihapus hanya pada salinan Extension.

ZIP dipasang melalui installer native Blender dengan konfigurasi dan folder scripts terisolasi. Pengujian mengimpor salinan yang benar-benar terpasang, memeriksa metadata 1.1.0 serta dua thumbnail 320 × 320, membuat TIG dan kedua model baru, lalu menonaktifkan dan menghapus instalasinya.

| Format | Blender | Hasil |
|---|---|---:|
| Klasik | 2.82a | 6/6 lulus |
| Klasik | 3.6.23 | 6/6 lulus |
| Klasik | 5.3.1 | 6/6 lulus |
| Extension | 4.2.23 LTS | 6/6 lulus |
| Extension | 5.3.1 | 6/6 lulus |

Keenam kelompok meliputi instalasi, aktivasi, metadata/thumbnail, pembuatan las, penonaktifan, dan penghapusan. Validator Extension native pada Blender 4.3.2 juga lulus. Format klasik masih bekerja pada uji 5.3.1; Extension tetap pilihan yang disarankan untuk Blender 4.2 ke atas.

Laporan disinkronkan setelah tes, lalu paket dibangun ulang. Byte kode, ikon, gambar showcase, dan manifest dibandingkan dengan paket yang diuji untuk memastikan pembaruan dokumen tidak mengubah isi fungsional. Integritas ZIP, tautan Markdown lokal, dan kemampuan membangun ulang paket dari source hasil ekstraksi juga diperiksa.

## Render dan file contoh

Preview dan dua thumbnail baru dirender dari mesh add-on melalui Cycles pada Blender 3.6.23. Scene menggunakan material serta lampu yang tersimpan dalam file, tanpa mengambil HDRI atau mesh referensi dari luar. Pemeriksaan clay dipakai untuk melihat bentuk tanpa bergantung pada kilap logam.

Acuan hanya dua gambar; hasilnya merupakan rekonstruksi visual dan tidak diklaim identik 100% dengan mesh asli yang tidak tersedia. Script pembuat scene ada di `tools/render_reference_models.py`. Pemeriksaan file demo tersedia di `tools/verify_reference_demo.py`.

File contoh dibuat langsung pada **Blender 2.82** dan berhasil dibuka serta diedit pada **3.6.23 dan 5.3.1**. Delapan objek las contoh mempertahankan sumber Curve, normal jalur, serta pengaturan. Pada kedua model referensi, pengubahan Width dan jumlah ripple mengubah mesh; pengembalian nilai semula menghasilkan geometri yang deterministik. Uji tidak menyimpan perubahan kembali ke file demo.

## Menjalankan ulang

Dari root source repository, ganti `blender` dengan executable versi yang ingin diuji:

```bash
blender --background --factory-startup --threads 3 --python-exit-code 1 --python tests/test_cross_version.py
blender --background --factory-startup --threads 3 --python-exit-code 1 --python tests/test_reference_geometry.py
blender --background --factory-startup --threads 3 --python-exit-code 1 --python tests/test_reference_presets.py
blender --background --factory-startup --threads 3 --python-exit-code 1 --python tests/test_graphics_compat.py
blender --background --factory-startup --threads 3 --python-exit-code 1 --python tests/test_drawing_workflow.py
blender --background --factory-startup --threads 3 --python-exit-code 1 --python tests/test_interaction.py
```

Jalankan masing-masing suite dalam sesi Blender terpisah. Perbandingan exact terhadap versi lama membutuhkan source v1.0.1 melalui argumen `-- --legacy /path/ke/v1.0.1/padeel_weldforge/geometry.py`. Baca argumen `tests/test_install_zip.py` sebelum menjalankan uji instalasi; gunakan direktori konfigurasi dan script yang terisolasi.

Ringkasan yang dapat dibaca mesin ada di `docs/validation_results.json`. Paket dibangun dengan `python tools/build_release.py --output-dir dist`.

## Batas pengujian

- Rentang **2.82–5.3.1** adalah target kompatibilitas. Tidak setiap minor/patch dalam rentang tersebut dijalankan satu per satu.
- Runtime pengujian adalah **Linux x86-64**. Windows, macOS, serta seluruh kombinasi GPU/driver belum diuji langsung.
- Render contoh berasal dari Cycles pada 3.6.23. Hasil warna, highlight, dan overlay desktop tidak dijamin identik di semua renderer atau versi Blender.
- Build alpha/beta/eksperimental setelah 5.3.1 belum menjadi target rilis ini.
- Jalur yang sangat tajam atau las yang terlalu lebar dapat membuat mesh saling menembus. Kurangi ukuran atau rapikan sumber.

## Referensi Blender

Batas atas rilis stabil pada tanggal pemeriksaan adalah **5.3.1**. Format Extension tersedia mulai lini **4.2**.

- [Daftar rilis Blender](https://www.blender.org/download/releases/)
- [Direktori resmi Blender 5.3](https://download.blender.org/release/Blender5.3/)
- [Blender Builds](https://builder.blender.org/download/daily/)
- [Blender Manual — membuat Extension](https://docs.blender.org/manual/en/4.2/advanced/extensions/getting_started.html)

Atribusi sumber awal ada di CREDITS.md. Teks lisensi ada di LICENSE. Panduan pemakaian ada di PANDUAN_ID.md dan docs/MODEL_BARU_ID.md dalam paket instalasi.
