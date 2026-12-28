# Preset sendiri, edit banyak las, dan preview ringan

Fitur ini tersedia mulai PadeeL-WeldForge 1.3.0. Ketiganya membantu pekerjaan yang memiliki banyak sambungan atau pengaturan yang sering dipakai ulang.

## Simpan preset sendiri

Atur bentuk dan material di panel seperti biasa. Buka **Preset Library**, isi **Name**, lalu klik **Save New**. Preset menyimpan pengaturan bentuk, ukuran, pola, kualitas, material, dan Heat Zone. Sumber objek, pilihan objek, dan jalur gambar tidak disimpan sebagai bagian preset.

Untuk memakainya, pilih nama preset dan klik **Load**. Jika ada las aktif yang masih bisa diedit, pengaturannya diterapkan pada las tersebut. Jika tidak ada las aktif, pengaturan menjadi pilihan untuk las berikutnya. Nama yang sudah ada mendapat akhiran angka saat disimpan sebagai preset baru.

Tombol favorit menandai preset dengan bintang di daftar. Gunakan filter favorit untuk memperpendek daftar. Gambar kecil pada daftar mengikuti gaya las preset tersebut. **Rename** memakai teks dari kolom Name; **Delete** menghapus preset yang dipilih dari pustaka pribadi.

Preset disimpan dalam folder konfigurasi pengguna Blender, terpisah dari folder instalasi add-on. Mengganti ZIP add-on tidak mengganti pustaka tersebut. Blender yang memakai folder konfigurasi berbeda memiliki pustakanya masing-masing; gunakan ekspor dan impor untuk memindahkannya.

### Berbagi lewat Discord atau pindah komputer

1. Pilih preset lalu klik **Export JSON**.
2. Tentukan nama file dan folder tujuan. Aktifkan **All Presets** pada pemilih file jika ingin mengekspor seluruh pustaka.
3. Kirim file JSON tersebut kepada pengguna lain.
4. Penerima memilih **Import JSON** di WeldForge.

Impor membuat salinan jika nama atau identitas preset sudah ada. Isi pustaka lama tetap tersimpan. File preset hanya berisi data JSON; tidak menjalankan skrip Python. Nilai, pilihan gaya, jumlah elemen warna, ukuran file, dan format diperiksa sebelum pustaka diperbarui. Jika file konfigurasi rusak, add-on melaporkan kesalahan dan tidak menimpanya dengan pustaka kosong.

## Ubah beberapa las sekaligus

Pilih las-las yang ingin diubah dalam **Object Mode**, lalu buka **05 Manage Weld → Edit Selected Welds**. Objek sumber biasa yang ikut terseleksi tidak menjadi sasaran perubahan. Operasi dibatasi sampai 128 las per batch.

**Copy Active Settings** menyalin kelompok pengaturan dari panel ke semua las yang dipilih. Centang kelompok yang diperlukan:

| Kelompok | Isi |
|---|---|
| Width / Height | Lebar dan tinggi |
| Material / Heat Zone | Finish, warna, roughness, efek panas, dan pengaturan Heat Zone |
| Density / Stitch | Jumlah atau jarak pola, serta bagian las dan jeda Stitch |
| Orientation / Offset | Roll, orientasi normal, flip, dan posisi di atas permukaan |
| Shape / Quality | Gaya, profil, variasi, taper, panjang yang ditampilkan, dan kualitas geometri |

**Relative Size** mengalikan lebar dan tinggi berdasarkan ukuran masing-masing las. Contoh: **1.10** membuat setiap las 10% lebih besar; **0.90** membuatnya 10% lebih kecil. Perbandingan ukuran antar las tetap terjaga.

Klik **Apply to Selected Welds**. Operasi memakai Undo Blender. Bila satu las gagal dibangun, seluruh sasaran dikembalikan ke mesh, material, pengaturan, dan Heat Zone sebelum batch tersebut.

## Preview ringan otomatis

Aktifkan **Automatic Lightweight Preview** pada bagian kualitas. Saat slider bentuk atau editor interaktif mengubah geometri, WeldForge menampilkan mesh Draft sementara. **Final Detail Delay** mengatur jeda sebelum kualitas pilihan pengguna dibangun kembali setelah pengaturan berhenti berubah.

Kualitas akhir tetap mengikuti **Quality**, **Radial Segments**, **Subdivision**, dan **Bevel**. Preview sementara tidak mengganti pengaturan kualitas yang tersimpan pada las. Konfirmasi editor, proses simpan, dan render menyelesaikan geometri pada kualitas akhir. Membatalkan editor mengembalikan keadaan sebelum pengeditan.

Panel menampilkan jumlah vertex dan perkiraan triangle pada mesh yang sedang terlihat. Angka itu berasal dari mesh dasar; modifier seperti Subdivision dapat menambah geometri hasil evaluasi.

Preview membantu mengurangi pekerjaan selama pengeditan, tetapi jumlah sambungan, kepadatan pola, dan panjang jalur tetap memengaruhi beban Blender. Untuk objek sangat rinci, sesuaikan kualitas akhir dan kepadatan sesuai kebutuhan aset.
