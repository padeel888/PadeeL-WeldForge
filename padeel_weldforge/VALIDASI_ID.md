# Kompatibilitas PadeeL-WeldForge 1.3.0

Tanggal pemeriksaan: **29 Desember 2026**. Target kompatibilitas: **Blender 2.82–5.3.1**. Dikembangkan dan dikelola oleh **PadeeL**.

## Hasil pengujian

Pengujian memakai executable Blender asli dalam mode background di **Linux x86-64**. Ada **86/86 proses suite yang lulus**, mencakup **659/659 kelompok pemeriksaan**. Semua proses berakhir dengan exit code 0 dan laporan baru; SHA256 modul produksi dicocokkan dengan kode akhir rilis ini.

| Runtime yang dijalankan | Proses suite | Kelompok pemeriksaan |
| --- | ---: | ---: |
| 2.82 (sub 7) | 14/14 | 109/109 |
| 2.93.18 | 11/11 | 83/83 |
| 3.6.23 | 14/14 | 109/109 |
| 4.2.23 LTS | 11/11 | 83/83 |
| 4.3.2 | 11/11 | 83/83 |
| 4.5.18 LTS | 11/11 | 83/83 |
| 5.3.1 | 14/14 | 109/109 |

Angka ini menghitung kelompok pemeriksaan, bukan setiap assertion. Runtime 2.82a melaporkan versi `2.82 (sub 7)`. Pemeriksaan tambahan interaksi lama dijalankan pada 2.82a, 3.6.23, dan 5.3.1. Rincian nama pemeriksaan, build Blender, serta hash kode tersedia di [validation_results.json](https://github.com/padeel888/PadeeL-WeldForge/blob/v1.3.0/docs/validation_results.json).

## Yang diperiksa

| Bagian | Cakupan nyata |
| --- | --- |
| Fungsi lama | Registrasi, sepuluh gaya las pada jalur terbuka/tertutup, material, Curve, Selected Edges, sambungan dua mesh, sumber Draw, save/reopen, dan teardown. |
| Heat Zone | Proyeksi ke permukaan, palet, normal, skala, celah Stitch, trim, kurva kecil, kepemilikan helper, cleanup, dan pemulihan bila pembaruan gagal. |
| Smart Density dan Stitch Weld | Jarak dalam world units, skala nonuniform, sambungan loop, celah fisik, ujung tertutup, variasi, serta batas geometri. |
| Edit Path | Input drag/insert/delete/smooth/extend, BVH asli, proyeksi pada pipa, navigasi, commit/cancel, Ctrl+Z dalam sesi, dan pemulihan data. |
| Preset dan edit banyak weld | Operator simpan/muat/rename/favorit, validasi JSON, konflik nama, pengaturan lama, pilihan kelompok, serta rollback seluruh batch. |
| Preview ringan | Mesh Draft sementara, kualitas akhir, mode Edit, salinan/hapus objek, update material/sumber, kegagalan, serta finalisasi sebelum save/render. |
| Bake dan ekspor | Bake Cycles asli ke empat peta PNG, nilai piksel, Heat Zone feather dan strength, normal, OBJ/MTL, material/UV sumber, pengaturan scene, cleanup, dan folder baru tanpa menimpa ekspor lama. |
| Grafis dan navigasi | Node material asli, API GPU/BLF, pemulihan state, handoff orbit/pan/zoom, beberapa stroke, Size/Roll, dan lifecycle overlay. |

Geometri, BVH, shader, bake, file hasil, dan save/reopen memakai Blender asli. Event viewport dan sebagian state GPU dikendalikan oleh harness, sehingga hasil ini **belum merupakan uji mouse fisik atau seluruh GUI desktop**.

### Detail bake Heat Zone

BaseColor, Roughness, dan Metalness dibake dari mesh sumber serta las. Mask Heat Zone dan nilai warnanya dibake terpisah sebagai field opaque, lalu dicampur dalam ruang linear sebelum PNG ditulis. Cara ini menjaga warna dasar tetap terlihat pada strength parsial dan tepi yang memudar. Normal map memakai geometri sumber/las; lapisan warna tipis tidak menambah relief pada normal map.

Hanya BaseColor mendapat transfer sRGB. Peta data tetap linear, termasuk pada Blender 2.82. Buffer float32 dibaca dan ditulis sekaligus agar komposisi serta ekspor tidak menyalin seluruh gambar berulang kali untuk setiap baris. Keluaran tetap empat PNG; mask dan field sementara dibersihkan. Bila beberapa helper Heat Zone saling bertumpuk, ray bake membaca lapisan paling depan: periksa area pertemuan dan atur lebarnya atau bake bagian terpisah bila diperlukan.

Pemeriksaan tambahan optimasi buffer membandingkan 9.472 komponen float32 dan delapan pasangan PNG pada masing-masing Blender 2.82a, 3.6.23, dan 5.3.1. Hasilnya identik byte demi byte. Cabang fallback Blender 2.82 juga benar-benar dijalankan. Rincian ini disimpan terpisah dari total kelompok matriks utama di JSON laporan; angka waktu di sana hanya mengukur fungsi komposit/penulisan gambar, bukan keseluruhan bake.

## Data dan fitur versi sebelumnya

Sepuluh gaya, tujuh finish, identifier `pws_*`, dan skema metadata lama tetap dibaca. Data yang belum memiliki kontrol baru mendapat nilai default. Mode Fixed Count dengan Stitch dinonaktifkan dibandingkan terhadap keluaran geometri sebelumnya; Smart Density dan Stitch memakai cabang pengaturan baru.

Suite material membandingkan enam finish lama dengan source v1.1.0, total 42 pembandingan node graph pada tujuh runtime. Titanium Heat Tint tetap mengikuti mesh las, sedangkan Heat Zone memperluas warna ke permukaan sumber melalui objek pendamping. Material sumber tetap milik pengguna.

## Paket instalasi

| Blender | Paket yang disarankan |
| --- | --- |
| 2.82–4.1, termasuk **3.6** | `PadeeL-WeldForge_v1.3.0.zip` |
| 4.2–5.3.1 | `PadeeL-WeldForge_v1.3.0_Extension.zip` |

Kedua format berasal dari source yang sama. Paket klasik memiliki folder `padeel_weldforge/` dan `bl_info`; Extension memiliki manifest pada root dan metadata versi di manifest.

Instalasi diuji memakai installer native dengan konfigurasi/scripts terisolasi. Tes memuat salinan yang benar-benar dipasang, memeriksa versi, thumbnail, fitur baru, preset, pembuatan mesh, lalu menonaktifkan dan menghapus instalasi. Total **46/46 kelompok** termasuk validator manifest.

| Format | Runtime | Kelompok pemeriksaan |
| --- | --- | ---: |
| Extension | 4.2.23 LTS | 9/9 |
| Extension | 5.3.1 | 9/9 |
| Validator Extension | 4.3.2 | 1/1 |
| Klasik | 2.82 (sub 7) | 9/9 |
| Klasik | 3.6.23 | 9/9 |
| Klasik | 5.3.1 | 9/9 |

Paket akhir dibangun setelah dokumentasi disinkronkan. Seluruh `.py`, PNG, dan manifest pada installer dicocokkan dengan payload yang diuji. Integritas arsip, tautan Markdown lokal, serta reproduksi ketiga ZIP dari source hasil ekstraksi juga diperiksa sebelum distribusi.

## Preview dan demo

Gambar perbandingan Heat Zone dibuat dari geometri dan material add-on melalui Cycles CPU pada Blender 3.6.23. Demo Heat Zone dibuat dan disimpan dengan Blender 2.82, lalu diperiksa pada 3.6.23 dan 5.3.1. Demo berisi enam weld yang tetap bisa diedit dan tiga lapisan Heat Zone. Foto referensi pengguna tidak dimasukkan sebagai tekstur.

Contoh Game Bake menggunakan target pipa dengan UV, las melingkar dan Stitch, material titanium, serta Heat Zone. Berkas contoh memuat OBJ/MTL, empat peta PNG, manifest, dan petunjuk. Script pembuatnya tersedia pada `tools/build_game_bake_demo.py`; detail visual dan tepi hasil bake diperiksa sebelum contoh dibagikan.

## Menjalankan ulang

Jalankan setiap suite menggunakan executable Blender dalam sesi terpisah. Contoh:

```bash
blender --background --factory-startup --threads 2 --python-exit-code 1 --python /path/ke/repo/tests/test_cross_version.py
blender --background --factory-startup --threads 2 --python-exit-code 1 --python /path/ke/repo/tests/test_game_bake.py
blender --background --factory-startup --threads 2 --python-exit-code 1 --python /path/ke/repo/tests/test_edit_path.py
```

Daftar suite yang dijalankan ada di JSON laporan. Pembandingan finish lama memerlukan argumen tambahan `-- --legacy-materials /path/ke/v1.1.0/padeel_weldforge/materials.py`. Pengujian ZIP harus menggunakan direktori konfigurasi/scripts terisolasi; petunjuknya ada di `tests/test_install_zip.py`.

Bangun paket dari source dengan `python tools/build_release.py --output-dir dist`.

## Batas hasil

- Rentang 2.82–5.3.1 adalah target kompatibilitas; tidak setiap versi minor/patch dijalankan satu per satu.
- Windows, macOS, mouse fisik, dan seluruh kombinasi GPU/driver belum diuji langsung. Pengujian ini berjalan di Linux.
- Tampilan material mengikuti renderer, pencahayaan, dan color management. Periksa dengan Material Preview atau Rendered.
- Heat Zone memerlukan mesh sumber. Setelah bentuk sumber atau posisi relatif sumber kedua berubah, jalankan Refresh Source.
- Edit Path memproyeksikan jalur pada mesh sumber pertama. Jalur pada beberapa permukaan terpisah sebaiknya dibuat sebagai weld terpisah.
- Normal map memberi detail pada shading; siluet mengikuti mesh target. UV tumpang tindih, tikungan tajam, dan ray offset tetap perlu diperiksa pada aset sendiri.
- Bake tidak mengekspor rig, animasi, atau peta emission Hot Metal Glow.
- Versi Blender setelah 5.3.1 belum dicakup oleh hasil ini.

Rujukan: [rilis Blender](https://www.blender.org/download/releases/), [manual Extensions](https://docs.blender.org/manual/en/4.2/advanced/extensions/getting_started.html), dan [Cycles baking](https://docs.blender.org/manual/en/latest/render/cycles/baking.html).
