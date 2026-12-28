# PadeeL-WeldForge

**Draw. Weld. Create.**

![Versi](https://img.shields.io/badge/versi-1.2.0-2d9d78)
![Target Blender](https://img.shields.io/badge/Blender-2.82%E2%80%935.3.1-e87d0d?logo=blender&logoColor=white)
![Lisensi](https://img.shields.io/badge/lisensi-GPL--3.0--or--later-blue)

Halo Semuanya!
Project ini berawal dari saya mencoba Ai AntiGravity untuk membuat beberapa add-on dan yang lulus seleksi ini hanya satu ini yaitu project awal yang bernama Pro Weld,dan sekarang project ini saya lanjutkan tanpa antigravity BIG W FOR AG * Big Thanks For AG!


**PadeeL-WeldForge** membantu kamu membuat detail las di Blender tanpa menyusun tonjolannya satu per satu. Gambar jalurnya langsung di permukaan model, ikuti curve atau edge yang sudah ada, atau ambil sambungan dari dua mesh. Setelah itu, atur bentuk, ukuran, dan materialnya sampai cocok dengan asetmu.

Dikembangkan dan dikelola oleh **PadeeL**. Cocok untuk rangka besi, pipa, mesin, prop industrial, dan detail hard-surface.

## Fitur utama

| Fitur | Yang bisa kamu lakukan |
|---|---|
| **Draw Weld** | Gambar jalur las di permukaan mesh, lalu orbit, pan, atau zoom sambil sesi tetap terbuka. |
| **Generate** | Buat las dari dua mesh yang berpotongan atau cukup berdekatan. |
| **Curve & Selected Edges** | Tentukan jalur sendiri untuk sambungan yang perlu lebih presisi. |
| **10 gaya las** | MIG, TIG, Stick, Spot, Seam, Rope, Zigzag, Bead, **Smooth Bead**, dan **Stacked Dimes**. |
| **Auto Adjust** | Sesudah membuat las, langsung atur Size lalu Roll menggunakan mouse. |
| **Live Update** | Ubah pengaturan di panel dan lihat hasil setelah jeda singkat. |
| **Pola yang bisa diatur** | Sesuaikan lebar, tinggi, panjang, kerapatan ripple, spacing, variasi, dan taper. |
| **7 finish material** | Enam finish metal sebelumnya ditambah **Titanium Heat Tint** dengan pita emas, ungu, biru, dan cyan. |
| **Refresh Source** | Baca ulang sumber atau proyeksikan kembali jalur Draw setelah sumber diedit. |
| **Hasil terpisah** | Edit las secara mandiri, ekspor jalurnya ke Curve, atau Apply menjadi mesh statis. |

## Baru di versi 1.2.0

![Titanium Heat Tint pada detail las pipa](assets/titanium_v1.2.0.png)

**Titanium Heat Tint** memberi detail las warna emas, ungu, biru, dan cyan seperti pada referensi finishing titanium. Pilih **03 Material → Finish → Titanium Heat Tint**, lalu atur **Band Width**, **Color Variation**, **Heat Tint**, dan **Roughness**. Warna mengikuti mesh las; finishing badan pipa diatur lewat material objek pipanya.

Saat **Draw Weld** aktif, gunakan **MMB untuk memutar tampilan**, **Shift + MMB untuk menggeser**, serta **roda mouse atau Ctrl + MMB untuk zoom**. Setelah navigasi, drag klik kiri lagi untuk melanjutkan. Stroke yang sudah selesai tetap tersimpan, dan sesi pulih jika operasi navigasi Blender menangani pelepasan tombol lebih dahulu.

Panduan lengkap ada di [TITANIUM_DAN_NAVIGASI_ID.md](docs/TITANIUM_DAN_NAVIGASI_ID.md).

## Dua model dari versi 1.1.0

![Smooth Bead dan Stacked Dimes, dirender dari geometri WeldForge](assets/new_styles_v1.1.0.png)

Dua model las baru dibuat berdasarkan referensi gambar:

| Model | Karakter bentuk |
|---|---|
| **Smooth Bead** | Jalur menyatu dengan tonjolan membulat yang lembut, kontur cair, dan variasi kecil. |
| **Stacked Dimes** | Sisik berbentuk C yang saling bertumpuk, dengan alur lebih tegas dan pola rapat. |

Pilih model di browser gaya las. Untuk kilap logam netral seperti contoh, pilih **Material → Finish → Polished Steel**. Width, Height, Roll, dan material yang sudah kamu atur tetap dipertahankan saat mengganti gaya; finish dipilih terpisah.

Kedua model merupakan rekonstruksi visual dari gambar, bukan hasil pengukuran mesh asli. Kemiripan akhir juga bergantung pada lebar, tinggi, jumlah pola, sudut kamera, dan pencahayaan. Panduan bentuk dan contoh penggunaan ada di [MODEL_BARU_ID.md](docs/MODEL_BARU_ID.md).

## Pilih file unduhan

Buka **[Releases](https://github.com/padeel888/PadeeL-WeldForge/releases)** dan pilih paket sesuai versi Blender:

| Blender | Paket instalasi |
|---|---|
| **2.82–4.1** | `PadeeL-WeldForge_v1.2.0.zip` — format add-on klasik. |
| **4.2–5.3.1** | `PadeeL-WeldForge_v1.2.0_Extension.zip` — format Extension. |

ZIP **GitHub Source** ditujukan untuk membaca, mengembangkan, atau membangun ulang proyek. Untuk memasang add-on, gunakan salah satu ZIP instalasi di atas. **ZIP instalasi tidak perlu diekstrak.**

Rentang target ini mengacu pada rilis stabil yang tersedia pada **29 Desember 2026**. Versi yang benar-benar dijalankan, jenis pemeriksaan, dan batas pengujiannya dicatat di [laporan kompatibilitas](docs/COMPATIBILITY_ID.md).

## Instalasi

### Blender 2.82–4.1

1. Buka **Edit → Preferences → Add-ons**.
2. Klik **Install…**, lalu pilih ZIP add-on klasik.
3. Aktifkan **PadeeL-WeldForge**.
4. Kembali ke 3D Viewport, tekan **N**, lalu buka tab **PadeeL-WeldForge**.

### Blender 4.2 ke atas

1. Buka **Edit → Preferences → Get Extensions**.
2. Buka menu di kanan atas, lalu pilih **Install from Disk…**.
3. Pilih ZIP Extension dan pastikan add-on aktif.
4. Tekan **N** di 3D Viewport, lalu buka **PadeeL-WeldForge**.

Untuk upgrade, nonaktifkan versi sebelumnya terlebih dahulu, termasuk PRO WELD STUDIO jika masih aktif. Install paket baru, lalu restart Blender. Gunakan satu format instalasi saja dalam satu Blender agar operator dan properti tidak terdaftar dua kali.

## Mulai dari Draw Weld

1. Pilih objek Mesh dalam **Object Mode**.
2. Pilih gaya las, misalnya **TIG**.
3. Klik **Draw Weld** dan pindahkan pointer ke area model.
4. Tahan klik kiri untuk menggambar di permukaan. Lepaskan untuk mengakhiri satu stroke; kamu boleh menggambar beberapa stroke.
5. Tekan **Enter** untuk membuat hasil.
6. Jika **Auto Adjust** aktif, geser mouse mendatar untuk mengatur ukuran, klik untuk masuk **Roll**, lalu klik lagi untuk selesai.

Setiap stroke mengikuti objek tempat goresan dimulai. Kalau pointer keluar dari permukaan atau masuk ke objek lain, lepaskan klik dan mulai stroke baru. Saat satu stroke tidak valid, sesi tetap terbuka agar kamu bisa memperbaikinya.

| Kontrol | Fungsi |
|---|---|
| Klik kiri + drag | Menggambar satu stroke pada mesh. |
| Enter | Membuat las dari stroke, atau mengonfirmasi tahap penyesuaian. |
| Backspace | Menghapus stroke aktif atau stroke terakhir. |
| C | Mengubah stroke aktif/terakhir menjadi loop tertutup atau jalur terbuka. |
| MMB | Memutar tampilan. |
| Shift + MMB | Menggeser tampilan. |
| Roda mouse / Ctrl + MMB | Memperbesar atau memperkecil tampilan. |
| Esc / klik kanan | Membatalkan sesi. Batch baru dihapus; penyesuaian las yang sudah ada dikembalikan ke kondisi awal. |

## Cara membuat jalur lainnya

**Dua mesh:** pilih dua objek yang berpotongan atau memiliki area sambungan dekat, pilih **Auto Detect** atau **Two Objects**, lalu klik **Generate**. Gunakan **Joint Distance** yang kecil dibanding ukuran model. Untuk kontak yang tidak menghasilkan jalur jelas, gunakan Draw, Curve, atau Selected Edges.

**Curve:** pilih satu objek Curve lalu Generate. Setiap spline bisa menjadi jalur las sendiri, baik terbuka maupun tertutup.

**Selected Edges:** pilih satu mesh, masuk Edit Mode, seleksi rangkaian edge, lalu Generate. Jalur bercabang perlu dipisahkan menjadi rangkaian sederhana.

Panduan lebih rinci tersedia di [PANDUAN_ID.md](padeel_weldforge/PANDUAN_ID.md).

## Hal yang perlu diketahui

- **Update** mengubah bentuk las pada jalur yang tersimpan. **Refresh Source** membaca ulang bentuk sumber.
- Perubahan sumber yang jauh dari jalur Draw semula dapat memerlukan goresan baru.
- Jika lebar las terlalu besar untuk tikungan yang sempit, mesh las bisa saling menembus. Kurangi Width/Height atau rapikan jalurnya.
- **Apply as Static Mesh** membekukan hasil prosedural; objek sumber tetap terpisah.
- Tampilan material dapat berbeda mengikuti renderer, pencahayaan, dan color management Blender. Gunakan Material Preview atau Rendered untuk memeriksa material.

## Untuk pengembang

Source add-on ada di `padeel_weldforge/`. Tidak ada dependensi Python pihak ketiga yang perlu dipasang oleh pengguna add-on.

Untuk membangun paket dari root repository:

```bash
python tools/build_release.py --output-dir dist
```

Perintah tersebut membuat ZIP add-on klasik, ZIP Extension, dan ZIP source. Jalankan pengujian menggunakan executable Blender, bukan Python sistem, karena kode membutuhkan `bpy`.

```bash
blender --background --factory-startup --threads 3 --python-exit-code 1 --python tests/test_cross_version.py
```

Petunjuk upload repository dan Releases ada di [panduan publikasi](docs/PUBLISHING_ID.md). Riwayat perubahan tersedia di [CHANGELOG.md](CHANGELOG.md).

## Rencana pengembangan

Beberapa ide dari roadmap proyek untuk pengembangan berikutnya:

- [ ] Tambahan gaya las.
- [ ] Preset las buatan pengguna.
- [ ] Impor dan ekspor preset.
- [ ] Peningkatan performa untuk mesh kompleks.
- [ ] Peningkatan deteksi sambungan otomatis.
- [ ] Penyempurnaan tampilan panel dan alur penggunaan.
- [ ] Dokumentasi lanjutan dan video tutorial.

Prioritasnya dapat berubah mengikuti perkembangan add-on dan masukan pengguna.

## Feedback & kontribusi

Menemukan masalah? Buka **Issues** dan sertakan versi Blender, versi add-on, langkah untuk memunculkan masalah, serta pesan error atau screenshot yang membantu. Perbaikan bug, dokumentasi, dan pull request dipersilakan.

## Discord

Punya ide fitur, ingin bertanya, atau sekadar berbagi hasil? Hubungi PadeeL atau bergabung lewat link berikut:

- [Profil Discord PadeeL](https://discord.com/users/1153742490659205220)
- [Server Discord](https://discord.gg/FUQxM5mER6)

## Kredit & lisensi

**Pengembang dan pengelola PadeeL-WeldForge: PadeeL.**

[Portfolio PadeeL](https://padeelstudio.padeelstudio.workers.dev/).

Proyek ini melanjutkan kode PRO WELD STUDIO yang diberikan sebagai dasar pengembangan. Catatan atribusi dari sumber tersebut disimpan dalam [CREDITS.md](CREDITS.md), bersama penjelasan perubahan proyek.

Didistribusikan dengan **GPL-3.0-or-later**. Teks lengkap ada di [LICENSE](LICENSE). Versi 1.2.0 meneruskan dua model baru dari 1.1.0 dengan finish titanium dan perbaikan navigasi. Riwayat awal proyek tetap dicatat dalam CREDITS.md.

