# PadeeL-WeldForge 1.3.0

Add-on pembuat detail las prosedural oleh **PadeeL**, dengan target **Blender 2.82–5.3.1**. Gambar jalur langsung di permukaan mesh memakai **Draw Weld**, atau gunakan dua mesh, Curve, dan Selected Edges. **Auto Adjust** membantu mengatur ukuran serta roll setelah membuat hasil.

## Pilih paket dan instal

| Versi Blender | File yang digunakan |
|---|---|
| 2.82–4.1 | `PadeeL-WeldForge_v1.3.0.zip` |
| 4.2–5.3.1 | `PadeeL-WeldForge_v1.3.0_Extension.zip` |

**Blender 2.82–4.1:** buka **Edit → Preferences → Add-ons → Install…**, pilih ZIP klasik, lalu aktifkan **PadeeL-WeldForge**.

**Blender 4.2 ke atas:** buka **Edit → Preferences → Get Extensions**, buka menu di kanan atas, lalu pilih **Install from Disk…**. Pilih ZIP Extension dan pastikan add-on aktif.

ZIP instalasi tidak perlu diekstrak. ZIP **GitHub Source** digunakan untuk pengembangan dan upload source repository.

Kembali ke 3D Viewport, tekan **N**, lalu buka tab **PadeeL-WeldForge**. Versi add-on yang ditampilkan adalah **1.3.0**, dengan pengembang/maintainer **PadeeL**.

Jika mengganti instalasi sebelumnya, nonaktifkan versi lama dahulu, termasuk PRO WELD STUDIO jika masih aktif. Setelah memasang paket baru, restart Blender agar modul dimuat ulang. Aktifkan satu instalasi saja: format klasik dan Extension menggunakan operator serta properti yang sama.

## Delapan fitur baru di 1.3.0

| Fitur | Mulai dari sini |
| --- | --- |
| Heat Zone | **03 Material → Heat Zone on Source**. Aktifkan lalu atur Total Width, Strength, Soft Edges, Variation, dan Palette. |
| Preset pribadi | **Preset Library**. Isi Name, pilih Save New, lalu gunakan Load, favorit, Import JSON, atau Export JSON. |
| Smart Density | **02 Shape → Density → Physical Spacing**. Atur Ripple Distance; gunakan Fit Closed Loop bila ingin pertemuan loop rapi. |
| Editor jalur | **05 Manage Weld → Edit Path**. Geser titik dengan drag; Ctrl+klik menambah titik; Enter menyimpan dan Esc membatalkan. |
| Edit banyak las | **05 Manage Weld → Edit Selected Welds**. Pilih Copy Active Settings atau Relative Size, lalu Apply to Selected Welds. |
| Preview otomatis | **04 Quality & Finish → Automatic Lightweight Preview**. Final Detail Delay mengatur jeda untuk mengembalikan detail akhir. |
| Stitch Weld | **02 Shape → Stitch Weld**. Atur Weld Length, Gap Length, Start Offset, Variation, dan End Taper. |
| Aset game / Roblox | **06 Game Assets / Roblox**. Prepare Target from Source, pilih pengaturan tekstur, lalu Bake + Export OBJ / PNG. |

Empat panduan khusus disertakan di folder `docs/` pada paket:

- `HEAT_ZONE_ID.md` menjelaskan lapisan warna yang mengikuti permukaan sumber, palet, dan pengaruh Stitch Weld.
- `PATH_DENSITY_STITCH_ID.md` memuat seluruh kontrol Edit Path, satuan jarak pola, dan pembagian segmen las.
- `PRESETS_BATCH_PREVIEW_ID.md` menjelaskan penyimpanan/pemindahan preset, edit banyak las, dan kualitas preview.
- `GAME_BAKE_ID.md` memuat persiapan target, UV, keluaran OBJ/MTL/PNG, dan pemasangan tekstur di Roblox.

Untuk mencoba satu alur lengkap: buat las, rapikan lewat Edit Path, tentukan jarak pola, atur finish dan Heat Zone, lalu simpan pengaturannya sebagai preset. Setelah bentuknya sesuai, gunakan panel Game Assets / Roblox untuk membuat hasil bake yang terpisah.

## Mulai cepat

### Menggambar langsung pada permukaan: Draw Weld

1. Masuk **Object Mode**, lalu pilih objek Mesh yang permukaannya ingin diberi las.
2. Pilih gambar preset las. **TIG** cocok untuk mulai mencoba.
3. Klik **Draw Weld**, lalu pindahkan pointer dari sidebar ke area model.
4. **Tahan klik kiri dan drag** di atas permukaan mesh. Lepaskan untuk mengakhiri satu stroke.
5. Buat stroke lain bila diperlukan. Satu sesi mendukung hingga **32 stroke**.
6. Tekan **Enter** untuk membuat mesh las dari semua stroke yang valid.
7. Dengan **Auto Adjust** aktif, gerakkan mouse mendatar untuk mengatur ukuran. Klik kiri untuk tahap **Roll**, gerakkan mouse untuk mengatur rotasi penampang, lalu klik kiri lagi untuk selesai.

Jalur aktif ditampilkan dengan warna keemasan; stroke yang sudah selesai berwarna biru. Indikator lingkaran menandai titik permukaan di bawah pointer. Petunjuk tombol tersedia pada overlay, header viewport, dan status bar.

Setiap stroke terkunci pada objek tempat stroke dimulai. Bila pointer melewati ruang kosong atau berpindah ke objek lain, stroke diputus. Lepaskan klik, kemudian mulai stroke baru pada permukaan yang diinginkan. Ini membantu menjaga hasil mengikuti permukaan tanpa sambungan melintasi ruang kosong.

Jika satu stroke tidak dapat diproyeksikan dengan aman saat Enter ditekan, sesi tetap terbuka dan menampilkan nomor stroke yang perlu diperiksa. Stroke lain tetap tersimpan. **Backspace** menghapus stroke dari urutan terakhir; koreksi atau gambar ulang bagian yang bermasalah, lalu tekan Enter lagi.

| Tombol saat Draw | Fungsi |
|---|---|
| Klik kiri + drag | Menggambar satu jalur pada mesh. |
| Lepas klik kiri | Mengakhiri stroke. Drag berikutnya membuat stroke baru. |
| Enter | Membuat hasil dan masuk Size/Roll jika Auto Adjust aktif. |
| Backspace | Menghapus stroke aktif atau stroke terakhir. |
| C | Mengubah stroke aktif/terakhir menjadi loop tertutup atau jalur terbuka. Sebelum ada stroke, mengubah default untuk stroke berikutnya. |
| MMB | Memutar tampilan. Stroke aktif diakhiri sebelum navigasi; drag klik kiri berikutnya membuat stroke baru. |
| Shift + MMB | Menggeser tampilan selama sesi Draw. |
| Roda mouse / Ctrl + MMB | Zoom selama sesi Draw. |
| Esc / klik kanan | Membatalkan sesi. Pada tahap Size/Roll dari hasil baru, semua hasil batch baru ikut dihapus. |

Untuk membuat loop, gambar mendekati titik awal sebelum menekan **C** agar bagian penutup mengikuti bentuk yang diinginkan.

**Draw Settings** ada di dalam **01 Source**:

- **Draw On — Selected Meshes** adalah default. Targetnya mesh terpilih yang terlihat. Jika yang dipilih adalah hasil las, mesh sumbernya dapat dipakai kembali.
- **Visible Meshes** memungkinkan menggambar pada mesh yang terlihat di viewport. Objek hasil las tidak menjadi target.
- **Sample Spacing** adalah jarak antar sampel gerakan pointer dalam piksel. Nilai kecil merekam gerakan lebih rapat; **Width** mengatur lebar mesh las.
- **Stroke Smoothing** merapikan jalur, lalu memproyeksikannya kembali ke permukaan sumber yang sama.
- **Closed Loop** menentukan kondisi awal untuk stroke baru. Tombol **C** tetap bisa dipakai selama menggambar.

### Dua objek mesh

1. Pilih dua objek Mesh yang berpotongan atau mempunyai area sambungan yang berdekatan.
2. Biarkan Source pada **Auto Detect**, atau pilih **Two Objects**.
3. Klik gambar preset untuk memilih MIG, TIG, Stick, Spot, Seam, Rope, Zigzag, Bead, Smooth Bead, atau Stacked Dimes.
4. Klik **Generate**.
5. Jika Auto Adjust aktif, atur ukuran dengan mouse, klik kiri untuk Roll, lalu klik lagi untuk selesai. Setelah itu **Width**, **Height**, **Ripples**, dan **Spacing** tetap dapat diedit di panel.

**Joint Distance** adalah toleransi jarak permukaan. Gunakan nilai kecil dibanding ukuran objek. Jika dua permukaan tidak memiliki sambungan yang jelas, tentukan jalur menggunakan Draw Weld, Selected Edges, atau Curve. Objek jauh menghasilkan pesan yang meminta sumber diperiksa.

### Curve

Pilih satu objek Curve lalu Generate. Setiap spline dapat menjadi hasil las terpisah. Curve terbuka dan tertutup, serta spline Poly, Bezier, dan NURBS, didukung. Bevel/extrusion pada Curve tidak mengubah centerline yang diikuti.

### Selected Edges

Pilih satu objek Mesh, masuk **Edit Mode**, pilih rangkaian edge, lalu Generate. Rangkaian terpisah menjadi beberapa hasil las. Edge loop tertutup tetap tertutup. Jalur bercabang harus dipisahkan menjadi rangkaian sederhana.

### Semua sambungan atau satu saja

Pada Source, pilih **All Seams** untuk membuat setiap jalur yang terdeteksi, atau **Longest Only** untuk membuat jalur terpanjang.

## Mengenal panel

| Bagian | Penggunaan |
|---|---|
| Gambar preset | Memilih salah satu dari sepuluh gaya melalui thumbnail yang dirender dari generator ini. |
| Generate / Draw Weld | Mengambil jalur dari sumber terpilih / menggambar jalur di permukaan mesh. |
| Auto Adjust: Size / Roll | Langsung masuk penyesuaian ukuran dan roll sesudah Generate atau Draw. |
| Update / Adjust | Menerapkan nilai panel / mengatur ukuran dan roll hasil terpilih dengan mouse. |
| 01 Source | Mode sumber, pilihan jumlah sambungan, toleransi joint, dan Refresh Source. |
| Draw Settings | Target mesh, kerapatan sampel pointer, smoothing stroke, dan loop. |
| Preset Library | Pustaka preset pribadi, favorit, serta impor/ekspor JSON. |
| 02 Shape | Lebar, tinggi, panjang, Fixed Count / Physical Spacing, posisi, dan orientasi. |
| Stitch Weld | Panjang segmen las, jeda, offset, variasi, dan taper. |
| Pattern & Ends | Variasi, seed, dan taper ujung. |
| 03 Material | Tujuh finish logam, warna, roughness, heat tint, detail mikro, serta glow. |
| Heat Zone on Source | Warna di permukaan sekitar jalur las, dengan empat palet dan transisi lembut. |
| 04 Quality & Finish | Draft/Balanced/High, jumlah segmen, subdivision, bevel, dan preview ringan otomatis. |
| Advanced | Sampling, smoothing sumber, parenting hasil baru, dan auto-load. |
| 05 Manage Weld | Load Settings, Edit Path, Path to Curve, Apply, Remove, dan reset default. |
| Edit Selected Welds | Salin kelompok pengaturan atau ubah ukuran relatif pada beberapa las. |
| 06 Game Assets / Roblox | Persiapan target, bake, ekspor, serta Show Result / Show Sources. |

## Pengaturan langsung di viewport

**Auto Adjust** aktif secara default. Saat Generate selesai atau Enter ditekan dalam Draw, hasil baru langsung masuk tahap **Size**, kemudian **Roll**. Matikan Auto Adjust bila ingin langsung selesai dan memakai slider panel.

Untuk menyesuaikan hasil yang sudah ada, pilih hasil las dalam Object Mode, lalu klik **Adjust**.

1. Gerakkan mouse secara horizontal untuk mengubah lebar dan tinggi bersama-sama.
2. Klik kiri untuk masuk ke pengaturan **Roll**.
3. Gerakkan mouse secara horizontal untuk memutar penampang las sepanjang jalur.
4. Klik kiri lagi untuk selesai. **Esc** atau klik kanan membatalkan sesi.

Pada hasil yang sudah ada, pembatalan mengembalikan mesh dan pengaturan awal. Pada batch baru dari Generate/Draw, pembatalan menghapus batch tersebut serta mengembalikan seleksi sebelumnya. Setelah sesi sudah selesai, gunakan **Ctrl+Z** untuk membatalkan tindakan.

Pindahkan pointer dari sidebar ke area model sebelum mulai mengubah ukuran. MMB dan roda mouse tetap bisa dipakai untuk navigasi di antara penyesuaian. Petunjuk tahap aktif muncul pada header viewport dan status bar. Pengaturan Width/Height/Roll di panel tetap tersedia.

## Edit hasil dengan aman

- **Live Update** memperbarui hasil setelah jeda singkat saat slider digeser. Matikan untuk menyusun beberapa perubahan, kemudian klik Update.
- **Auto Load Settings** memuat pengaturan objek las yang sedang dipilih. Perubahan diterapkan pada objek las aktif.
- **Length** selalu mengacu pada jalur penuh yang disimpan saat Generate atau Refresh Source. Turunkan lalu kembalikan ke 1.0 untuk memulihkan panjang penuh. Loop dengan panjang parsial menjadi jalur terbuka.
- **Surface** memakai normal permukaan sumber. Untuk Curve, tersedia frame yang stabil. **Local X/Y/Z**, **Roll**, **Flip Normal**, dan **Surface Offset** membantu menyesuaikan posisi.
- **Refresh Source** membaca ulang bentuk sumber setelah source dipindahkan atau diedit. Update biasa membangun ulang bentuk las pada baseline yang tersimpan.
- Untuk hasil **Draw**, Refresh Source memproyeksikan ulang referensi jalur yang disimpan dalam koordinat lokal sumber. Gerakan pointer lama tidak digambar ulang. Perubahan bentuk atau topologi sumber yang besar dapat membuat proyeksi tidak valid; gunakan Draw Weld lagi bila hasil tidak lagi mengikuti bagian permukaan yang dimaksud.
- **Parent New Welds** berlaku saat membuat hasil baru. Hasil yang diparent mengikuti transform source pertama; gerakan relatif source kedua memerlukan Refresh Source.
- **Select Sources** memilih kembali objek sumber. **Path to Curve** membuat guide dari jalur penuh untuk pengeditan manual.
- Material dimiliki tiap hasil las. Mengubah satu hasil tidak mengubah material las lain atau material source.
- **Apply as Static Mesh** membake modifier yang terlihat dalam evaluasi viewport dan melepas kontrol prosedural. Hasil tetap mesh terpisah; tidak menggabungkan objek sumber secara Boolean. Heat Zone yang terlihat ikut dipertahankan sebagai lapisan statis. Gunakan Undo bila ingin kembali.
- **Remove Weld** menghapus hasil las terpilih dan menjaga sumbernya.

## Gaya dan pengaturan yang berguna

| Gaya | Karakter |
|---|---|
| MIG | Ripple bundar berulang dengan variasi ringan. |
| TIG | Sisik/sabit yang rapi dan tersambung. |
| Stick | Profil lebih kasar dan tidak beraturan; cocok dengan Industrial Weld. |
| Spot | Titik pipih terpisah dengan cekungan tengah. |
| Seam | Sambungan kontinu yang halus. |
| Rope | Tonjolan berpilin. |
| Zigzag | Gerakan pola kiri–kanan. |
| Bead | Butiran tetesan/sabit terpisah. |
| Smooth Bead | Tonjolan membulat yang menyatu, dengan peralihan lembut dan tepi sedikit berombak. |
| Stacked Dimes | Sisik rapat berbentuk C, dengan puncak membulat dan alur belakang yang lebih tegas. |

Dalam mode **Density → Fixed Count**, **Ripples / Spacing** mengatur kerapatan pola. Spacing lebih besar berarti pengulangan lebih sedikit. **Profile** mengatur definisi tonjolan, **Variation** mengatur ketidakteraturan, dan **Seed** memberi variasi yang bisa direproduksi.

Untuk jarak antar pola yang mengikuti ukuran model, pilih **Physical Spacing** dan atur **Ripple Distance**. Jalur tertutup bisa dirapikan melalui Fit Closed Loop.

Taper berlaku untuk ujung jalur terbuka. Quality Balanced adalah titik awal. Draft cocok untuk penyesuaian yang ringan; High untuk close-up. Jumlah vertex mesh dasar dibatasi 180.000, tetapi modifier Subdivision tetap dapat meningkatkan jumlah geometri di atas itu.

### Dua model dari versi 1.1.0

**Smooth Bead** dimulai dengan 32 Ripples, Profile 0.30, dan Variation 0.15. **Stacked Dimes** dimulai dengan 144 Ripples, Profile 0.75, dan Variation 0.03. Keduanya memakai Spacing 1.0. Pada mode Fixed Count, jumlah ripple dihitung sepanjang jalur penuh; untuk potongan las pendek, turunkan Ripples agar polanya tidak terlalu padat. Physical Spacing menghitungnya dari jarak yang kamu tentukan.

Mengganti gaya mempertahankan Width, Height, Length, Roll, Seed, Quality, taper, dan material yang sudah kamu atur. Untuk tampilan logam netral yang mengilap, pilih **03 Material → Finish → Polished Steel** secara terpisah. Finish ini juga mematikan Glow dan Heat Tint serta merendahkan Micro Detail agar pola geometri terlihat jelas.

Kedua model dibuat dari acuan gambar. Bentuk yang tidak tampak pada gambar serta ukuran asli tidak tersedia, jadi hasilnya adalah rekonstruksi visual yang bisa kamu sesuaikan. Penjelasan bentuk, kerapatan, dan pencahayaan ada di **docs/MODEL_BARU_ID.md** dalam paket.

## Material

Tersedia Raw Metal, Stainless Steel, Dark Steel, Burnt Metal, Industrial Weld, Polished Steel, dan Titanium Heat Tint. Heat Tint memberi perbedaan warna lateral pada las; Micro Detail mengatur bump halus. Lihat hasil melalui **Material Preview** atau **Rendered**.

Hot Metal Glow mengaktifkan emission. Bentuk node disesuaikan dengan versi Blender; ketika Glow dimatikan, intensitas emission kembali nol. Halo di sekitar permukaan bergantung pada renderer dan pengaturan scene. Pada Eevee Blender 3.6, aktifkan Bloom untuk melihat halo. Hasil warna dan pencahayaan dapat berbeda antar versi Blender.

### Titanium Heat Tint

Pilih **Finish → Titanium Heat Tint** untuk pita warna emas, ungu, biru, dan cyan pada mesh las. **Band Width** mengatur sebaran pita; **Color Variation** mengatur ketidakteraturan batas warnanya. Heat Tint 0 memakai Base Color. Pilih Material Preview atau Rendered untuk melihatnya. Panduan lebih lengkap tersedia di **docs/TITANIUM_DAN_NAVIGASI_ID.md**.

## Tampilan preset

Sepuluh thumbnail gaya dibuat dari render mesh dan material generator. Tampilan hasil dalam scenemu dapat berbeda sesuai pencahayaan, material, dan color management.

## Penggunaan hasil versi 1

Objek dari basis PRO WELD STUDIO awal yang masih menyimpan `pws_is_weld`, `pws_points`, dan `pws_settings` bisa dipilih dan dibangun ulang dengan versi ini. Bentuk pola dapat berubah karena generator diperbarui. Objek lama tidak menyimpan referensi source lengkap, sehingga Refresh Source memerlukan hasil baru dari sumber yang dipilih.

Identifier gaya dan pengaturan dari rilis sebelumnya tetap digunakan. Pengaturan lama memakai Fixed Count; Stitch Weld dan Heat Zone baru aktif setelah kamu menyalakannya. Rincian pemeriksaan kompatibilitas hasil lama dicatat dalam laporan validasi rilis.

Jika jalur versi lama sudah terpotong saat dibuat, bagian yang tidak tersimpan tidak dapat dipulihkan otomatis. Buat ulang dari Curve, edge, atau pasangan mesh aslinya untuk mendapat baseline penuh.

## Batas penggunaan

- Kontak antar permukaan halus yang tidak mempunyai perpotongan atau feature edge yang menentukan jalur unik perlu guide manual.
- Draw memakai permukaan mesh yang sedang terlihat saat sesi dimulai. Hindari mengubah geometri sumber di tengah sesi. Setiap stroke tetap pada satu objek; mulai stroke baru untuk objek lain.
- Draw mengikuti permukaan hasil evaluasi modifier saat cache permukaan dibuat. Setelah source berubah, gunakan Refresh Source atau mulai sesi Draw baru.
- Jalur yang berbelok sangat tajam atau lebar las yang terlalu besar terhadap radius jalur masih dapat menghasilkan geometri yang saling menembus. Kurangi Width/Height atau rapikan jalurnya.
- Curve mengikuti data spline; modifier yang mengubah hasilnya menjadi mesh tidak dibaca sebagai centerline baru.
- Untuk Selected Edges, perubahan jumlah vertex/edge sumber memerlukan pemilihan edge ulang dan Generate kembali.
- Refresh mencocokkan seam secara spasial pada source. Jika struktur sumber diganti secara mendasar, buat ulang hasil untuk menentukan sambungan yang dimaksud.

## Validasi rilis

Daftar versi Blender yang benar-benar dijalankan, hasil pengujian, dan batas validasi **1.3.0** ada di **VALIDASI_ID.md** serta **docs/COMPATIBILITY_ID.md**. Gunakan laporan tersebut sebagai acuan untuk membedakan versi yang diuji dari seluruh rentang target 2.82–5.3.1.

Pengujian otomatis memakai Blender asli dalam mode background di Linux untuk geometri, material, proyeksi permukaan, file, dan bake Cycles. Interaksi mouse memakai event terkontrol; pengujian itu tidak berarti semua kombinasi desktop, mouse fisik, GPU, dan sistem operasi sudah dicoba langsung.

## Struktur sumber

`pathing.py` mengambil jalur; `geometry.py` membangun mesh; `surface.py` melakukan ray cast dan proyeksi permukaan; `draw_operator.py` menangani stroke; `interaction.py` menangani Size/Roll dan pembatalan; `overlays.py` menggambar preview dan HUD; `materials.py` membangun shader; `properties.py` mendefinisikan pengaturan; `runtime.py` menangani penyimpanan dan live update; `operators.py` menangani tindakan lain; `ui.py` menyusun panel; `previews.py` memuat thumbnail; `constants.py` menyimpan preset bersama; `compat.py` dan `compat_graphics.py` menangani perbedaan API antar versi Blender.

Modul baru: `heat_zone.py` mengelola lapisan warna permukaan; `edit_path.py` mengelola editor titik; `user_presets.py` menyimpan pustaka preset; `batch_edit.py` mengubah beberapa las; `adaptive_preview.py` mengatur kualitas sementara; dan `game_bake.py` membake serta mengekspor aset game. Smart Density dan Stitch Weld terhubung dengan generator di `geometry.py`.

## Kredit dan lisensi

**Pengembang dan pengelola rilis ini: PadeeL.** Asal kode PRO WELD STUDIO beserta atribusi yang tercatat pada sumber awal disimpan dalam **CREDITS.md**. Didistribusikan sebagai **GPL-3.0-or-later**; teks lisensi lengkap ada pada file **LICENSE**.

Referensi alur penggunaan: [Welder di blender-addons.org](https://blender-addons.org/welder-addon/), khususnya pemilihan preset bergambar serta penyesuaian ukuran/rotasi. Kode dan aset Welder tidak disertakan.
