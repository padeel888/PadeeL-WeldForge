# PadeeL-WeldForge v1.0.1

Bikin detail las langsung di Blender: gambar jalurnya di permukaan model, ikuti Curve atau Selected Edges, atau ambil sambungan dari dua mesh. Rilis open source ini dikembangkan dan dikelola oleh **PadeeL**.

## Fitur utama

- **Draw Weld** untuk menggambar jalur las di permukaan mesh, termasuk beberapa stroke dalam satu sesi.
- **8 gaya las:** MIG, TIG, Stick, Spot, Seam, Rope, Zigzag, dan Bead.
- **Size/Roll** langsung di viewport untuk mengatur ukuran dan orientasi hasil.
- **Live Update**, pengaturan pola, variasi, dan taper ujung.
- **Material prosedural** dengan warna logam, roughness, heat tint, detail mikro, dan glow.
- **Refresh Source**, ekspor jalur ke Curve, serta Apply menjadi mesh statis.

## Pilih ZIP sesuai Blender kamu

| Blender | Download pada bagian Assets |
|---|---|
| **2.82–4.1** | `PadeeL-WeldForge_v1.0.1.zip` |
| **4.2–5.3.1** | `PadeeL-WeldForge_v1.0.1_Extension.zip` |

**ZIP instalasi tidak perlu diekstrak.** Pada Blender 2.82–4.1, pasang lewat **Edit → Preferences → Add-ons → Install…**. Pada Blender 4.2 ke atas, gunakan **Preferences → Get Extensions → menu kanan atas → Install from Disk…**.

Nonaktifkan instalasi sebelumnya terlebih dahulu, pasang paket baru, lalu restart Blender. Aktifkan PadeeL-WeldForge dan buka tabnya lewat tombol **N** di 3D Viewport. Gunakan satu format instalasi saja dalam satu Blender.

## Kompatibilitas dan pengujian

Target rilis ini adalah **Blender 2.82–5.3.1**. Fungsi utama serta adapter material/grafis lulus pengujian pada **2.82a, 2.93.18, 3.6.23, 4.2.23 LTS, 4.3.2, 4.5.18 LTS, dan 5.3.1**.

Alur Draw dan Size/Roll diuji pada 2.82a, 3.6.23, dan 5.3.1. Instalasi ZIP klasik lulus pada ketiga versi tersebut; instalasi Extension lulus pada 4.2.23 dan 5.3.1.

Tes dijalankan pada Blender asli dalam mode background di Linux x86-64. Event viewport dan sebagian state grafis disimulasikan. Tampilan desktop, mouse fisik, Windows/macOS, dan seluruh kombinasi GPU belum diuji langsung; tidak setiap patch dalam rentang target dijalankan. Rincian hasil tersedia di `docs/COMPATIBILITY_ID.md` dalam repository.

## Kredit dan kontribusi

Author dan maintainer yang ditampilkan adalah **PadeeL**. Riwayat kode PRO WELD STUDIO serta atribusi Antigravity / Pro Weld Studio tetap dicatat dalam `CREDITS.md`. Proyek didistribusikan dengan **GPL-3.0-or-later**.

Kalau menemukan bug, buka Issues dengan versi Blender, langkah untuk memunculkan masalah, serta pesan error atau screenshot. Ide fitur dan pull request juga dipersilakan.

- [Profil Discord PadeeL](https://discord.com/users/1153742490659205220)
- [Gabung server Discord](https://discord.gg/FUQxM5mER6)
