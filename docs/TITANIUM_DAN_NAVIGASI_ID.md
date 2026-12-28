# Titanium Heat Tint & navigasi saat Draw Weld

Mulai **PadeeL-WeldForge 1.2.0**, kamu bisa memberi detail las warna titanium emas, ungu, biru, dan cyan, lalu mengatur tampilannya lewat panel Material. Sesi Draw Weld juga tetap terbuka ketika kamu memutar, menggeser, atau memperbesar tampilan untuk mencapai sisi model yang lain.

## Mencoba warna titanium

1. Buat las seperti biasa, atau pilih objek las yang sudah ada.
2. Buka **N → PadeeL-WeldForge → 03 Material**.
3. Pada **Finish**, pilih **Titanium Heat Tint**.
4. Gunakan **Material Preview** atau **Rendered** agar material terlihat.
5. Kalau Live Update dimatikan, klik **Update** setelah mengubah pengaturan.

Finish ini bisa dipakai pada kesepuluh gaya las, termasuk Smooth Bead dan Stacked Dimes. Pilihan gaya mengatur bentuk, sedangkan pilihan finish mengatur materialnya.

| Kontrol | Yang berubah |
|---|---|
| **Heat Tint** | Kekuatan warna titanium. Nilai 0 memakai Base Color; nilai lebih tinggi memperjelas pita warna. |
| **Band Width** | Sebaran pita emas, ungu, biru, dan cyan di penampang las. |
| **Color Variation** | Ketidakteraturan kecil pada batas warna sepanjang jalur. Nilai kecil memberi pola lebih teratur. |
| **Roughness** | Ketajaman pantulan. Turunkan untuk kilap lebih tajam, naikkan untuk permukaan lebih lembut. |
| **Micro Detail** | Detail goresan halus pada permukaan logam. |
| **Base Color** | Warna metal dasar, terutama terlihat saat Heat Tint diturunkan. |

Preset dimulai dengan **Metallic 1.0**, **Roughness 0.20**, **Heat Tint 0.92**, **Band Width 1.0**, **Color Variation 0.12**, dan **Micro Detail 0.025**. Glow mati saat preset dipilih. Semua nilai masih bisa kamu ubah lagi.

Warna dibuat secara prosedural menggunakan koordinat las yang tersimpan. Pita mengikuti jalur dan penampang las, termasuk loop tertutup. Kamu tidak perlu mencari atau memasang gambar tekstur tambahan.

### Supaya hasilnya terbaca

Gunakan lingkungan atau lampu yang memberi pantulan terang pada logam. Satu area light memanjang cukup untuk mulai mencoba. Hindari seluruh permukaan menjadi putih karena pantulan yang terlalu kuat; warna emas/ungu/biru lebih mudah dilihat di bagian yang masih memiliki gradasi cahaya.

Area yang diberi warna adalah **mesh las**. Finishing badan pipa diatur melalui material objek pipanya. Pada demo, badan pipa memakai metal netral agar warna pada detail las mudah dibandingkan.

Palet mengikuti tampilan pada foto referensi. Ini pengaturan visual untuk membuat aset, bukan simulasi temperatur atau ketebalan lapisan oksida titanium.

## Menggeser tampilan saat menggambar

Klik **Draw Weld**, pindahkan pointer ke area model, lalu gunakan kontrol berikut dengan keymap Blender standar:

| Gerakan | Kontrol |
|---|---|
| Menggambar | Tahan **klik kiri**, lalu drag di atas permukaan. |
| Memutar tampilan / orbit | Tahan **tombol tengah mouse (MMB)**, lalu gerakkan mouse. |
| Menggeser tampilan / pan | Tahan **Shift + MMB**, lalu gerakkan mouse. |
| Memperbesar atau memperkecil | Putar **roda mouse**, atau tahan **Ctrl + MMB** sambil menggerakkan mouse. |
| Mengganti sudut tampilan | Gunakan tombol **Numpad** sesuai keymap Blender. |
| Membuat hasil las | Tekan **Enter**. |
| Membatalkan sesi | Tekan **Esc** atau klik kanan. |

**Cara yang paling nyaman:** gambar satu bagian, lepaskan klik kiri, geser atau putar tampilan, lalu drag klik kiri lagi untuk bagian berikutnya. Stroke yang selesai tetap tersimpan sampai kamu menekan Enter.

Jika navigasi dimulai ketika sebuah stroke masih berjalan, stroke itu diselesaikan lebih dahulu. Setelah navigasi, klik dan drag lagi untuk memulai stroke berikutnya. Gerakan kamera tidak disambungkan menjadi garis las yang melintasi ruang kosong.

Navigasi juga tersedia pada tahap **Size / Roll** setelah pembuatan las. Setelah menggeser tampilan, lanjutkan penyesuaian lalu konfirmasikan seperti biasa.

### Mouse tanpa tombol tengah

Kamu bisa memakai **Emulate 3 Button Mouse** di pengaturan Input Blender, lalu menggunakan **Alt + klik kiri** sebagai tombol tengah. Kombinasikan dengan Shift untuk pan atau Ctrl untuk zoom sesuai keymap. Gerakan trackpad yang diteruskan Blender sebagai pan/zoom juga diteruskan oleh add-on.

Add-on menggunakan navigasi viewport dan keymap Blender. Ini membantu kamu melihat sisi model yang berbeda selama menggambar; pengaturan tersebut tidak membuat animasi objek Camera.

## Apa yang diperbaiki pada 1.2.0?

- Sesi gambar dapat pulih ketika operasi navigasi Blender menangani pelepasan tombol mouse lebih dahulu.
- Stroke aktif diselesaikan sebelum navigasi, sehingga gerakan memutar atau menggeser tampilan tidak ikut menjadi goresan.
- Ray untuk stroke berikutnya membaca keadaan tampilan yang sudah diperbarui.
- Tombol tampilan, trackpad, dan beberapa event perangkat navigasi diteruskan ke Blender.
- Petunjuk Orbit, Pan, dan Zoom tersedia pada header, status bar, overlay, serta Draw Settings.

Rincian pengujian dan batas cakupannya tersedia di **COMPATIBILITY_ID.md** dan `validation_results.json` dalam folder docs source repository.
