# Bake dan ekspor aset game — v1.3.0

Panel **06 Game Assets / Roblox** memindahkan detail las dan materialnya ke tekstur pada mesh tujuan yang lebih sederhana. Hasilnya berupa objek terpisah di Blender serta satu folder berisi mesh OBJ, material MTL, empat PNG, manifest, dan petunjuk pemasangan di Roblox.

Proses memakai **Cycles pada CPU**. Pengaturan renderer dan bake scene dikembalikan setelah proses selesai. Mesh, UV, dan material sumber diproses melalui salinan sementara; hasil bake tidak menggantikan objek sumber atau target yang kamu pilih.

## Heat Zone pada hasil bake

Warna, roughness, dan metalness Heat Zone dipadukan dengan permukaan sumber melalui mask yang mengikuti **Strength**, **Soft Edges**, dan pudarnya ujung segmen. Area yang transparan memakai nilai permukaan dasarnya, sehingga tepi warna tetap menyatu dengan badan pipa. Penggabungan dilakukan pada data linear sebelum gambar disimpan.

**Normal map memakai detail mesh sumber dan las.** Lapisan Heat Zone hanya memberi warna/material, sehingga permukaan tipis pendampingnya tidak dibake sebagai tonjolan tambahan pada normal map. Siluet hasil tetap mengikuti bentuk mesh target.

**Jika beberapa Heat Zone bertumpuk**, bake saat ini membaca lapisan Heat Zone yang paling depan pada ray target. Render Blender tetap memakai transparansi antarlapisan, sehingga campuran warna di area tumpang tindih dapat berbeda. Periksa area tersebut; sesuaikan **Total Width** agar halo tidak bertumpuk atau bake bagian yang bersangkutan secara terpisah.

## Mulai dari aset yang sudah diberi las

1. Selesaikan sesi **Draw Weld**, **Edit Path**, atau **Adjust** dengan Enter. Kembali ke **Object Mode**.
2. Pilih mesh sumber, misalnya badan pipa. Kamu juga boleh memilih weld yang masih terhubung ke mesh sumber.
3. Buka **06 Game Assets / Roblox**. Biarkan **Target Geometry** pada 1.0 untuk percobaan awal, lalu klik **Prepare Target from Source**.
4. Kolom **Low-detail Target** terisi dengan salinan mesh. Salinan ini disembunyikan agar tidak bertumpuk dengan sumber. Jika kamu sudah memiliki mesh low-poly sendiri, pilih objek itu langsung pada kolom tersebut.
5. Pilih mesh sumber atau las detail yang ingin dibake. Add-on juga mengikutkan weld yang terhubung ke sumber terpilih beserta Heat Zone-nya.
6. Mulai dengan **Texture Size 1024** dan **Samples 16**. Periksa UV target, **Ray Start Offset**, serta folder keluarannya.
7. Isi **Asset Name**, tentukan **Output Folder**, lalu klik **Bake + Export OBJ / PNG**.
8. Setelah selesai, gunakan **Show Result** untuk membandingkan hasil dan **Show Sources** untuk kembali ke model detail.

**Prepare Target from Source** menyalin satu mesh sumber. Jika asetmu terdiri dari beberapa objek dan ingin dijadikan satu hasil, siapkan mesh target yang mencakup seluruh aset terlebih dahulu. Fitur ini tidak membuat retopologi atau menyatukan seluruh sumber secara otomatis.

## Pengaturan bake

| Kontrol di panel | Kegunaan |
| --- | --- |
| Low-detail Target | Mesh tujuan yang bentuk dan UV-nya dipakai untuk membuat hasil bake. |
| Target Geometry | Rasio pengurangan geometri saat **Prepare Target from Source** dijalankan. Nilai 1.0 mempertahankan jumlah geometri sumber yang dievaluasi; nilai lebih kecil memakai Decimate pada salinan. |
| Texture Size | Ukuran setiap PNG: 512, 1024, 2048, atau 4096 piksel per sisi. |
| Samples | Sampel Cycles. Nilai lebih tinggi menambah pekerjaan bake. |
| UV Margin | Tambahan piksel di tepi pulau UV untuk membantu mencegah garis tepi saat tekstur difilter. |
| Ray Start Offset | Jarak awal ray di atas target. Gunakan nilai yang cukup untuk mencakup tinggi las dan lapisan Heat Zone di atasnya. |
| Generate Missing UV | Membuat UV pada salinan hasil bila target belum mempunyai UV. UV yang sudah ada tetap menjadi acuan. |
| Asset Name | Nama dasar mesh dan tekstur di folder hasil. Karakter yang tidak sesuai nama file dirapikan otomatis. |
| Output Folder | Folder induk untuk ekspor. Setiap bake memakai subfolder baru. |

Jika memakai lokasi yang diawali `//`, simpan `.blend` lebih dahulu agar lokasi relatif mengikuti folder proyek. Kamu juga bisa memilih lokasi absolut melalui pemilih folder Blender.

### Menyiapkan UV

Gunakan UV di dalam tile **0–1** dan sisakan jarak antar pulau. Pemeriksaan bake menolak koordinat tidak valid, UV di luar tile, atau UV tanpa luas. UV bertumpuk belum diperbaiki otomatis; rapikan secara manual bila beberapa bagian model membutuhkan detail yang berbeda.

**Generate Missing UV** memakai Smart UV Project hanya jika belum ada UV. Opsi ini bukan perintah untuk mengganti UV yang sudah kamu buat. Hasil ekspor memakai satu UV set dan triangulasi yang sama dengan target saat normal map dibake.

## File hasil

Contoh jika **Asset Name** diisi `Knalpot_Titanium`:

| File | Isi |
| --- | --- |
| `Knalpot_Titanium.obj` | Mesh hasil yang sudah ditriangulasi, dengan UV dan normal per sudut face. |
| `Knalpot_Titanium.mtl` | Referensi material dan tekstur untuk aplikasi yang mendukungnya. |
| `Knalpot_Titanium_BaseColor.png` | Warna permukaan dalam sRGB, tanpa pencahayaan studio yang dibake ke warna. |
| `Knalpot_Titanium_Normal.png` | Normal tangent-space **OpenGL, +Y**, sebagai data linear. |
| `Knalpot_Titanium_Roughness.png` | Kekasaran permukaan sebagai data linear. |
| `Knalpot_Titanium_Metalness.png` | Nilai metal sebagai data linear. |
| `manifest.json` | Versi generator/Blender, sumber dan target, ukuran tekstur, jumlah triangle, orientasi, dan nama file hasil. |
| `PANDUAN_ROBLOX.md` | Petunjuk singkat pemasangan peta tekstur pada SurfaceAppearance. |

PNG memakai data 8-bit per kanal. Ekspor OBJ menggunakan **sumbu Y ke atas**, menerapkan orientasi dan skala objek, serta menempatkan koordinat relatif terhadap origin target. Periksa ukuran dan orientasi saat mengimpor ke aplikasi tujuan.

Jika nama folder sudah ada, bake berikutnya memakai akhiran seperti `_001`. File lama tetap tersedia. File keluaran disiapkan di folder sementara dan baru dipindahkan ke folder hasil setelah seluruh ekspor selesai. Bake yang gagal membersihkan salinan dan file sementara. Undo Blender dapat mengembalikan perubahan scene; file yang sudah diekspor tetap ada di disk.

## Membandingkan di Blender

Objek hasil berada di collection **WeldForge_Baked_Assets**, dengan material PBR yang menghubungkan keempat tekstur. Setelah bake, objek ini disembunyikan di viewport dan render agar tidak menumpuk dengan sumber.

**Show Result** menampilkan hasil terbaru dan menyembunyikan sumber detailnya. **Show Sources** mengembalikan visibilitas sumber yang dicatat sebelum perbandingan dan menyembunyikan hasil bake. Gunakan Material Preview atau Rendered untuk menilai warna, kilap, dan detail normalnya.

File tekstur tetap berada di folder ekspor. Jika `.blend` dipindahkan ke komputer lain, bawa juga folder tekstur atau gunakan fasilitas **Pack Resources** Blender sebelum berbagi proyek.

## Memakai hasil di Roblox Studio

Impor OBJ melalui alat impor 3D Studio. Pada MeshPart hasil impor, tambahkan **SurfaceAppearance**, lalu unggah dan pasangkan gambar berikut:

| File WeldForge | Properti SurfaceAppearance |
| --- | --- |
| BaseColor | ColorMap |
| Normal | NormalMap |
| Roughness | RoughnessMap |
| Metalness | MetalnessMap |

Periksa pemasangan keempat peta setelah impor; dukungan MTL berbeda antar aplikasi. Blender dan Roblox juga mempunyai pengaturan pencahayaan dan satuan yang berbeda, jadi periksa ukuran aset serta tampilannya di scene tujuan. Rujukan resmi: [alur Blender ke Studio](https://create.roblox.com/docs/art/blender), [tekstur PBR](https://create.roblox.com/docs/art/modeling/surface-appearance), dan [spesifikasi tekstur](https://create.roblox.com/docs/art/modeling/texture-specifications).

## Jika hasilnya kurang sesuai

| Yang terlihat | Yang perlu diperiksa |
| --- | --- |
| Bagian las hilang atau ada area kosong | Pastikan target menutupi bagian sumber yang dimaksud. Sesuaikan Ray Start Offset agar ray mencakup detail las. |
| Detail dari sisi lain ikut terbake | Perkecil Ray Start Offset dan periksa bagian sumber yang saling berdekatan. Untuk area yang sulit dipisahkan, bake dalam beberapa bagian. |
| Garis pada tepi pulau UV | Periksa jarak pulau, UV Margin, dan resolusi tekstur. |
| Detail saling menimpa | Periksa UV bertumpuk dan gunakan UV yang sesuai untuk tiap bagian target. |
| Siluet las tampak terlalu rata dari samping | Normal map mengubah tampilan permukaan, bukan bentuk siluet. Pertahankan geometri yang diperlukan pada target. |
| Pesan material tidak didukung | Gunakan rangkaian permukaan berbasis Principled, Diffuse, atau Glossy yang didukung; node BSDF lain yang terhubung dapat ditolak. |

Keempat peta ini berfokus pada permukaan opak; tidak ada peta opacity terpisah. Transparansi visual Heat Zone digabungkan ke nilai material permukaan sebelum ekspor, dengan batas lapisan bertumpuk yang dijelaskan di atas. Animasi, rig, displacement sebagai geometri, dan peta emission Hot Metal Glow tidak ikut diekspor. Untuk hasil akhir, periksa sambungan tajam dan persilangan objek pada resolusi yang akan dipakai di game.

Pengujian fungsi bake dan ekspor menggunakan Cycles sebenarnya. Daftar versi yang dijalankan dan batas validasi rilis tersedia di [COMPATIBILITY_ID.md](COMPATIBILITY_ID.md).
