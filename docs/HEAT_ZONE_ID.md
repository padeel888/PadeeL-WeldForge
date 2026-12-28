# Heat Zone: warna titanium di sekitar las

Heat Zone menambahkan warna emas, ungu, biru, dan cyan pada area permukaan di sekitar jalur las. Cocok untuk detail pipa, knalpot, dan sambungan logam yang ingin diberi bekas warna panas.

Efek ini memakai lapisan mesh tipis yang diproyeksikan mengikuti permukaan sumber. Material, UV, dan bentuk objek sumber tetap bisa dipakai seperti biasa. Ini efek visual artistik; warna tidak dihitung dari suhu atau ketebalan oksida logam.

## Cara memakai

1. Buat las menggunakan **Draw Weld**, **Selected Edges**, atau sambungan dua mesh.
2. Pilih objek las yang ingin diatur.
3. Buka **03 Material → Heat Zone on Source**, lalu aktifkan checkbox pada judulnya.
4. Atur **Total Width**, **Strength**, dan **Soft Edges**.
5. Gunakan **Material Preview** atau **Rendered** untuk melihat transisi warna dan kilapnya. Mode Solid biasa belum menampilkan shader lengkap.

Pilih finish **Titanium Heat Tint** pada lasnya jika kamu ingin warna badan las dan area sekitarnya sama-sama memiliki variasi titanium. Heat Zone juga dapat dipakai bersama finish las lain.

## Pengaturan

| Kontrol | Kegunaan |
| --- | --- |
| Total Width | Lebar total area berwarna dari sisi kiri sampai kanan jalur. Ukurannya mengikuti satuan dunia Blender saat diperbarui. |
| Strength | Kekuatan lapisan warna. Nilai nol menonaktifkan lapisan. |
| Soft Edges | Kelembutan transisi ke material sumber di tepi area. |
| Variation | Sedikit variasi posisi pita warna sepanjang sambungan. |
| Palette | Pilihan Titanium, Soft Gold, Blue Titanium, atau Deep Purple. |

Untuk mulai mencoba, gunakan lebar Heat Zone sekitar **3–5 kali lebar las**, lalu sesuaikan dengan model dan pencahayaannya. Angka itu adalah titik awal artistik, bukan ukuran fisik baku.

## Jalur tertutup, Stitch Weld, dan transformasi

- Jalur tertutup memiliki warna dan variasi yang menyambung di titik awal/akhir.
- Pada jalur terbuka, lapisan memudar di kedua ujungnya.
- Jika **Stitch Weld** aktif, setiap segmen mendapat lapisannya sendiri dengan ujung lembut; jeda antarsegmen tetap kosong.
- **Length** ikut memangkas area Heat Zone sehingga lapisannya mengikuti bagian las yang ditampilkan.
- Lapisan diparentkan ke objek las sehingga ikut saat las atau parent-nya dipindah.
- Setelah bentuk sumber diubah atau sumber kedua dipindahkan sendiri, gunakan **Refresh Source** agar jalur dan lapisan diproyeksikan ulang.

## Menyimpan, menghapus, dan membuat objek statis

Heat Zone tersimpan di dalam `.blend` bersama mesh dan materialnya; tidak memerlukan file gambar eksternal. Mengubah pengaturan akan memperbarui lapisan yang dimiliki las itu saja. Las duplikat tetap dapat memiliki pengaturan sendiri.

Menonaktifkan Heat Zone atau menghapus las melalui add-on juga membersihkan lapisan pendampingnya. **Apply as Static Mesh** mempertahankan hasil yang terlihat dan membekukan lapisan bersama objek statis. Menonaktifkan add-on tidak menghapus hasil yang telah ada di scene.

## Hal yang perlu diketahui

Heat Zone memerlukan mesh sumber yang masih terhubung ke las. Las yang hanya berasal dari Curve belum memiliki permukaan tujuan; panel menampilkan penjelasan jika tidak ada mesh yang bisa diwarnai. Buat jalur di permukaan dengan Draw Weld bila kamu ingin memakai efek ini.

Proyeksi dibatasi pada permukaan yang dekat dengan jalur. Jalur yang jauh dari sumber, melintasi lubang besar, atau melewati lipatan ekstrem dapat membuat bagian lapisan tidak terbentuk. Perbaiki jalur atau bagi menjadi beberapa stroke yang mengikuti setiap permukaan.

Untuk ekspor game, gunakan alur baking yang menyertakan sumber, las, dan lapisan Heat Zone. File FBX saja tidak membawa seluruh shader prosedural Blender ke aplikasi lain.

## Validasi implementasi

Pengujian native mencakup proyeksi pada bidang dan pipa, UV dan transisi loop, empat palet, isolasi material/mesh sumber yang dipakai bersama, pembersihan data, duplikasi las, pembekuan statis, skala objek, pemotongan panjang, jeda Stitch Weld, serta sumber yang hilang. Skripnya berada di `tests/test_heat_zone.py`.

Preview dibuat dengan `tools/render_heat_zone_demo.py` menggunakan geometri dan shader add-on yang sama dengan hasil pemakaian sebenarnya.
