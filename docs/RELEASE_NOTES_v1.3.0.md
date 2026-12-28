# PadeeL-WeldForge 1.3.0

**29 Desember 2026 · Dikembangkan dan dikelola oleh PadeeL**

Pembaruan ini menambahkan delapan fitur untuk mengatur jalur dan pola las, menyimpan pengaturan sendiri, memperluas warna titanium ke permukaan model, serta menyiapkan hasil untuk aset game.

## Delapan fitur baru

| Fitur | Hasil yang tersedia |
| --- | --- |
| **Heat Zone** | Lapisan warna yang diproyeksikan ke permukaan sumber, dengan empat palet, lebar, kekuatan, variasi, dan transisi tepi/ujung. |
| **Preset Library** | Simpan preset pribadi, beri nama dan favorit, lalu bagikan lewat JSON. Thumbnail mengikuti gaya las yang dipilih. |
| **Smart Density** | Mode Physical Spacing mengatur jarak sisik dalam world units, termasuk skala objek yang belum di-Apply. |
| **Edit Path** | Edit titik jalur langsung di viewport: move, insert, delete, smooth, extend, dan proyeksi ulang. |
| **Edit Selected Welds** | Salin kelompok pengaturan atau ubah ukuran beberapa las secara relatif, dengan pemulihan seluruh batch jika gagal. |
| **Automatic Lightweight Preview** | Draft sementara saat mengedit, kemudian kembali ke kualitas akhir setelah jeda, konfirmasi, save, atau render. |
| **Stitch Weld** | Segmen las yang dipisahkan jeda, dengan panjang, offset awal, variasi, dan taper. |
| **Game Assets / Roblox** | Bake Cycles CPU ke target terpisah, ekspor OBJ/MTL dan empat peta PNG, lalu bandingkan melalui Show Result / Show Sources. |

![Perbandingan Heat Zone dari render add-on sebenarnya](https://raw.githubusercontent.com/padeel888/PadeeL-WeldForge/v1.3.0/assets/heat_zone_v1.3.0.png)

Heat Zone mengikuti Length trim dan setiap segmen Stitch Weld. Lapisan dimiliki tiap weld dan tidak mengganti material sumber. Apply as Static Mesh mempertahankan lapisan yang terlihat bersama hasil statis.

Edit Path menyimpan titik kontrol terpisah dari mesh hasil. Navigasi viewport tetap tersedia, Ctrl+Z mengembalikan langkah dalam sesi, Enter menyimpan hasil, dan Esc mengembalikan kondisi sebelum edit.

Preset pengguna tersimpan di konfigurasi Blender, terpisah dari folder instalasi add-on. File JSON divalidasi sebelum diimpor. Impor dengan nama yang sama membuat salinan sehingga pustaka yang sudah ada tetap tersimpan.

## Keluaran bake

Setiap bake membuat folder baru berisi:

- Mesh **OBJ** yang ditriangulasi, satu UV set, sumbu Y ke atas, dan material **MTL**.
- **BaseColor** sRGB, **Normal** tangent-space OpenGL (+Y), **Roughness**, dan **Metalness** sebagai PNG.
- `manifest.json` yang mencatat sumber, target, pengaturan, jumlah triangle, dan nama file.
- `PANDUAN_ROBLOX.md` untuk memasangkan peta pada SurfaceAppearance.

Target dapat disiapkan dari salinan sumber dengan pengurangan geometri opsional, atau dipilih dari mesh low-poly yang sudah dibuat sendiri. Generate Missing UV membuat UV pada salinan hasil hanya bila target belum memiliki UV. Sumber, material, seleksi, renderer, dan pengaturan bake scene dipulihkan setelah proses.

Pada hasil bake, warna, roughness, dan metalness Heat Zone dipadukan dengan permukaan dasar memakai mask yang mengikuti Strength, Soft Edges, dan pudarnya ujung. Penggabungan dilakukan dalam data linear sebelum ekspor. Normal map mengambil detail sumber dan las; lapisan warna Heat Zone tidak menambah tonjolan normal tersendiri.

## Instalasi dan upgrade

| Blender | Paket |
| --- | --- |
| **2.82–4.1** | `PadeeL-WeldForge_v1.3.0.zip` |
| **4.2–5.3.1** | `PadeeL-WeldForge_v1.3.0_Extension.zip` |

Gunakan ZIP installer langsung tanpa mengekstraknya. ZIP **GitHub Source** berisi repository untuk membaca, mengembangkan, dan membangun paket.

Nonaktifkan versi sebelumnya, pasang paket baru, lalu restart Blender. Aktifkan satu instalasi WeldForge saja. Pengaturan hasil lama tetap dibaca; mode Fixed Count tersedia untuk alur sebelumnya, sedangkan Stitch Weld dan Heat Zone dapat diaktifkan saat diperlukan.

## Panduan

- [Heat Zone](https://github.com/padeel888/PadeeL-WeldForge/blob/v1.3.0/docs/HEAT_ZONE_ID.md).
- [Edit Path, Smart Density, dan Stitch Weld](https://github.com/padeel888/PadeeL-WeldForge/blob/v1.3.0/docs/PATH_DENSITY_STITCH_ID.md).
- [Preset, edit beberapa weld, dan preview ringan](https://github.com/padeel888/PadeeL-WeldForge/blob/v1.3.0/docs/PRESETS_BATCH_PREVIEW_ID.md).
- [Bake dan ekspor aset game](https://github.com/padeel888/PadeeL-WeldForge/blob/v1.3.0/docs/GAME_BAKE_ID.md).
- [Panduan utama dan instalasi](https://github.com/padeel888/PadeeL-WeldForge/blob/v1.3.0/README.md).

## Cakupan dan batas

Heat Zone memerlukan mesh sumber yang terhubung. Perubahan bentuk sumber atau gerak relatif sumber kedua perlu diikuti Refresh Source. Pada Edit Path berbasis mesh, proyeksi memakai sumber mesh pertama; untuk jalur yang melewati permukaan terpisah, buat weld terpisah.

Normal map mengubah detail tampilan permukaan, bukan siluet. UV bertumpuk atau pengaturan ray yang kurang sesuai tetap perlu diperbaiki saat menyiapkan bake. Ekspor ini tidak membawa rig, animasi, atau peta emission Hot Metal Glow.

Jika beberapa Heat Zone saling bertumpuk, bake saat ini membaca lapisan paling depan pada ray target. Hasil campuran di area tersebut dapat berbeda dari render Blender yang tetap memakai transparansi antarlapisan. Periksa hasilnya, sesuaikan lebar halo, atau bake bagian tersebut secara terpisah.

Pengujian memakai Blender asli di Linux, termasuk Cycles dan render contoh. Event interaksi dikendalikan oleh pengujian, sehingga ini tidak menyatakan seluruh kombinasi mouse fisik, desktop, GPU, dan sistem operasi sudah diuji. Versi yang dijalankan, hasil akhir, dan batas validasi dicatat di [COMPATIBILITY_ID.md](https://github.com/padeel888/PadeeL-WeldForge/blob/v1.3.0/docs/COMPATIBILITY_ID.md).

## Kredit dan lisensi

PadeeL tetap menjadi pengembang dan pengelola rilis ini. Riwayat PRO WELD STUDIO serta atribusi Antigravity / Pro Weld Studio dari file awal tetap tersedia di [CREDITS.md](https://github.com/padeel888/PadeeL-WeldForge/blob/v1.3.0/CREDITS.md). Distribusi memakai [GPL-3.0-or-later](https://github.com/padeel888/PadeeL-WeldForge/blob/v1.3.0/LICENSE).
