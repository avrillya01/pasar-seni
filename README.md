# Pasar Seni: Secure Containerized Application

Aplikasi web sederhana untuk **pendaftaran tenant (lapak) acara Pasar Seni**. Dibuat untuk Tugas Personal UAS Cloud Computing: *Build → Containerize → Test → Secure → Document*.

Semua data di aplikasi ini adalah **data dummy**.

## Fitur

| Peran | Siapa | Yang bisa dilakukan |
|---|---|---|
| **ADMIN** | Panitia | Dashboard ringkasan, kelola lapak (tambah, ubah, hapus), kurasi pendaftar (terima/tolak dan pilih lapak), hapus pendaftar, lihat audit log |
| **USER** | Seniman | Buat akun, mendaftar sebagai tenant, melihat status pendaftarannya sendiri |

## Screenshot Aplikasi

**Halaman login.** Semua halaman aplikasi baru bisa dibuka setelah login.

![Halaman login](screenshots/07-halaman-login.png)

**Dashboard ADMIN (panitia).** Menu Kelola Lapak, Kurasi Pendaftar, dan Audit Log hanya ada di sini.

![Dashboard admin](screenshots/08-login-berhasil-admin.png)

**Dashboard USER (seniman).** Seniman hanya melihat pendaftarannya sendiri.

![Dashboard seniman](screenshots/10-rbac-dashboard-seniman.png)

**Login gagal.** Password salah ditolak.

![Login gagal](screenshots/09-login-gagal-admin.png)

**Akses ditolak.** Seniman yang mengetik alamat `/admin/lapak` mendapat 403.

![Akses ditolak](screenshots/11-akses-ditolak-403.png)

**Container berjalan** dengan status `healthy`.

![Hasil docker ps](screenshots/05-docker-ps-v2.png)

**Hasil pengujian keamanan:** 5 dari 5 test lulus.

![Hasil pengujian keamanan](screenshots/14-hasil-security-testing.png)

### Daftar Lengkap Screenshot

Semua gambar ada di folder [screenshots](screenshots).

| No | Screenshot | File |
|---|---|---|
| 1 | Source code aplikasi | [lihat](screenshots/01-source-code.png), [lebih dekat](screenshots/01-source-code-dekat.png) |
| 2 | Dockerfile | [versi 1](screenshots/02-dockerfile-v1.png), [versi 2](screenshots/02-dockerfile-v2.png), [versi 2 bagian 1](screenshots/02-dockerfile-v2-bagian-1.png), [versi 2 bagian 2](screenshots/02-dockerfile-v2-bagian-2.png) |
| 3 | Proses `docker build` | [versi 1](screenshots/03-docker-build-v1.png), [versi 2](screenshots/03-docker-build-v2.png) |
| 4 | Hasil `docker images` | [lihat](screenshots/04-docker-images.png) |
| 5 | Hasil `docker ps` | [versi 1](screenshots/05-docker-ps-v1.png), [versi 2](screenshots/05-docker-ps-v2.png) |
| 6 | Aplikasi berjalan melalui browser | [lihat](screenshots/06-aplikasi-di-browser.png) |
| 7 | Halaman login | [lihat](screenshots/07-halaman-login.png) |
| 8 | Login berhasil | [admin](screenshots/08-login-berhasil-admin.png) |
| 9 | Login gagal | [admin](screenshots/09-login-gagal-admin.png), [seniman](screenshots/09-login-gagal-seniman.png) |
| 10 | Authorization/RBAC | [menu USER](screenshots/10-rbac-dashboard-seniman.png), [menu ADMIN](screenshots/08-login-berhasil-admin.png) |
| 11 | Akses yang ditolak | [403](screenshots/11-akses-ditolak-403.png) |
| 12 | Konfigurasi security container | [versi 1: root](screenshots/12-container-v1-root.png), [versi 2: bukan root](screenshots/12-container-v2-bukan-root.png) |
| 13 | Security assessment matrix | [lihat](screenshots/13-security-assessment-matrix.png) |
| 14 | Hasil security testing | [lihat](screenshots/14-hasil-security-testing.png) |

Bukti kelemahan versi 1 (sebelum diamankan): [data terbuka tanpa login](screenshots/bukti-v1-data-terbuka-tanpa-login.png), [menambah lapak tanpa login](screenshots/bukti-v1-tambah-lapak-tanpa-login.png), [menghapus lapak tanpa login](screenshots/bukti-v1-hapus-lapak-tanpa-login.png), [secret tertulis di kode](screenshots/bukti-v1-secret-di-kode.png).

## Teknologi

- Python 3.12 + Flask 3.1
- SQLite (file database di folder `data/`)
- Docker (image dasar `python:3.12-slim`)

## Struktur Folder

```
pasar-seni/
├── app.py                  # kode aplikasi Flask
├── requirements.txt        # daftar library (versi dikunci)
├── Dockerfile              # resep membuat image
├── .dockerignore           # file yang tidak ikut masuk image
├── .env.example            # contoh konfigurasi (tanpa isi rahasia)
├── templates/              # halaman HTML
├── static/style.css        # tampilan
├── uji_keamanan.py         # skrip pengujian keamanan (5 test)
├── screenshots/            # semua screenshot aplikasi dan pengujian
└── docs/
    ├── security-assessment.md   # security assessment dan audit matrix
    └── audit-matrix.html        # audit matrix versi tampilan browser
```

## File Rahasia Dipisah

Password dan secret key tidak ada di repository ini. Semuanya ada di file `.env` yang hanya disimpan di komputer pengembang.

| File | Isi | Ada di GitHub? |
|---|---|---|
| `.env` | Nilai asli `SECRET_KEY`, `ADMIN_USERNAME`, dan `ADMIN_PASSWORD` | **Tidak** (ditolak oleh `.gitignore`) |
| `.env.example` | Nama variabelnya saja, tanpa password | Ya, sebagai contoh |

Siapa pun yang ingin menjalankan aplikasi ini membuat file `.env` miliknya sendiri (lihat langkah 1 di bawah).

## Cara Menjalankan

Yang dibutuhkan: **Docker Desktop** (sudah menyala) dan **Python** (hanya untuk membuat kunci acak dan menjalankan skrip pengujian).

Unduh dulu kodenya: klik tombol **Code → Download ZIP** di halaman repository ini lalu ekstrak, atau pakai `git clone`. Setelah itu buka terminal di dalam foldernya.

### 1. Siapkan file `.env`

Salin `.env.example` menjadi `.env`:

```powershell
copy .env.example .env
```

Lalu isi `.env`:

- `SECRET_KEY`: kunci acak minimal 32 karakter. Buat dengan perintah:
  ```powershell
  py -c "import secrets; print(secrets.token_hex(32))"
  ```
- `ADMIN_USERNAME`: nama akun panitia (misalnya `panitia`).
- `ADMIN_PASSWORD`: password panitia, minimal 8 karakter dan tidak mudah ditebak.

File `.env` berisi rahasia, jadi **tidak masuk Git** (`.gitignore`) dan **tidak ikut masuk image** (`.dockerignore`).

### 2. Build image

```powershell
docker build -t pasar-seni:v2 .
```

### 3. Jalankan container

```powershell
docker run -d --name pasarseni-v2 -p 5001:5000 --env-file .env -v pasarseni-data-v2:/app/data pasar-seni:v2
```

- `-p 5001:5000`: aplikasi dibuka di port 5001 laptop. Port 5000 di laptop pengembangan sudah dipakai Windows. Kalau port 5000 di komputermu kosong, boleh pakai `-p 5000:5000`.
- `--env-file .env`: secret diberikan saat container dijalankan, bukan ditulis di image.
- `-v pasarseni-data-v2:/app/data`: database disimpan di volume, jadi data tidak hilang saat container dibuat ulang.

Cek statusnya (tunggu sampai tertulis `healthy`):

```powershell
docker ps
```

### 4. Buka di browser

Buka `http://localhost:5001`.

- Login sebagai **panitia** memakai `ADMIN_USERNAME` dan `ADMIN_PASSWORD` dari `.env`.
- Untuk mencoba peran **seniman**, klik **Buat Akun**. Akun baru selalu berperan USER.

### 5. Jalankan pengujian keamanan

Selagi container berjalan:

```powershell
py uji_keamanan.py
```

Hasil yang diharapkan: `HASIL: 5/5 test LULUS`.

| Test | Skenario | Hasil yang diharapkan |
|---|---|---|
| 1 | Login dengan username dan password benar | Berhasil masuk dashboard |
| 2 | Login dengan password salah | Ditolak (401) |
| 3 | USER membuka halaman `/admin/...` | Ditolak (403 Akses Ditolak) |
| 4 | Mencari secret di source code dan image | Tidak ditemukan |
| 5 | Mengecek user di dalam container | `app` (bukan root), kode read-only |

Opsional, pemindaian celah image:

```powershell
docker scout quickview pasar-seni:v2
```

## Ringkasan Keamanan

| Kontrol | Penerapan |
|---|---|
| Authentication | Login username + password; password disimpan sebagai hash; sesi habis 30 menit; cookie HttpOnly dan SameSite=Lax |
| Authorization (RBAC) | Peran ADMIN dan USER dicek di server; USER yang membuka `/admin/...` mendapat 403 |
| Least privilege | USER hanya melihat pendaftarannya sendiri; akun baru selalu USER |
| Secret management | `SECRET_KEY` dan password admin dari environment variable (`.env`), tidak ditulis di kode |
| Container security | User non-root `app`, kode read-only, image `slim`, `.dockerignore`, HEALTHCHECK, scan dengan Docker Scout |
| Monitoring | Audit log (login, akses ditolak, perubahan data) di halaman Audit Log dan `docker logs` |

Penjelasan lengkap risiko dan audit matrix ada di [docs/security-assessment.md](docs/security-assessment.md).

## Versi

| Tag Git | Isi |
|---|---|
| `v1-insecure` | Versi awal sebelum diamankan (tanpa login, container root, secret di kode). Dipakai sebagai pembanding. |
| `v2-secure` | Versi setelah security hardening. |

Branch `main` berisi versi terbaru: versi 2 ditambah skrip pengujian, audit matrix setelah hardening, dan README ini.

Secret yang terlihat di `v1-insecure` hanya nilai contoh untuk menunjukkan risikonya. Nilai itu sudah tidak dipakai di versi 2.
