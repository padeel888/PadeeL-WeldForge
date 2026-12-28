# Menyiapkan rilis GitHub

Source code ini dapat menghasilkan dua format instalasi dari kode yang sama. Pilih paket sesuai versi Blender. Status pengujian tiap versi dicatat pada dokumentasi kompatibilitas rilis.

| Paket | Penggunaan |
|---|---|
| `PadeeL-WeldForge_v1.3.0.zip` | Paket klasik yang direkomendasikan untuk Blender 2.82–4.1. ZIP memiliki folder `padeel_weldforge/` di dalamnya. |
| `PadeeL-WeldForge_v1.3.0_Extension.zip` | Paket Extension untuk Blender 4.2–5.3.1. ZIP memiliki manifest dan modul add-on pada tingkat teratas. |
| `PadeeL-WeldForge_GitHub_Source_v1.3.0.zip` | Source code, dokumentasi, tes, dan script build untuk repository GitHub. Ekstrak sebelum mengunggah isinya ke repository. |

Gunakan satu paket instalasi saja pada satu instalasi Blender. Jika sebelumnya PRO WELD STUDIO atau format lain PadeeL-WeldForge masih aktif, nonaktifkan terlebih dahulu.

## Membuat ZIP

Dari folder repository, jalankan:

```bash
python tools/build_release.py
```

Hasilnya ada di folder `dist/`. Script memakai Python 3.7 atau lebih baru, tanpa paket tambahan. Kode add-on tidak dijalankan saat membuat ZIP.

Untuk memilih paket atau lokasi hasil:

```bash
python tools/build_release.py --only extension --output-dir dist
python tools/build_release.py --only legacy --output-dir dist
python tools/build_release.py --only source --output-dir dist
```

Dokumen README, kredit, lisensi, dan changelog di root repository menjadi salinan yang dimasukkan ke kedua ZIP instalasi. Empat panduan fitur 1.3.0 dan preview Heat Zone juga disertakan di kedua installer. File cache, runtime Blender, log, dan arsip hasil build tidak ikut dikemas.

Pada paket Extension, script memindahkan fungsi metadata ke manifest dengan membuang deklarasi `bl_info` dari salinan `__init__.py` yang dikemas. Source aslinya tetap dapat dibangun sebagai add-on lama. Semua impor antar modul memakai impor relatif agar namespace Extension tetap valid.

## Memeriksa format Extension

Blender 4.2 atau lebih baru menyediakan validator native. Jalankan dengan executable Blender yang ingin dipakai:

```bash
blender --command extension validate dist/PadeeL-WeldForge_v1.3.0_Extension.zip
```

Validasi manifest memeriksa format paket; pengujian instalasi dan fungsi add-on tetap dilakukan terpisah. Periksa catatan kompatibilitas sebelum menuliskan klaim dukungan versi pada halaman rilis.

## Mengunggah ke GitHub

1. Ekstrak paket source, lalu upload isinya ke repository. README dan LICENSE sebaiknya langsung terlihat di halaman utama repository.
2. Buat GitHub Release dengan tag `v1.3.0` dan judul **PadeeL-WeldForge v1.3.0**.
3. Lampirkan kedua ZIP instalasi pada bagian Assets. Biarkan ZIP tetap utuh.
4. Jelaskan bahwa paket biasa dipakai untuk Blender lama, sedangkan paket Extension dipakai pada Blender 4.2 ke atas. Cantumkan versi yang benar-benar diuji.
5. Publikasikan setelah memeriksa hasil instalasi dan dokumentasinya.

GitHub juga menawarkan arsip source otomatis. Arahkan pengguna yang ingin memasang add-on ke ZIP instalasi pada Release Assets supaya struktur paket yang dipakai jelas.

## Kredit dan lisensi

Nama yang ditampilkan sebagai pengelola proyek adalah **PadeeL**. Riwayat kode asal dan atribusinya tetap dicatat di CREDITS.md. Sertakan LICENSE berisi GPL-3.0 dan pemberitahuan `GPL-3.0-or-later` ketika membagikan versi yang sudah dimodifikasi.

## Acuan format

- [Membuat Extension — Blender Manual](https://docs.blender.org/manual/en/latest/advanced/extensions/getting_started.html)
- [Add-on lama dan Extension — Blender Manual](https://docs.blender.org/manual/en/latest/advanced/extensions/addons.html)
- [Memasang add-on — Blender Manual](https://docs.blender.org/manual/en/latest/editors/preferences/addons.html)

## Workflow rilis v1.3.0 di GitHub

Repository ini menyertakan workflow **Publish PadeeL-WeldForge v1.3.0**. Workflow membangun ZIP klasik, Extension, source, dan daftar checksum SHA256 dari commit yang sama, lalu melampirkannya ke Release v1.3.0.

Workflow berjalan pada branch `main` ketika pesan commit memuat `[publish-v1.3.0]`, atau melalui tombol **Run workflow** di tab Actions. Push biasa tidak memublikasikan rilis. Workflow dibatasi pada repository `padeel888/PadeeL-WeldForge`; fork perlu menyesuaikan pembatas tersebut jika ingin menerbitkan rilis sendiri.

Jika Release v1.3.0 sudah ada, workflow mempertahankannya tanpa mengganti asset. Untuk rilis berikutnya, perbarui versi dan catatan rilis, lalu sesuaikan workflow ke versi baru.
