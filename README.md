# PadeeL Weld

**Draw. Weld. Create.**

![Version](https://img.shields.io/badge/Version-1.1.0-blue?style=flat-square)
![Blender](https://img.shields.io/badge/Blender-3.6.x-orange?style=flat-square&logo=blender)
![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-GPL--3.0-green?style=flat-square)
![Open Source](https://img.shields.io/badge/Open%20Source-Yes-brightgreen?style=flat-square)

## 📖 About

**PadeeL Weld** adalah add-on Blender yang dirancang untuk mempermudah pembuatan detail las 3D secara prosedural, tanpa harus modeling setiap bagian secara manual.

Mulai dari sambungan pipa, rangka besi, mesin, hingga berbagai aset industrial, kamu bisa membuat detail las dengan lebih cepat dan tetap punya kontrol penuh terhadap hasilnya.

Cukup pilih objek atau gambar jalur las langsung di permukaan mesh, sesuaikan pengaturannya, dan buat detail sesuai kebutuhanmu.

Dibuat untuk membantu workflow hard-surface artist, 3D modeler, environment artist, dan game developer.

**Less manual modeling. More creative freedom.**

---
## 💬 Contact & Community

Punya pertanyaan, menemukan bug, atau punya ide fitur baru
untuk PadeeL Weld? Jangan ragu untuk menghubungi saya
atau bergabung dengan komunitas Discord.

[![Discord Profile](https://img.shields.io/badge/Contact-PadeeL-5865F2?style=for-the-badge&logo=discord&logoColor=white)](https://discord.com/users/1153742490659205220)
[![Discord Server](https://img.shields.io/badge/Join-Discord%20Server-5865F2?style=for-the-badge&logo=discord&logoColor=white)](https://discord.gg/FUQxM5mER6)

Terbuka untuk feedback, saran fitur, diskusi,
dan berbagai peluang kolaborasi.

Let's build something awesome together!

---

## ✨ Key Features

| Fitur | Deskripsi |
|---|---|
| Draw Weld | Gambar jalur las langsung di permukaan objek menggunakan mouse. |
| Auto Weld | Deteksi sambungan antara dua objek secara otomatis. |
| 8 Welding Styles | Pilihan gaya las dengan karakteristik yang berbeda. |
| Interactive Controls | Atur ukuran dan rotasi langsung di viewport. |
| Live Update | Lihat perubahan hasil las secara langsung. |
| Customizable Geometry | Atur lebar, ketebalan, panjang, dan jarak pola las. |
| Procedural Materials | Material logam dengan efek heat tint yang bisa disesuaikan. |
| Surface Alignment | Orientasi las mengikuti permukaan objek. |
| Refresh Source | Perbarui jalur las setelah objek sumber mengalami perubahan. |
| Non-Destructive Workflow | Edit hasil las tanpa merusak objek aslinya. |
| Quality Settings | Sesuaikan tingkat detail geometri dengan kebutuhan proyek. |
| Apply Weld | Ubah hasil las prosedural menjadi mesh biasa. |

---

## 🔥 Welding Styles

PadeeL Weld menyediakan 8 gaya las yang bisa kamu sesuaikan dengan kebutuhan modeling.

| Style | Karakteristik |
|---|---|
| MIG | Pola las berulang dengan tampilan industrial. |
| TIG | Pola las halus, rapi, dan berlapis. |
| Stick | Pola las kasar dengan variasi bentuk organik. |
| Spot | Titik-titik las pada permukaan objek. |
| Seam | Sambungan las memanjang dan menyatu. |
| Rope | Pola las menyerupai lilitan tali. |
| Zigzag | Pola las dengan gerakan menyamping. |
| Bead | Butiran las yang tersusun berulang. |

Setiap gaya memiliki pengaturan yang bisa disesuaikan, jadi kamu tidak terbatas pada satu bentuk preset saja.

---

## 📦 Installation

1. Buka halaman **Releases** pada repository ini.
2. Download file ZIP versi terbaru.
3. Buka Blender.
4. Masuk ke **Edit → Preferences → Add-ons**.
5. Klik **Install**.
6. Pilih file ZIP yang sudah di-download.
7. Aktifkan add-on melalui checkbox.
8. Kembali ke 3D Viewport dan tekan **N** untuk membuka sidebar.
9. Buka tab **PRO WELD STUDIO**.

> Tidak perlu mengekstrak file ZIP sebelum instalasi.

Jika sebelumnya sudah menggunakan versi lama, nonaktifkan versi tersebut sebelum memasang versi terbaru.

---

## 🚀 Getting Started

### Method 01 — Automatic Weld

Cara cepat untuk membuat las di antara dua objek.

1. Pilih dua objek mesh yang memiliki area sambungan.
2. Buka panel add-on.
3. Pilih welding style yang diinginkan.
4. Klik **Generate**.
5. Gerakkan mouse untuk mengatur ukuran.
6. Klik kiri untuk lanjut mengatur rotasi.
7. Klik kiri sekali lagi untuk menyelesaikan.

### Method 02 — Draw Weld

Buat jalur las secara bebas langsung di permukaan objek.

1. Pilih objek mesh dalam Object Mode.
2. Klik **Draw Weld**.
3. Tahan klik kiri dan gambar jalur las pada permukaan objek.
4. Lepaskan mouse setelah selesai menggambar.
5. Tekan **Enter** untuk menghasilkan las.
6. Sesuaikan ukuran dan rotasinya.

### Method 03 — Selected Edges

Cocok untuk membuat las dengan jalur yang lebih presisi.

1. Pilih objek mesh.
2. Masuk ke Edit Mode.
3. Pilih edge yang ingin dijadikan jalur las.
4. Gunakan source mode **Selected Edges**.
5. Klik **Generate**.

### Method 04 — Curve

Gunakan objek curve sebagai jalur las untuk mendapatkan bentuk yang lebih fleksibel.

1. Buat atau pilih objek curve.
2. Gunakan source mode **Curve**.
3. Pilih welding style.
4. Klik **Generate**.

---

## ⌨️ Controls

| Kontrol | Fungsi |
|---|---|
| Left Mouse | Menggambar jalur las atau konfirmasi pengaturan. |
| Mouse Movement | Mengatur ukuran dan rotasi saat mode adjustment aktif. |
| Enter | Konfirmasi jalur atau pengaturan. |
| Esc | Membatalkan proses. |
| Right Mouse | Membatalkan proses. |
| Backspace | Menghapus stroke terakhir saat menggambar. |
| C | Mengaktifkan atau menonaktifkan closed loop saat menggambar. |
| Middle Mouse | Navigasi viewport. |
| Scroll Wheel | Zoom viewport. |

---

## 🎨 Material & Customization

PadeeL Weld tidak hanya menghasilkan geometri las, tetapi juga menyediakan material prosedural yang bisa disesuaikan.

**Geometry Settings**

- Width
- Thickness
- Length
- Spacing
- Surface Offset
- Rotation
- Randomness
- Pattern Density

**Material Presets**

- Raw Metal
- Stainless Steel
- Dark Steel
- Burnt Metal
- Industrial Weld

**Material Settings**

- Base Color
- Metallic
- Roughness
- Heat Tint
- Emission

Kamu bisa membuat tampilan las yang bersih, mengilap, kasar, gelap, atau memiliki efek perubahan warna akibat panas.

---

## 🛠️ Use Cases

PadeeL Weld cocok digunakan untuk berbagai kebutuhan, seperti:

- Hard-surface modeling
- Industrial environments
- Mechanical assets
- Pipes and metal structures
- Automotive modeling
- Game assets
- Props and machinery
- 3D visualization

---

## 💻 Compatibility

| Information | Details |
|---|---|
| Blender Version | 3.6.x |
| Add-on Version | 2.1.0 |
| Language | Python |
| External Dependencies | Tidak diperlukan |
| License | GPL-3.0-or-later |

Versi ini telah diuji secara otomatis menggunakan Blender 3.6.23. Kompatibilitas dengan Blender versi lain belum dijamin.

Pengujian manual seluruh interaksi viewport masih perlu dilakukan. Untuk sambungan objek yang kompleks, gunakan Draw Weld, Selected Edges, atau Curve agar hasilnya lebih terkontrol.

---

## 📌 Roadmap

Beberapa ide pengembangan untuk versi berikutnya:

- [ ] Dukungan resmi Blender 4.x dan versi terbaru.
- [ ] Lebih banyak welding styles.
- [ ] Custom weld presets.
- [ ] Preset import dan export.
- [ ] Peningkatan performa untuk mesh kompleks.
- [ ] Peningkatan deteksi sambungan otomatis.
- [ ] Penyempurnaan UI dan UX.
- [ ] Dokumentasi dan video tutorial.

Roadmap ini bisa berubah seiring perkembangan add-on dan masukan dari pengguna.

---

## 🐛 Feedback & Bug Reports

Menemukan bug, punya saran, atau ingin mengusulkan fitur baru?

Silakan buka **Issues** pada repository ini.

Saat melaporkan bug, sertakan versi Blender, versi add-on, langkah untuk memunculkan masalah, dan screenshot jika diperlukan.

Setiap masukan sangat membantu pengembangan PadeeL Weld agar menjadi lebih baik.

---

## 🤝 Contributing

PadeeL Weld merupakan proyek open-source.

Kontribusi berupa perbaikan bug, optimasi kode, dokumentasi, ide fitur, maupun peningkatan workflow sangat terbuka.

Kamu bisa melakukan fork repository ini dan mengirimkan pull request.

---

## 📄 License

PadeeL Weld didistribusikan menggunakan lisensi **GNU General Public License v3.0 or later (GPL-3.0-or-later)**.

Kamu bebas menggunakan, mempelajari, memodifikasi, dan mendistribusikan add-on ini selama mengikuti ketentuan lisensi yang berlaku.

Lihat file LICENSE untuk informasi selengkapnya.

---

## 👤 Credits

**PadeeL**

Project development & maintenance.

Portfolio: https://padeelstudio.padeelstudio.workers.dev/

Dikembangkan dari proyek PRO WELD STUDIO dengan tetap menghormati lisensi dan atribusi pengembang asli.

---

## ⭐ Support the Project

Kalau add-on ini membantu workflow kamu, jangan lupa berikan star pada repository ini.

Dukungan, feedback, dan kontribusi kamu sangat berarti untuk perkembangan PadeeL Weld.

**Made for artists, by an artist.**

**PadeeL Weld — Draw. Weld. Create.**
