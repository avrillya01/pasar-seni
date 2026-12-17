# Pengujian keamanan Pasar Seni versi 2 (5 test sesuai tugas, bagian I).
# Menguji aplikasi yang SEDANG BERJALAN di container "pasarseni-v2".
# Cara pakai (dari folder pasar-seni):  py uji_keamanan.py
# Password admin dibaca dari .env dan TIDAK pernah ditampilkan.

import os
import re
import secrets
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from http.cookiejar import CookieJar

URL = "http://localhost:5001"
CONTAINER = "pasarseni-v2"
IMAGE = "pasar-seni:v2"
FOLDER = os.path.dirname(os.path.abspath(__file__))

hasil = []  # (nomor_test, lulus)


def cek(nomor, lulus, keterangan):
    hasil.append((nomor, lulus))
    print(f"  [{'PASS' if lulus else 'FAIL'}] {keterangan}")


def baca_file(nama):
    with open(os.path.join(FOLDER, nama), encoding="utf-8") as f:
        return f.read()


def baca_env():
    data = {}
    for baris in baca_file(".env").splitlines():
        baris = baris.strip()
        if baris and not baris.startswith("#") and "=" in baris:
            kunci, nilai = baris.split("=", 1)
            data[kunci.strip()] = nilai.strip()
    return data


def docker(*args):
    r = subprocess.run(["docker", *args], capture_output=True, text=True)
    return r.stdout.strip()


class TanpaRedirect(urllib.request.HTTPRedirectHandler):
    # Jangan ikuti redirect, supaya kode 302 bisa dilihat langsung.
    def redirect_request(self, *args, **kwargs):
        return None


def browser_baru():
    return urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(CookieJar()), TanpaRedirect()
    )


def kirim(browser, path, data=None):
    """Mengembalikan (kode_status, alamat_redirect, isi_halaman)."""
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    try:
        r = browser.open(URL + path, data=body, timeout=10)
        return r.status, "", r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location", ""), e.read().decode("utf-8", "replace")


def main():
    env = baca_env()
    admin_user = env.get("ADMIN_USERNAME", "")
    admin_pass = env.get("ADMIN_PASSWORD", "")

    print("=" * 68)
    print(" PENGUJIAN KEAMANAN - Pasar Seni v2")
    print(f" Target: {URL}  |  Container: {CONTAINER}")
    print(f" Waktu : {datetime.now():%Y-%m-%d %H:%M:%S}")
    print("=" * 68)

    # ---------------------------------------------------------------
    print("\nTest 1 - Login: username benar + password benar")
    admin = browser_baru()
    kode, ke, _ = kirim(admin, "/login", {"username": admin_user, "password": admin_pass})
    cek(1, kode == 302 and urllib.parse.urlparse(ke).path == "/",
        f"POST /login -> {kode}, diarahkan ke dashboard")
    kode, _, isi = kirim(admin, "/")
    cek(1, kode == 200 and "Kelola Lapak" in isi and "ADMIN" in isi,
        f"GET / -> {kode}, dashboard ADMIN terbuka (menu Kelola Lapak ada)")

    # ---------------------------------------------------------------
    print("\nTest 2 - Password salah: username benar + password salah")
    tamu = browser_baru()
    kode, _, isi = kirim(tamu, "/login", {"username": admin_user, "password": "password-salah-123"})
    cek(2, kode == 401 and "Username atau password salah" in isi,
        f"POST /login -> {kode}, pesan 'Username atau password salah.'")
    kode, ke, _ = kirim(tamu, "/")
    cek(2, kode == 302 and "/login" in ke,
        f"GET / -> {kode}, tetap dilempar ke halaman login (tidak masuk)")

    # ---------------------------------------------------------------
    print("\nTest 3 - USER mengakses halaman admin -> ACCESS DENIED")
    kode, ke, _ = kirim(browser_baru(), "/admin/lapak")
    cek(3, kode == 302 and "/login" in ke,
        f"Belum login : GET /admin/lapak -> {kode}, disuruh login dulu")

    uji_user = "penguji_" + secrets.token_hex(2)
    uji_pass = secrets.token_urlsafe(12)
    user = browser_baru()
    kirim(user, "/register", {"username": uji_user, "password": uji_pass, "konfirmasi": uji_pass})
    kode, _, _ = kirim(user, "/login", {"username": uji_user, "password": uji_pass})
    print(f"  (akun USER dummy dibuat otomatis: {uji_user})")

    kode, _, isi = kirim(user, "/admin/lapak")
    cek(3, kode == 403 and "Akses Ditolak" in isi, f"USER: GET /admin/lapak     -> {kode} Akses Ditolak")
    kode, _, _ = kirim(user, "/admin/pendaftar")
    cek(3, kode == 403, f"USER: GET /admin/pendaftar -> {kode} Akses Ditolak")
    kode, _, _ = kirim(user, "/admin/audit")
    cek(3, kode == 403, f"USER: GET /admin/audit     -> {kode} Akses Ditolak")

    # Coba hapus lapak sebagai USER, lalu pastikan lapaknya masih ada.
    target = next((i for i in range(2, 30) if kirim(admin, f"/admin/lapak/{i}/edit")[0] == 200), None)
    if target is None:
        cek(3, False, "Tidak ada lapak untuk diuji")
    else:
        kode, _, _ = kirim(user, f"/admin/lapak/{target}/hapus", {})
        masih_ada = kirim(admin, f"/admin/lapak/{target}/edit")[0] == 200
        cek(3, kode == 403 and masih_ada,
            f"USER: POST hapus lapak     -> {kode}, data lapak tetap ada")

    _, _, isi = kirim(admin, "/admin/audit")
    cek(3, "AKSES_DITOLAK" in isi and uji_user in isi,
        "Percobaan USER tercatat di audit log (AKSES_DITOLAK)")

    # ---------------------------------------------------------------
    print("\nTest 4 - Secret tidak ditulis langsung di source code / image")
    kode_app = baca_file("app.py")
    dockerfile = baca_file("Dockerfile")
    nilai_rahasia = [v for k, v in env.items() if k in ("SECRET_KEY", "ADMIN_PASSWORD") and v]
    cek(4, nilai_rahasia and all(v not in kode_app for v in nilai_rahasia),
        "Isi SECRET_KEY & ADMIN_PASSWORD (.env) tidak ada di app.py")
    hardcode = re.findall(r"(?i)(password|secret_key|secret)\s*=\s*[\"'][^\"']+[\"']", kode_app)
    cek(4, not hardcode and "pasarseni123" not in kode_app,
        "Tidak ada pola password = \"...\" / secret lama di app.py")
    cek(4, 'os.environ.get("SECRET_KEY"' in kode_app and 'os.environ.get("ADMIN_PASSWORD"' in kode_app,
        "app.py mengambil secret dari environment variable (os.environ)")

    riwayat = docker("history", "--no-trunc", "--format", "{{.CreatedBy}}", IMAGE)
    env_image = docker("image", "inspect", "--format", "{{json .Config.Env}}", IMAGE)
    cek(4, riwayat and all(v not in riwayat for v in nilai_rahasia)
        and "SECRET_KEY" not in env_image and "ADMIN_PASSWORD" not in env_image
        and not re.search(r"(?im)^\s*ENV\s+.*(SECRET|PASSWORD)", dockerfile),
        "Image & Dockerfile tidak menyimpan secret (ENV & history bersih)")
    isi_app = docker("exec", CONTAINER, "ls", "-a", "/app").split()
    cek(4, isi_app and ".env" not in isi_app, "File .env tidak ikut masuk ke dalam image (/app)")
    cek(4, ".env" in baca_file(".gitignore").split() and ".env" in baca_file(".dockerignore").split(),
        ".env terdaftar di .gitignore dan .dockerignore")

    # ---------------------------------------------------------------
    print("\nTest 5 - Container berjalan dengan konfigurasi user yang aman")
    siapa = docker("exec", CONTAINER, "whoami")
    cek(5, siapa == "app", f"whoami di container        -> {siapa} (bukan root)")
    uid = docker("exec", CONTAINER, "id", "-u")
    cek(5, uid not in ("", "0"), f"id -u                      -> {uid} (root = 0)")
    user_cfg = docker("inspect", "--format", "{{.Config.User}}", CONTAINER)
    cek(5, user_cfg == "app", f"Config.User container      -> {user_cfg}")
    tulis = docker("exec", CONTAINER, "sh", "-c", "test -w /app/app.py && echo BISA || echo TIDAK")
    cek(5, tulis == "TIDAK", f"User app mengubah app.py?  -> {tulis} (kode read-only)")
    sehat = docker("inspect", "--format", "{{.State.Health.Status}}", CONTAINER)
    cek(5, sehat == "healthy", f"Status HEALTHCHECK         -> {sehat}")
    dasar = re.search(r"(?m)^FROM\s+(\S+)", dockerfile)
    dasar = dasar.group(1) if dasar else "?"
    cek(5, "slim" in dasar, f"Image dasar minimal        -> {dasar}")

    # ---------------------------------------------------------------
    print("\n" + "-" * 68)
    total_lulus = sum(1 for _, ok in hasil if ok)
    test_lulus = sum(1 for n in range(1, 6) if all(ok for t, ok in hasil if t == n))
    print(f" HASIL: {test_lulus}/5 test LULUS  ({total_lulus}/{len(hasil)} pengecekan PASS)")
    print("-" * 68)
    return 0 if test_lulus == 5 else 1


if __name__ == "__main__":
    sys.exit(main())
