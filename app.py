import functools
import logging
import os
import re
import sqlite3
from datetime import timedelta
from urllib.parse import urlparse

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

# ---------------------------------------------------------------------------
# VERSI 2: SUDAH DIAMANKAN (security hardening)
# Tanda "PERBAIKAN-n" menunjukkan perbaikan untuk RISIKO-n dari versi 1.
# ---------------------------------------------------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(BASE_DIR, "data"))
DB_PATH = os.path.join(DATA_DIR, "pasarseni.db")

KATEGORI = ["Lukis", "Kriya", "Fotografi", "Ilustrasi", "Patung", "Lainnya"]
STATUS = ["Menunggu", "Diterima", "Ditolak"]

# Monitoring: setiap kejadian penting ditulis ke log (terlihat di "docker logs").
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

app = Flask(__name__)

# PERBAIKAN-3 (secret management): secret TIDAK ditulis di kode, tetapi diambil
# dari environment variable (file .env). Jika belum diatur, aplikasi menolak jalan.
SECRET_KEY = os.environ.get("SECRET_KEY", "")
if len(SECRET_KEY) < 32:
    raise RuntimeError(
        "SECRET_KEY belum diatur atau kurang dari 32 karakter. "
        "Salin .env.example menjadi .env lalu isi nilainya."
    )

app.config.update(
    SECRET_KEY=SECRET_KEY,
    SESSION_COOKIE_HTTPONLY=True,      # cookie sesi tidak bisa dibaca JavaScript
    SESSION_COOKIE_SAMESITE="Lax",     # cookie tidak ikut terkirim dari form situs lain
    PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),  # login otomatis habis setelah 30 menit
)


# ---------------------------------------------------------------------------
# Database (SQLite)
# ---------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    username       TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash  TEXT NOT NULL,
    role           TEXT NOT NULL CHECK (role IN ('ADMIN', 'USER')),
    created_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS lapak (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nomor       TEXT    NOT NULL UNIQUE,
    zona        TEXT    NOT NULL,
    ukuran      TEXT    NOT NULL,
    harga_sewa  INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS pendaftaran (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    nama_seniman    TEXT NOT NULL,
    nama_brand      TEXT NOT NULL,
    kategori        TEXT NOT NULL,
    deskripsi       TEXT,
    portofolio_url  TEXT,
    kontak          TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'Menunggu',
    lapak_id        INTEGER REFERENCES lapak(id) ON DELETE SET NULL,
    user_id         INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS audit_log (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    waktu     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    username  TEXT,
    aksi      TEXT NOT NULL,
    detail    TEXT,
    ip        TEXT
);
"""

# Data dummy (karangan) supaya aplikasi tidak kosong saat pertama dibuka.
SEED_LAPAK = [
    ("A-01", "Zona A - Dekat Panggung", "2x2 m", 150000),
    ("A-02", "Zona A - Dekat Panggung", "2x2 m", 150000),
    ("A-03", "Zona A - Dekat Panggung", "2x2 m", 150000),
    ("A-04", "Zona A - Dekat Panggung", "2x2 m", 150000),
    ("B-01", "Zona B - Lorong Galeri", "2x2 m", 100000),
    ("B-02", "Zona B - Lorong Galeri", "2x2 m", 100000),
    ("B-03", "Zona B - Lorong Galeri", "2x2 m", 100000),
    ("B-04", "Zona B - Lorong Galeri", "2x2 m", 100000),
    ("C-01", "Zona C - Area Outdoor", "3x3 m", 200000),
    ("C-02", "Zona C - Area Outdoor", "3x3 m", 200000),
]

# Pendaftar contoh ini dianggap diinput panitia dari formulir offline,
# jadi tidak terhubung ke akun mana pun (user_id kosong).
SEED_PENDAFTARAN = [
    # (nama_seniman, nama_brand, kategori, deskripsi, portofolio_url, kontak, status, nomor_lapak)
    ("Rani Pertiwi", "Rani Ceramics", "Kriya",
     "Keramik buatan tangan bermotif batik.",
     "https://instagram.com/contoh_rani_ceramics", "0812-0000-0001", "Diterima", "A-01"),
    ("Dimas Arya", "Lensa Senja", "Fotografi",
     "Cetak foto lanskap dan street photography.",
     "https://instagram.com/contoh_lensasenja", "0812-0000-0002", "Menunggu", None),
    ("Salsa Nur", "Coretan Salsa", "Ilustrasi",
     "Ilustrasi digital, stiker, dan postcard.",
     "https://behance.net/contoh_coretansalsa", "0812-0000-0003", "Menunggu", None),
]


def get_db():
    """Satu koneksi database per request, disimpan di objek g milik Flask."""
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def pastikan_admin(db):
    """Membuat/menyamakan akun ADMIN dari environment variable.

    Username dan password admin diambil dari .env, bukan ditulis di kode.
    Password disimpan sebagai HASH, bukan teks asli.
    """
    username = os.environ.get("ADMIN_USERNAME", "").strip()
    password = os.environ.get("ADMIN_PASSWORD", "")
    if not username or len(password) < 8:
        raise RuntimeError(
            "ADMIN_USERNAME dan ADMIN_PASSWORD (minimal 8 karakter) wajib diatur di .env."
        )
    row = db.execute("SELECT id, password_hash, role FROM users WHERE username = ?", (username,)).fetchone()
    if row is None:
        db.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'ADMIN')",
            (username, generate_password_hash(password)),
        )
    elif row[2] != "ADMIN" or not check_password_hash(row[1], password):
        db.execute(
            "UPDATE users SET password_hash = ?, role = 'ADMIN' WHERE id = ?",
            (generate_password_hash(password), row[0]),
        )


def init_db():
    """Membuat tabel (jika belum ada), mengisi data dummy, dan menyiapkan akun admin."""
    os.makedirs(DATA_DIR, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.executescript(SCHEMA)
    # Database lama dari versi 1 belum punya kolom user_id.
    kolom = [r[1] for r in db.execute("PRAGMA table_info(pendaftaran)")]
    if "user_id" not in kolom:
        db.execute("ALTER TABLE pendaftaran ADD COLUMN user_id INTEGER REFERENCES users(id)")
    if db.execute("SELECT COUNT(*) FROM lapak").fetchone()[0] == 0:
        db.executemany(
            "INSERT INTO lapak (nomor, zona, ukuran, harga_sewa) VALUES (?, ?, ?, ?)",
            SEED_LAPAK,
        )
        for nama, brand, kat, desk, url, kontak, status, nomor in SEED_PENDAFTARAN:
            lapak_id = None
            if nomor:
                lapak_id = db.execute("SELECT id FROM lapak WHERE nomor = ?", (nomor,)).fetchone()[0]
            db.execute(
                "INSERT INTO pendaftaran (nama_seniman, nama_brand, kategori, deskripsi, "
                "portofolio_url, kontak, status, lapak_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (nama, brand, kat, desk, url, kontak, status, lapak_id),
            )
    pastikan_admin(db)
    db.commit()
    db.close()


@app.template_filter("rupiah")
def rupiah(n):
    return "Rp" + f"{int(n):,}".replace(",", ".")


# ---------------------------------------------------------------------------
# Audit log (monitoring)
# ---------------------------------------------------------------------------
def catat(aksi, detail="", username=None):
    """Mencatat siapa melakukan apa, kapan, dan dari IP mana."""
    if username is None:
        username = g.user["username"] if g.get("user") else "-"
    db = get_db()
    db.execute(
        "INSERT INTO audit_log (username, aksi, detail, ip) VALUES (?, ?, ?, ?)",
        (username, aksi, detail, request.remote_addr),
    )
    db.commit()
    app.logger.info("AUDIT user=%s aksi=%s detail=%s ip=%s", username, aksi, detail, request.remote_addr)


# ---------------------------------------------------------------------------
# PERBAIKAN-1 (authentication) dan PERBAIKAN-2 (authorization / RBAC)
# ---------------------------------------------------------------------------
@app.before_request
def muat_user():
    """Di SETIAP request, akun dan role dibaca ulang dari database.

    Cookie hanya menyimpan id akun. Role tidak dipercaya dari cookie, tapi dicek
    ke database (prinsip Zero Trust: selalu verifikasi).
    """
    g.user = None
    user_id = session.get("user_id")
    if user_id is not None:
        g.user = get_db().execute(
            "SELECT id, username, role FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if g.user is None:
            session.clear()


def login_required(view):
    """Pemeriksaan 1 (authentication): sudah login atau belum?"""
    @functools.wraps(view)
    def wrapper(*args, **kwargs):
        if g.user is None:
            if request.path != "/":
                flash("Silakan login terlebih dahulu.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapper


def role_required(role):
    """Pemeriksaan 2 (authorization): role-nya boleh membuka halaman ini atau tidak?"""
    def decorator(view):
        @functools.wraps(view)
        def wrapper(*args, **kwargs):
            if g.user is None:
                flash("Silakan login terlebih dahulu.", "error")
                return redirect(url_for("login"))
            if g.user["role"] != role:
                catat("AKSES_DITOLAK", f"{request.method} {request.path}")
                g.peran_dibutuhkan = role   # dipakai halaman 403
                abort(403)
            return view(*args, **kwargs)
        return wrapper
    return decorator


@app.errorhandler(403)
def akses_ditolak(e):
    return render_template("403.html"), 403


@app.after_request
def header_keamanan(resp):
    """Header tambahan agar browser lebih berhati-hati."""
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "same-origin"
    return resp


USERNAME_POLA = re.compile(r"^[A-Za-z0-9_.]{3,30}$")


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()               # buang sesi lama (mencegah session fixation)
            session.permanent = True
            session["user_id"] = user["id"]
            catat("LOGIN_BERHASIL", username=user["username"])
            flash(f"Selamat datang, {user['username']}!", "success")
            return redirect(url_for("dashboard"))
        catat("LOGIN_GAGAL", f"username dicoba: {username[:50]}", username="-")
        # Pesan dibuat umum: tidak memberi tahu mana yang salah (username atau password).
        flash("Username atau password salah.", "error")
        return render_template("login.html", username=username), 401
    return render_template("login.html", username="")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    catat("LOGOUT")
    session.clear()
    flash("Kamu sudah logout.", "success")
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    """Pembuatan akun untuk seniman. Role akun baru SELALU 'USER'."""
    if g.user:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        konfirmasi = request.form.get("konfirmasi", "")
        errors = []
        if not USERNAME_POLA.match(username):
            errors.append("Username 3-30 karakter: huruf, angka, titik, atau garis bawah.")
        if len(password) < 8:
            errors.append("Password minimal 8 karakter.")
        elif password.lower() == username.lower():
            errors.append("Password tidak boleh sama dengan username.")
        if password != konfirmasi:
            errors.append("Konfirmasi password tidak sama.")
        if not errors:
            try:
                db = get_db()
                # Role ditulis langsung 'USER'. Isian "role" dari form diabaikan,
                # jadi orang tidak bisa mendaftarkan dirinya sendiri sebagai ADMIN.
                db.execute(
                    "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'USER')",
                    (username, generate_password_hash(password)),
                )
                db.commit()
                catat("BUAT_AKUN", "role USER", username=username)
                flash("Akun berhasil dibuat. Silakan login.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                errors.append("Username sudah dipakai.")
        for e in errors:
            flash(e, "error")
        return render_template("register.html", username=username)
    return render_template("register.html", username="")


# ---------------------------------------------------------------------------
# Halaman yang membutuhkan login
# ---------------------------------------------------------------------------
@app.route("/")
@login_required
def dashboard():
    db = get_db()
    if g.user["role"] == "ADMIN":
        total_lapak = db.execute("SELECT COUNT(*) FROM lapak").fetchone()[0]
        lapak_terisi = db.execute(
            "SELECT COUNT(DISTINCT lapak_id) FROM pendaftaran "
            "WHERE status = 'Diterima' AND lapak_id IS NOT NULL"
        ).fetchone()[0]

        per_status = {s: 0 for s in STATUS}
        for row in db.execute("SELECT status, COUNT(*) AS n FROM pendaftaran GROUP BY status"):
            per_status[row["status"]] = row["n"]

        per_kategori = db.execute(
            "SELECT kategori, COUNT(*) AS n FROM pendaftaran GROUP BY kategori ORDER BY n DESC, kategori"
        ).fetchall()
        terbaru = db.execute(
            "SELECT nama_brand, kategori, status, created_at FROM pendaftaran ORDER BY id DESC LIMIT 5"
        ).fetchall()

        return render_template(
            "dashboard.html",
            total_lapak=total_lapak,
            lapak_terisi=lapak_terisi,
            lapak_kosong=total_lapak - lapak_terisi,
            total_pendaftar=sum(per_status.values()),
            per_status=per_status,
            per_kategori=per_kategori,
            terbaru=terbaru,
        )

    # PERBAIKAN-5: USER hanya melihat pendaftaran MILIKNYA SENDIRI (WHERE user_id = ?),
    # bukan data semua pendaftar.
    milik = db.execute(
        "SELECT p.*, l.nomor AS nomor_lapak, l.zona AS zona_lapak FROM pendaftaran p "
        "LEFT JOIN lapak l ON l.id = p.lapak_id WHERE p.user_id = ? ORDER BY p.id DESC",
        (g.user["id"],),
    ).fetchall()
    return render_template("dashboard_user.html", pendaftaran=milik)


def url_aman(url):
    """PERBAIKAN-6: hanya link http:// atau https:// yang diterima."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


@app.route("/daftar", methods=["GET", "POST"])
@role_required("USER")
def daftar():
    """Form pendaftaran tenant. Khusus seniman (USER), satu akun satu pendaftaran."""
    db = get_db()
    if db.execute("SELECT 1 FROM pendaftaran WHERE user_id = ?", (g.user["id"],)).fetchone():
        flash("Kamu sudah mengirim pendaftaran. Lihat statusnya di dashboard.", "error")
        return redirect(url_for("dashboard"))

    batas = {"nama_seniman": 100, "nama_brand": 100, "kategori": 20,
             "deskripsi": 500, "portofolio_url": 300, "kontak": 100}
    if request.method == "POST":
        form = {k: request.form.get(k, "").strip() for k in batas}
        errors = []
        if not form["nama_seniman"]:
            errors.append("Nama seniman wajib diisi.")
        if not form["nama_brand"]:
            errors.append("Nama brand wajib diisi.")
        if form["kategori"] not in KATEGORI:
            errors.append("Pilih kategori karya yang tersedia.")
        if not form["kontak"]:
            errors.append("Kontak wajib diisi.")
        if form["portofolio_url"] and not url_aman(form["portofolio_url"]):
            errors.append("Link portofolio harus diawali http:// atau https://")
        for k, maks in batas.items():
            if len(form[k]) > maks:
                errors.append(f"Isian {k} terlalu panjang (maksimal {maks} karakter).")

        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("daftar.html", form=form, kategori=KATEGORI)

        db.execute(
            "INSERT INTO pendaftaran (nama_seniman, nama_brand, kategori, deskripsi, "
            "portofolio_url, kontak, user_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (form["nama_seniman"], form["nama_brand"], form["kategori"], form["deskripsi"],
             form["portofolio_url"], form["kontak"], g.user["id"]),
        )
        db.commit()
        catat("DAFTAR_TENANT", form["nama_brand"])
        flash("Pendaftaran terkirim! Tunggu hasil kurasi dari panitia.", "success")
        return redirect(url_for("dashboard"))

    return render_template("daftar.html", form={}, kategori=KATEGORI)


@app.route("/health")
def health():
    """Endpoint sederhana untuk mengecek aplikasi hidup (dipakai HEALTHCHECK Docker)."""
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Halaman panitia (/admin/...): KHUSUS ADMIN
# Pemeriksaan dilakukan di server (role_required), bukan hanya menyembunyikan
# menu. USER yang mengetik alamat /admin/... langsung tetap ditolak (403).
# ---------------------------------------------------------------------------
def _ambil_form_lapak():
    data = {k: request.form.get(k, "").strip() for k in ("nomor", "zona", "ukuran", "harga_sewa")}
    errors = []
    if not data["nomor"]:
        errors.append("Nomor lapak wajib diisi.")
    if not data["zona"]:
        errors.append("Zona wajib diisi.")
    if not data["ukuran"]:
        errors.append("Ukuran wajib diisi.")
    harga = None
    try:
        harga = int(data["harga_sewa"])
        if harga < 0:
            raise ValueError
    except ValueError:
        errors.append("Harga sewa harus berupa angka bulat 0 atau lebih.")
    return data, harga, errors


@app.route("/admin/lapak")
@role_required("ADMIN")
def admin_lapak():
    rows = get_db().execute(
        "SELECT l.*, p.nama_brand AS tenant FROM lapak l "
        "LEFT JOIN pendaftaran p ON p.lapak_id = l.id AND p.status = 'Diterima' "
        "ORDER BY l.nomor"
    ).fetchall()
    return render_template("admin_lapak.html", lapak=rows)


@app.route("/admin/lapak/tambah", methods=["GET", "POST"])
@role_required("ADMIN")
def admin_lapak_tambah():
    if request.method == "POST":
        data, harga, errors = _ambil_form_lapak()
        if not errors:
            try:
                db = get_db()
                db.execute(
                    "INSERT INTO lapak (nomor, zona, ukuran, harga_sewa) VALUES (?, ?, ?, ?)",
                    (data["nomor"], data["zona"], data["ukuran"], harga),
                )
                db.commit()
                catat("LAPAK_TAMBAH", data["nomor"])
                flash(f"Lapak {data['nomor']} berhasil ditambahkan.", "success")
                return redirect(url_for("admin_lapak"))
            except sqlite3.IntegrityError:
                errors.append(f"Nomor lapak {data['nomor']} sudah dipakai.")
        for e in errors:
            flash(e, "error")
        return render_template("admin_lapak_form.html", data=data, mode="tambah")
    return render_template("admin_lapak_form.html", data={}, mode="tambah")


@app.route("/admin/lapak/<int:lapak_id>/edit", methods=["GET", "POST"])
@role_required("ADMIN")
def admin_lapak_edit(lapak_id):
    db = get_db()
    lapak = db.execute("SELECT * FROM lapak WHERE id = ?", (lapak_id,)).fetchone()
    if lapak is None:
        abort(404)
    if request.method == "POST":
        data, harga, errors = _ambil_form_lapak()
        if not errors:
            try:
                db.execute(
                    "UPDATE lapak SET nomor = ?, zona = ?, ukuran = ?, harga_sewa = ? WHERE id = ?",
                    (data["nomor"], data["zona"], data["ukuran"], harga, lapak_id),
                )
                db.commit()
                catat("LAPAK_UBAH", data["nomor"])
                flash(f"Lapak {data['nomor']} berhasil diperbarui.", "success")
                return redirect(url_for("admin_lapak"))
            except sqlite3.IntegrityError:
                errors.append(f"Nomor lapak {data['nomor']} sudah dipakai lapak lain.")
        for e in errors:
            flash(e, "error")
        return render_template("admin_lapak_form.html", data=data, mode="edit", lapak_id=lapak_id)
    return render_template("admin_lapak_form.html", data=dict(lapak), mode="edit", lapak_id=lapak_id)


@app.route("/admin/lapak/<int:lapak_id>/hapus", methods=["POST"])
@role_required("ADMIN")
def admin_lapak_hapus(lapak_id):
    db = get_db()
    lapak = db.execute("SELECT * FROM lapak WHERE id = ?", (lapak_id,)).fetchone()
    if lapak is None:
        abort(404)
    dipakai = db.execute(
        "SELECT 1 FROM pendaftaran WHERE lapak_id = ? AND status = 'Diterima'", (lapak_id,)
    ).fetchone()
    if dipakai:
        flash(f"Lapak {lapak['nomor']} masih dipakai tenant. Ubah hasil kurasinya dulu.", "error")
        return redirect(url_for("admin_lapak"))
    db.execute("DELETE FROM lapak WHERE id = ?", (lapak_id,))
    db.commit()
    catat("LAPAK_HAPUS", lapak["nomor"])
    flash(f"Lapak {lapak['nomor']} dihapus.", "success")
    return redirect(url_for("admin_lapak"))


@app.route("/admin/pendaftar")
@role_required("ADMIN")
def admin_pendaftar():
    status = request.args.get("status", "")
    sql = (
        "SELECT p.*, l.nomor AS nomor_lapak, u.username AS akun FROM pendaftaran p "
        "LEFT JOIN lapak l ON l.id = p.lapak_id "
        "LEFT JOIN users u ON u.id = p.user_id"
    )
    params = ()
    if status in STATUS:
        sql += " WHERE p.status = ?"
        params = (status,)
    sql += " ORDER BY p.id DESC"
    rows = get_db().execute(sql, params).fetchall()
    return render_template("admin_pendaftar.html", pendaftar=rows, status_list=STATUS, filter_status=status)


@app.route("/admin/pendaftar/<int:pid>/kurasi", methods=["GET", "POST"])
@role_required("ADMIN")
def admin_kurasi(pid):
    db = get_db()
    p = db.execute("SELECT * FROM pendaftaran WHERE id = ?", (pid,)).fetchone()
    if p is None:
        abort(404)
    # Lapak yang bisa dipilih = lapak kosong + lapak yang sedang dipegang pendaftar ini.
    lapak_tersedia = db.execute(
        "SELECT * FROM lapak WHERE id NOT IN ("
        "  SELECT lapak_id FROM pendaftaran "
        "  WHERE status = 'Diterima' AND lapak_id IS NOT NULL AND id != ?"
        ") ORDER BY nomor",
        (pid,),
    ).fetchall()

    if request.method == "POST":
        status = request.form.get("status", "")
        lapak_dipilih = request.form.get("lapak_id", "")
        errors = []
        if status not in STATUS:
            errors.append("Status kurasi tidak valid.")
        lapak_baru = None
        if status == "Diterima":
            if lapak_dipilih not in {str(row["id"]) for row in lapak_tersedia}:
                errors.append("Tenant yang diterima wajib diberi lapak yang masih kosong.")
            else:
                lapak_baru = int(lapak_dipilih)
        if not errors:
            db.execute(
                "UPDATE pendaftaran SET status = ?, lapak_id = ? WHERE id = ?",
                (status, lapak_baru, pid),
            )
            db.commit()
            catat("KURASI", f"{p['nama_brand']} -> {status}")
            flash(f"Kurasi {p['nama_brand']} disimpan: {status}.", "success")
            return redirect(url_for("admin_pendaftar"))
        for e in errors:
            flash(e, "error")

    return render_template("admin_kurasi.html", p=p, lapak_tersedia=lapak_tersedia, status_list=STATUS)


@app.route("/admin/pendaftar/<int:pid>/hapus", methods=["POST"])
@role_required("ADMIN")
def admin_pendaftar_hapus(pid):
    db = get_db()
    p = db.execute("SELECT nama_brand FROM pendaftaran WHERE id = ?", (pid,)).fetchone()
    if p is None:
        abort(404)
    db.execute("DELETE FROM pendaftaran WHERE id = ?", (pid,))
    db.commit()
    catat("PENDAFTAR_HAPUS", p["nama_brand"])
    flash(f"Pendaftaran {p['nama_brand']} dihapus.", "success")
    return redirect(url_for("admin_pendaftar"))


@app.route("/admin/audit")
@role_required("ADMIN")
def admin_audit():
    rows = get_db().execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 100").fetchall()
    return render_template("admin_audit.html", log=rows)


init_db()

if __name__ == "__main__":
    # host 0.0.0.0 diperlukan agar aplikasi bisa diakses dari luar container.
    # PERBAIKAN-7: debug dimatikan, jadi detail error tidak ditampilkan ke pengunjung.
    app.run(host="0.0.0.0", port=5000, debug=False)
