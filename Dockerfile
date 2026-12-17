# ==========================================================
# Dockerfile VERSI 2 (sudah diamankan)
# Resep untuk membuat image aplikasi Pasar Seni.
# ==========================================================

# FROM: image dasar Python 3.12 "slim" (minimal image).
# Lebih sedikit program di dalamnya = lebih sedikit celah keamanan.
FROM python:3.12-slim

# Python tidak membuat file .pyc dan log langsung tampil di "docker logs".
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# WORKDIR: folder kerja di dalam container.
WORKDIR /app

# PERBAIKAN-4: buat user biasa bernama "app" (bukan root) dengan hak terbatas.
# Tidak punya folder home dan tidak bisa dipakai login shell.
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app

# COPY + RUN: salin daftar library (versinya dikunci), lalu install.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# COPY: salin kode aplikasi. File kode tetap milik root, jadi user "app"
# hanya bisa MEMBACA kode, tidak bisa mengubahnya.
COPY app.py .
COPY templates ./templates
COPY static ./static

# Satu-satunya folder yang boleh ditulis user "app": tempat database SQLite.
RUN mkdir -p /app/data && chown app:app /app/data

# Mulai dari sini semua perintah (termasuk aplikasi) berjalan sebagai user "app".
USER app

# EXPOSE: aplikasi mendengarkan di port 5000 di dalam container.
EXPOSE 5000

# HEALTHCHECK: Docker mengecek /health tiap 30 detik. Status terlihat di "docker ps".
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/health', timeout=2)" || exit 1

# CMD: perintah yang dijalankan saat container dinyalakan.
# Secret TIDAK ditulis di sini (tidak ada ENV SECRET_KEY / ENV PASSWORD).
# Secret diberikan saat container dijalankan:  docker run --env-file .env ...
CMD ["python", "app.py"]
