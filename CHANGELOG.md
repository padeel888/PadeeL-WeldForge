# Changelog

## PadeeL-WeldForge 1.3.0 — 2026-12-29

- Heat Zone pada permukaan sumber, dengan lebar, kekuatan, tepi lembut, variasi, dan empat palet; mengikuti trim dan jeda Stitch Weld.
- Pustaka preset pribadi dengan nama, favorit, thumbnail gaya, impor/ekspor JSON, serta validasi dan penyimpanan atomik.
- Smart Density memakai jarak pola dalam world units, termasuk skala objek; penyesuaian loop tersedia melalui Fit Closed Loop.
- Editor titik Edit Path langsung di viewport, dengan insert, delete, smooth, extend, reprojection, navigasi, serta undo dalam sesi dan pemulihan saat cancel.
- Edit Selected Welds menyalin kelompok pengaturan atau mengubah ukuran secara relatif; kegagalan batch memulihkan semua sasaran.
- Automatic Lightweight Preview menggunakan Draft saat mengedit dan menyelesaikan kualitas akhir setelah jeda, konfirmasi, save, atau render.
- Stitch Weld membuat segmen tertutup dengan panjang las, jeda, offset awal, variasi, dan taper ujung yang dapat diatur.
- Bake menggunakan Cycles CPU ke target terpisah; ekspor OBJ/MTL, BaseColor sRGB, Normal OpenGL (+Y), Roughness, Metalness, manifest, dan panduan Roblox.
- Mask Heat Zone dicampur dengan permukaan dasar sebelum PNG ditulis; feather dan strength parsial tetap memperlihatkan warna sumber tanpa tepi hitam.
- Transfer piksel memakai buffer float32 sekaligus untuk mempercepat komposisi dan ekspor tekstur beresolusi besar.
- Persiapan target dengan pengurangan geometri opsional; UV dibuat bila belum ada. Ekspor memakai folder baru dan membersihkan salinan sementara saat gagal.
- Show Result / Show Sources untuk membandingkan hasil bake dengan sumber detail.
- Panel, empat panduan baru, catatan rilis, preview Heat Zone, dan pengujian lintas versi diperbarui. Hasil dan batas validasi dicatat di docs/COMPATIBILITY_ID.md.
- Identitas PadeeL, metadata lama pws_*, atribusi sumber awal, dan GPL-3.0-or-later dipertahankan.

## PadeeL-WeldForge 1.2.0 — 2026-12-29

- Finish Titanium Heat Tint, dengan warna emas/ungu/biru/cyan dan detail brush prosedural.
- Kontrol Band Width dan Color Variation khusus titanium, tersimpan per objek las.
- Finish lama dan identifier material dipertahankan; Titanium ditambahkan sebagai pilihan ketujuh.
- Navigasi Draw Weld meneruskan orbit, pan, zoom, tombol tampilan, dan gesture yang didukung Blender.
- Pemulihan sesi jika pelepasan tombol ditangani oleh operator navigasi Blender.
- Stroke aktif diselesaikan sebelum navigasi; stroke berikutnya membaca tampilan terbaru.
- Petunjuk kontrol navigasi, demo titanium, dokumentasi, dan pengujian tambahan.

## PadeeL-WeldForge 1.1.0 — 2026-12-29

- Dua model baru: Smooth Bead dan Stacked Dimes, dengan generator terpisah dari delapan gaya lama.
- Thumbnail baru dari render geometri add-on yang sebenarnya.
- Finish Polished Steel untuk kilap logam netral tanpa heat tint.
- Default pola baru mempertahankan Width, Height, Roll, Seed, dan material pengguna.
- ID delapan gaya lama dipertahankan agar pengaturan scene tetap terbaca.
- Demo .blend, preview, panduan model, dan pengujian geometri/preset tambahan.
- Dua referensi hanya berupa gambar; kemiripan visual tidak dinyatakan sebagai kesamaan mesh asli 100%.

## PadeeL-WeldForge 1.0.1 — 2026-12-29

- Metadata author dan maintainer Extension ditampilkan sebagai PadeeL.
- Menargetkan Blender 2.82 sampai rilis stabil 5.3.1; lihat docs/COMPATIBILITY_ID.md untuk versi yang dijalankan.
- Enum gaya las menggunakan thumbnail statis dengan default TIG yang kompatibel dengan Blender lama.
- Traversal collection dan pembacaan split/corner normals menyesuaikan API lama dan baru.
- Ray casting memakai jarak terbatas dari ukuran sumber untuk menangani API BVH pada Blender 5.3.
- Adapter GPU/BLF menyediakan overlay pada API lama dan shader garis pada backend modern.
- Material menangani perbedaan socket Principled dan emission pada Blender lama.
- Paket add-on klasik serta Extension 4.2+ dibangun dari source fungsional yang sama.
- README, kontak Discord, panduan, serta laporan validasi diperbarui.
- Atribusi sumber awal dan GPL-3.0-or-later dicatat dalam CREDITS.md dan LICENSE.
- Versi publik 1.0.1 meneruskan basis PRO WELD STUDIO 2.1.0.

## 2.1.0 — 2026-12-28

### Surface drawing

- Draw Weld creates paths directly on evaluated mesh surfaces using left-mouse strokes.
- Multiple strokes per session, with Backspace removal and C to toggle closed loops.
- Each stroke stays on its initial source; surface misses and source changes break the stroke.
- Invalid stroke validation keeps the session open with an indexed message so other strokes are retained.
- Selected visible meshes are the default draw targets, with an optional Visible Meshes scope.
- Adjustable screen-space sample spacing and surface-reprojected smoothing.
- World-space path previews, hover indicator, compact HUD, and scoped viewport handlers.
- Source-local Draw references support bounded Refresh Source reprojection.

### Creation and adjustment

- Auto Adjust runs Size then Roll immediately after Generate or Draw; it can be disabled.
- One shared adjustment session handles new batches and existing welds.
- Starting from the sidebar anchors adjustment in the viewport to prevent an initial size jump.
- Middle-mouse, wheel, and emulated middle-mouse navigation remain available during the workflow.
- Cancel removes newly generated batches or restores exact existing mesh state and prior selection.
- Live Update and Auto Load preferences are restored when a session ends.
- Idempotent session and overlay cleanup for cancellation and add-on teardown.

### Interface and compatibility

- Prominent Generate and Draw Weld actions, plus the Auto Adjust toggle.
- Collapsible Draw Settings with concise Indonesian workflow hints.
- Draw source metadata remains visible while editing the resulting weld.
- Blender 3.6-compatible GPU/BLF helpers with shader-name fallback for later versions.
- Safe no-op overlays for background testing; no network access or external runtime dependencies.

## 2.0.0 — 2026-12-28

### Workflow and interface

- Installable, modular Blender 3.6 add-on package.
- Eight actual rendered style thumbnails with a native icon picker.
- Collapsible Source, Shape, Material, Quality, and Manage panels.
- Two-stage viewport adjustment: size, then roll; cancellation restores settings.
- Explicit Refresh Source, source selection, editable guide export, and reset.
- Active-object settings with automatic loading and debounced live updates.

### Paths and geometry

- Full source path snapshots; length trimming is applied once during generation.
- Separate connected components and closed loops stay separate and closed.
- Joint extraction keeps triangle-intersection connectivity and rejects far objects.
- Surface normal orientation, local axis options, roll, flip, and taper.
- Six connected continuous styles, including parametrically sculpted TIG/MIG.
- Closed Spot/Bead geometry with single poles and nondegenerate faces.
- Dedicated PWS_Heat UV layer for heat color across the seam.
- Quality levels and a bounded base mesh budget.
- Refresh matching survives source rename and changes in seam length ranking.

### Materials and persistence

- Independent owned materials and safe handling of Alt-D linked meshes.
- Adaptive Principled emission inputs for Blender 3.6 and 4.x.
- Source references and full path/settings saved inside .blend files.
- Safe evaluated mesh baking; no silent modifier-apply failure.
- Legacy v1 path/settings loading where stored data is still available.

### Verified

- Regression tests and rendered asset generation in official Blender 3.6.23.
- Additional geometry/path/material smoke tests on Blender 4.3.2.
- Only documented stable Blender/Python APIs; no external runtime dependencies.
