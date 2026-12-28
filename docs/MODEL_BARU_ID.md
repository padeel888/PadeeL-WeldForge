# Smooth Bead & Stacked Dimes

Dua gaya baru di **PadeeL-WeldForge 1.1.0** ini dibuat dari dua gambar las pada pipa. Nama dipilih berdasarkan bentuk yang terlihat, bukan klaim bahwa nama aset atau teknik pembuatan aslinya sudah diketahui.

## Pilih bentuknya

| Model | Yang terlihat pada geometri | Cocok saat kamu menginginkan |
|---|---|---|
| **Smooth Bead** | Jalur menyatu, puncak membulat, tonjolan lembut, dan tepi sedikit berombak. | Las yang tampak cair dan lebih tenang, tanpa alur sisik tajam. |
| **Stacked Dimes** | Sisik berbentuk C yang bertumpuk rapat, dengan muka sisik membulat dan alur belakang lebih tegas. | Detail las berpola teratur yang tetap terbaca saat dilihat dekat. |

Pola tersebut dibangun pada mesh asli. Keduanya memakai permukaan tertutup yang tersambung, dapat mengikuti jalur terbuka maupun loop, dan menyimpan UV untuk material. Bentuknya tetap bisa diedit melalui panel WeldForge sebelum kamu memilih **Apply as Static Mesh**.

## Cara mencoba

1. Aktifkan add-on, lalu buka **N → PadeeL-WeldForge** di 3D Viewport.
2. Pilih **Smooth Bead** atau **Stacked Dimes** dari thumbnail gaya las.
3. Pilih sumbernya: Curve, Selected Edges, dua mesh, atau **Draw Weld** untuk menggambar langsung pada permukaan.
4. Buat las, kemudian atur **Width** dan **Height** mengikuti ukuran modelmu. Gunakan **Roll** atau pilihan orientasi bila penampang belum menghadap permukaan yang benar.
5. Buka **03 Material → Finish**, lalu pilih **Polished Steel** untuk logam netral mengilap seperti pada render contoh.
6. Periksa hasil di **Material Preview** atau **Rendered**. Gunakan lampu atau lingkungan yang memberi pantulan terang agar bentuk sisiknya terbaca.

Untuk mengganti bentuk las yang sudah ada, pilih objek lasnya, pilih model baru, lalu klik **Update** jika Live Update dimatikan.

## Nilai awal preset

| Pengaturan | Smooth Bead | Stacked Dimes |
|---|---:|---:|
| Ripples | 32 | 144 |
| Spacing | 1.0 | 1.0 |
| Profile | 0.30 | 0.75 |
| Variation | 0.15 | 0.03 |

**Ripples adalah jumlah pengulangan di sepanjang jalur penuh**, bukan per meter. Pada satu lingkaran penuh, bagian yang terlihat dari satu sisi hanya mencakup sebagian pola. Naikkan Ripples untuk membuat sisik lebih rapat; turunkan bila jalurnya pendek. Spacing yang lebih besar mengurangi jumlah pengulangan efektif.

Gambar acuan memperlihatkan las yang cukup tipis dibanding pipa. Sebagai titik awal visual, coba Width sekitar **3–4% diameter pipa** dan Height sekitar **sepertiga Width**, lalu sesuaikan. Ini perkiraan proporsi dari gambar, bukan ukuran fisik yang terukur.

**Profile** mempertegas tonjolan dan alur. **Variation** menambah ketidakteraturan kecil. **Seed** membuat variasi tersebut bisa diulang. Smooth Bead tetap memiliki peralihan lebih lembut; Stacked Dimes mempertahankan bentuk sisik C.

Pergantian gaya mempertahankan Width, Height, Length, Roll, Seed, Quality, taper, serta material. Karena itu ukuran dan kilap hasil dapat berbeda dari contoh jika pengaturan sebelumnya berbeda. Finish dipilih terpisah agar pekerjaan materialmu tidak tertimpa saat mencoba bentuk lain.

## Polished Steel

Finish baru ini memakai warna abu-abu netral, Metallic 1.0, dan Roughness 0.17. Heat Tint dibuat nol, Micro Detail diturunkan menjadi 0.02, dan Glow dimatikan. Setelah memilih finish, semua nilai tersebut masih bisa diubah lagi.

Logam mengilap memantulkan lingkungan. Di scene yang gelap tanpa bidang atau lampu terang, las bisa terlihat hampir hitam. Untuk tampilan mendekati contoh, gunakan latar abu-abu gelap dan satu pantulan putih yang lebar. Sudut kamera, ukuran lampu, roughness, serta color management akan memengaruhi hasil.

## Kualitas dan batas bentuk

Mulai dari **Balanced**. Gunakan **High** untuk close-up atau render final; semakin banyak ripple, semakin banyak geometri yang dibutuhkan. Generator membatasi mesh dasar hingga 180.000 vertex. Modifier Subdivision tambahan dapat meningkatkan jumlahnya di atas batas tersebut.

Kedua gaya menutup ujung jalur terbuka dan menyambungkan loop secara periodik. Taper memengaruhi ujung jalur terbuka. Jalur yang berbelok terlalu tajam tetap dapat membuat las saling menembus jika Width atau Height terlalu besar; kecilkan ukurannya atau rapikan sumber.

## Tentang kemiripan dengan referensi

Acuan yang tersedia hanya dua gambar. Tidak ada mesh asli, ukuran, material, kamera, atau pencahayaan aslinya. Karena itu, rilis ini **tidak mengklaim kecocokan 100%**. Bentuk disusun dan diperiksa melalui render Blender, dengan fokus pada siluet, kelembutan tonjolan, bentuk sisik, dan kerapatannya.

Gambar contoh yang dibuat untuk rilis berasal dari geometri add-on ini. Script pembuat scene tersedia dalam source repository pada `tools/render_reference_models.py`; script memakai Blender, bukan generator gambar. Berkas `.blend` contoh menyimpan sumber jalur dan pengaturan las supaya kamu bisa memeriksa dan mengubahnya sendiri.

Delapan gaya lama tetap tersedia dengan identifier yang sama. Pengembangan ini menambahkan dua gaya dan satu finish, sambil mempertahankan kredit sumber awal proyek dalam CREDITS.md.
