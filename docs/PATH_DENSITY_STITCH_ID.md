# Jalur, jarak pola, dan Stitch Weld — v1.3.0

## Smart Density

Di **02 Shape**, pilih **Density**:

- **Fixed Count** mempertahankan cara kerja proyek lama: jumlah pola dibagi nilai Spacing.
- **Physical Spacing** memakai jarak antar pola dalam satuan panjang Blender. Misalnya, isi `2 mm` untuk sisik yang berjarak sekitar dua milimeter pada model berskala nyata.

Jarak diukur sepanjang jalur dalam ruang dunia, termasuk skala objek yang belum di-Apply. Jalur yang panjang mendapat lebih banyak pola. Untuk pola kontinu pada jalur terbuka, pengulangan terakhir boleh tidak lengkap sehingga jarak tetap sesuai nilai yang diminta. Pada loop, **Fit Closed Loop** menyesuaikan jumlah pengulangan menjadi bilangan bulat agar pertemuan akhir rapi. Jarak hasil penyesuaian dapat sedikit berbeda dari nilai masukan.

Spot dan Bead menggunakan jumlah titik bulat karena satu bead tidak dapat dibagi. Untuk kedua gaya tersebut, jarak pusat mendekati nilai yang diminta; margin di ujung juga memperhitungkan ukuran bead.

Pengaturan satuan Scene menentukan bagaimana panjang ditampilkan. Gunakan ukuran model yang sesuai; nilai `2 mm` pada model raksasa akan meminta sangat banyak detail. Bila batas detail terlampaui, add-on memberi pesan untuk memperbesar jarak atau mengurangi kualitas/jumlah radial, bukan diam-diam mengganti jarak pola.

## Stitch Weld

Aktifkan **Stitch Weld** untuk membuat bagian las memanjang yang diselingi bagian kosong.

| Pengaturan | Fungsi |
| --- | --- |
| Weld Length | Panjang setiap bagian las. |
| Gap Length | Jarak kosong antar bagian. Nilai nol mengembalikan jalur kontinu. |
| Start Offset | Menggeser posisi awal pola sepanjang jalur. |
| Variation | Variasi panjang yang konsisten untuk Seed yang sama. |
| End Taper | Membentuk ujung yang lebih lembut pada setiap bagian. |

Contoh: **Weld Length 3 cm** dan **Gap Length 2 cm**. Setiap bagian memiliki permukaan tertutup dan penutup ujung. Tidak ada geometri las tersembunyi yang menghubungkan bagian kosong. Loop yang melewati awal jalur digabung sebagai satu bagian ketika bagian tersebut memang saling tersambung.

Batas satu weld adalah 128 bagian stitch dan 180.000 vertex dasar. Modifier Subdivision dapat menambah jumlah akhir. Start Offset yang membuat seluruh jalur pendek berada di area kosong akan menampilkan pesan agar Start Offset atau Weld Length diubah.

## Edit Path

Pilih objek las yang masih editable, lalu klik **Edit Path**. Titik berwarna biru adalah titik kontrol; titik terpilih berwarna emas. Hasil las mengikuti perubahan jalur. Pada sumber mesh, jalur hasil disampel dan diproyeksikan kembali ke permukaan Source A. Untuk sumber Curve tanpa mesh, pergerakan mengikuti bidang pandang pada kedalaman titik terpilih.

| Kontrol | Tindakan |
| --- | --- |
| Klik kiri lalu drag | Memilih dan memindahkan titik. |
| Ctrl + klik kiri | Menyisipkan titik pada bagian jalur terdekat. |
| Pilih titik awal/akhir, lalu Shift + klik kiri | Melanjutkan jalur dari ujung yang dipilih. |
| X / Delete / Backspace | Menghapus titik terpilih. |
| S | Menghaluskan titik terpilih. |
| Shift + S | Menghaluskan seluruh jalur sambil mempertahankan ujung terbuka. |
| R | Menempelkan kembali titik ke permukaan sumber mesh. |
| C | Mengubah jalur terbuka menjadi loop, atau sebaliknya. |
| Ctrl + Z | Mengembalikan satu langkah edit titik; tersedia sampai 64 langkah dalam sesi. |
| Enter | Menyimpan hasil edit dan mengembalikan kualitas akhir. |
| Esc / klik kanan | Membatalkan seluruh sesi dan memulihkan weld sebelumnya. |
| MMB / Shift + MMB / roda mouse | Memutar tampilan, menggeser tampilan, dan zoom. |

Navigasi menghentikan drag titik. Klik titik kembali untuk melanjutkan setelah menggeser tampilan. Area panel samping tidak dianggap sebagai tempat meletakkan titik. Tekan Enter sebelum memakai Ctrl + S untuk menyimpan; selama editor aktif, Ctrl + S menampilkan pengingat dan tidak menghaluskan jalur. Save atau render yang dipanggil dari luar editor menyelesaikan transaksi yang valid terlebih dahulu. Jika transaksi gagal, kondisi sebelumnya dipulihkan sebelum file ditulis.

Titik kontrol disimpan terpisah dari sampel jalur dan vertex geometri. Membuka Edit Path lagi akan menampilkan titik kontrol yang sama, bukan seluruh vertex mesh hasil. **Refresh Source** pada jalur yang sudah diedit memproyeksikan jalur tersebut kembali; titik kontrol kemudian mengikuti baseline hasil refresh.

Editor mempertahankan minimal dua titik untuk jalur terbuka atau tiga titik untuk loop. Titik bertetangga tidak boleh menumpuk. Satu jalur mendukung maksimal 2.048 titik kontrol. Jalur yang melintasi celah permukaan akan ditolak; buat weld terpisah untuk permukaan yang terputus.

## Cakupan pengujian

Pengujian memakai Blender sungguhan untuk geometri, manifold dan penutup ujung, jarak pada skala tidak seragam, BVH permukaan, penyimpanan titik, serta pemulihan mesh dan pengaturan setelah cancel. Alur mouse/navigasi menggunakan event yang dikendalikan oleh pengujian; ini tidak menggantikan pengujian mouse fisik di setiap sistem operasi/GPU.
