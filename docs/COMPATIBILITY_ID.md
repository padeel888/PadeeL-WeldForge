# Kompatibilitas PadeeL-WeldForge 1.2.0

Tanggal pemeriksaan: **29 Desember 2026**. Target: **Blender 2.82–5.3.1**. Pengembang dan maintainer: **PadeeL**.

## Pengujian pada Blender asli

Rilis ini diuji menggunakan executable Blender dalam mode background di **Linux x86-64**. Angka berikut menghitung kelompok pemeriksaan, bukan setiap assertion di dalamnya.

| Runtime | Fungsi utama | Grafis/material | Titanium Heat Tint |
|---|---:|---:|---:|
| 2.82a, terlapor `2.82 (sub 7)` | 7/7 lulus | 5/5 lulus | 5/5 lulus |
| 2.93.18 | 7/7 lulus | 5/5 lulus | 5/5 lulus |
| 3.6.23 | 7/7 lulus | 5/5 lulus | 5/5 lulus |
| 4.2.23 LTS | 7/7 lulus | 5/5 lulus | 5/5 lulus |
| 4.3.2 | 7/7 lulus | 5/5 lulus | 5/5 lulus |
| 4.5.18 LTS | 7/7 lulus | 5/5 lulus | 5/5 lulus |
| 5.3.1 | 7/7 lulus | 5/5 lulus | 5/5 lulus |

Seluruh proses di tabel berakhir dengan **exit code 0**. Ketujuh runtime menjalankan material titanium baru, bukan hanya enam finish sebelumnya.

### Fungsi utama

`tests/test_cross_version.py` memeriksa registrasi/RNA; sepuluh gaya pada jalur terbuka dan tertutup; manifold, orientasi, UV, dan material; Curve → Generate → Update → Refresh → Export → Apply → Remove; Selected Edges; sambungan dua mesh; referensi permukaan/Draw dengan modifier dan transform; save/reopen `.blend`; serta teardown dan registrasi ulang.

`tests/test_graphics_compat.py` memeriksa node material, Glow, isolasi material pada data bersama, pemulihan state GPU, shader/polyline, signature BLF, lifecycle overlay, dan keberadaan API grafis. Material memakai datablock Blender asli. Sebagian state GPU serta pemanggilan overlay memakai adapter terkontrol agar bisa diuji dalam background.

### Material titanium

`tests/test_titanium_material.py` meluluskan lima kelompok pada tiap runtime:

1. Preset Titanium ditambahkan pada ID6; enam ID sebelumnya tetap stabil, nilai default/callback sesuai, serta perubahan ukuran tidak terjadi saat memilih finish.
2. Node titanium, lebar pita, variasi, roughness, micro detail, dan Glow bekerja sesuai kontrol; Heat Tint 0 kembali ke Base Color.
3. Node graph keenam finish sebelumnya dibandingkan dengan source v1.1.0 dan tetap identik.
4. Material milik pengguna dan material yang dipakai bersama tetap terisolasi saat diperbarui.
5. Update material mempertahankan mesh, dan pengaturan/material titanium tetap terbaca sesudah save/reopen `.blend`.

Terdapat **42 pembandingan node graph finish lama** pada tujuh runtime. Semuanya identik pada kasus uji tersebut. Cabang pembentukan material lama dipertahankan; Titanium memakai cabang tersendiri.

Warna titanium mengikuti UV `PWS_Heat` dari mesh las. Koordinat variasi memakai pemetaan periodik sehingga ujung U=0 dan U=1 bertemu pada loop. Material ini adalah pengaturan visual, bukan simulasi temperatur atau ketebalan oksida. Material badan pipa tidak diganti oleh pemilihan finish las.

## Navigasi Draw Weld dan Size/Roll

| Runtime | Navigasi baru | Draw workflow | Interaction / Size–Roll |
|---|---:|---:|---:|
| 2.82a | 9/9 lulus | 10/10 lulus | 7/7 lulus |
| 3.6.23 | 9/9 lulus | 10/10 lulus | 7/7 lulus |
| 5.3.1 | 9/9 lulus | 10/10 lulus | 7/7 lulus |

Total kelompok pada bagian ini: **78/78**, seluruh exit code 0.

`tests/test_draw_navigation.py` mencakup orbit/pan/zoom; stroke yang selesai tetap tersimpan; pemulihan ketika release navigasi dikonsumsi Blender; previous-event metadata bila tersedia; gesture/tombol tampilan; emulasi numpad sesuai preferensi; ray memakai keadaan view terbaru; loop/sidebar; kehilangan fokus; serta pemulihan Size/Roll setelah navigasi.

`tests/test_drawing_workflow.py` dan `tests/test_interaction.py` memeriksa multi-stroke, celah permukaan, Backspace/C, navigasi, stroke invalid, commit/cancel, data bersama, pending live update, pemulihan seleksi/Edit Mode, Refresh, ekspor Curve, save/reopen, serta cleanup.

BVH, ray permukaan, mesh, material, dan file `.blend` memakai Blender asli. Event dan konteks viewport dikendalikan oleh harness. Hasil ini **bukan pengujian mouse fisik atau seluruh tampilan GUI desktop**.

### Alasan perbaikan handoff

Operator navigasi native dapat menangani pelepasan tombol sebelum sesi Draw menerimanya. Versi sebelumnya menunggu release itu untuk mengakhiri status navigasi. Versi 1.2.0 dapat pulih dari metadata event sebelumnya bila tersedia, atau dari klik menggambar baru pada Blender lama. Stroke aktif diselesaikan sebelum navigasi agar gerakan view tidak menjadi goresan.

Flag `BLOCKING` tetap dipertahankan. Source resmi Blender menunjukkan bahwa flag tersebut mengatur cursor grab ketika operator dimulai, sedangkan hasil modal `PASS_THROUGH` tetap meneruskan pemrosesan event. Pemeriksaan source dilakukan pada implementasi window manager resmi, termasuk [Blender 3.6.23](https://github.com/blender/blender/blob/v3.6.23/source/blender/windowmanager/intern/wm_event_system.cc).

## Geometri dan data lama

`geometry.py` dan kesepuluh PNG gaya las sama byte-for-byte dengan source v1.1.0. Tidak ada perubahan bentuk pada generator rilis ini. Suite utama tetap membangun sepuluh gaya pada seluruh tujuh runtime.

Pengujian khusus geometri serta preset dua model dari 1.1.0 masih disertakan untuk dijalankan ulang, tetapi tidak dihitung sebagai suite yang diulang dalam laporan 1.2.0 ini. Bukti lengkap pengujian 1.1.0 tersedia pada tag rilis tersebut.

Dua kontrol titanium ditambahkan ke daftar pengaturan material tersimpan. Identifier gaya, enam identifier finish sebelumnya, skema data, serta `pws_*` dipertahankan. Kontrol baru memakai nilai default ketika tidak ditemukan pada data lama.

## Paket instalasi

| Blender | Paket yang disarankan |
|---|---|
| 2.82–4.1, termasuk 3.6 | `PadeeL-WeldForge_v1.2.0.zip` |
| 4.2–5.3.1 | `PadeeL-WeldForge_v1.2.0_Extension.zip` |

Kedua paket berasal dari source fungsional yang sama. ZIP klasik memiliki folder `padeel_weldforge/` dan metadata `bl_info`. ZIP Extension menempatkan modul serta manifest pada root; `bl_info` dihapus hanya dari salinan Extension.

Paket dipasang menggunakan installer native Blender dengan konfigurasi serta scripts terisolasi. Test memuat salinan yang benar-benar terpasang, memeriksa metadata 1.2.0, sepuluh gaya dan tujuh finish, memuat thumbnail, lalu membuat las termasuk Titanium Heat Tint. Instalasi kemudian dinonaktifkan dan dihapus.

| Format | Runtime | Hasil |
|---|---|---:|
| Klasik | 2.82a | 6/6 lulus |
| Klasik | 3.6.23 | 6/6 lulus |
| Klasik | 5.3.1 | 6/6 lulus |
| Extension | 4.2.23 LTS | 6/6 lulus |
| Extension | 5.3.1 | 6/6 lulus |

Validator Extension native pada Blender 4.3.2 juga lulus. Format klasik masih bekerja pada uji 5.3.1; Extension tetap menjadi format yang disarankan mulai 4.2.

Sesudah laporan disinkronkan, paket dibangun ulang dan setiap .py/.png/manifest dibandingkan dengan ZIP yang diuji. Isi fungsional tetap identik. Integritas ZIP, tautan Markdown lokal, serta kemampuan source hasil ekstraksi membangun ulang ketiga paket juga diperiksa.

## Render dan demo

Preview dan close-up dibuat melalui Cycles CPU pada Blender 3.6.23, menggunakan geometri WeldForge dan finish Titanium yang tersedia di panel. Scene memakai metal netral pada badan pipa; warna titanium berada pada mesh las. Foto referensi tidak dimasukkan sebagai tekstur.

Demo dibuat dan disimpan langsung dari **Blender 2.82**, lalu berhasil dibuka serta diedit pada **3.6.23 dan 5.3.1**. Empat las mempertahankan sumber Curve/pipa, normal jalur, dan finish Titanium. Masing-masing runtime meluluskan 6 kelompok pemeriksaan: pemulihan empat objek serta pengubahan dan pemulihan parameter pada dua objek. Kontrol warna mengubah shader tanpa mengubah mesh; Width dan jumlah ripple mengubah geometri. Mengembalikan parameter menghasilkan geometri serta material yang deterministik. File demo tidak ditulis ulang selama pengujian.

Script pembuat scene: `tools/render_titanium_demo.py`. Pemeriksaan file demo: `tools/verify_titanium_demo.py`.

## Menjalankan ulang

Gunakan path absolut untuk executable dan script pengujian. Jalankan setiap suite dalam sesi Blender terpisah:

```bash
blender --background --factory-startup --threads 2 --python-exit-code 1 --python /path/ke/repo/tests/test_titanium_material.py
blender --background --factory-startup --threads 2 --python-exit-code 1 --python /path/ke/repo/tests/test_draw_navigation.py
blender --background --factory-startup --threads 2 --python-exit-code 1 --python /path/ke/repo/tests/test_cross_version.py
```

Pembandingan finish lama membutuhkan argumen tambahan `-- --legacy-materials /path/ke/v1.1.0/padeel_weldforge/materials.py`. Suite tambahan: `test_graphics_compat.py`, `test_drawing_workflow.py`, dan `test_interaction.py`. Uji ZIP harus memakai direktori konfigurasi/scripts terisolasi; baca petunjuk pada `tests/test_install_zip.py`.

Bangun paket menggunakan `python tools/build_release.py --output-dir dist`. Hasil terstruktur tersedia pada `docs/validation_results.json`.

## Batas hasil

- Rentang 2.82–5.3.1 adalah target kompatibilitas; tidak setiap minor/patch dijalankan satu per satu.
- Windows, macOS, dan seluruh GPU/driver belum diuji langsung. Runtime pengujian adalah Linux x86-64.
- Pengujian navigasi memakai event terkontrol, bukan rekaman interaksi desktop pengguna.
- Preview dirender pada Cycles 3.6.23. Tampilan material dapat berbeda karena renderer, pencahayaan, dan color management.
- Build alpha/beta setelah 5.3.1 belum menjadi target rilis ini.
- Jalur yang sangat tajam atau las terlalu lebar tetap dapat saling menembus; kurangi ukuran atau rapikan sumber.

Rujukan format dan versi: [rilis Blender](https://www.blender.org/download/releases/), [direktori 5.3](https://download.blender.org/release/Blender5.3/), dan [manual Extension 4.2](https://docs.blender.org/manual/en/4.2/advanced/extensions/getting_started.html).
