"""Snapshot kanonis Syarat dan Ketentuan yang diikat ke lisensi."""
import hashlib
import json
import re
from pathlib import Path

TERMS_VERSION = "1.5"
TERMS_EFFECTIVE_DATE = "15 Agustus 2026"
TERMS_CONTENT = """
SYARAT DAN KETENTUAN ACCOUNTING SOFT

BAB I - KETENTUAN UMUM

1.1 Penerbit dan Pelanggan
Accounting Soft disediakan oleh Aditya Prasetyo Budiarso, berdomisili di Kebumen (Penerbit). Pelanggan adalah orang atau badan yang membeli atau menerima hak penggunaan sah.

1.2 Ruang Lingkup
Ketentuan ini mengatur aplikasi, file lisensi, renewal, recovery password, dukungan, dan pembaruan.

BAB II - LISENSI, AKTIVASI, DAN PERPINDAHAN PERANGKAT

2.1 Pembelian Satu Kali
Lisensi diperoleh melalui pembelian satu kali dan bukan subscription. Penggunaan aplikasi memerlukan aktivasi tahunan tanpa biaya renewal, sepanjang Pelanggan mematuhi Ketentuan ini.

2.2 Batas Perangkat
Satu lisensi berlaku untuk satu perangkat aktif yang terdaftar melalui Device ID.

2.3 Renewal Aktivasi
Penerbit menerbitkan file renewal aktivasi tahunan tanpa biaya berlangganan, kecuali dinyatakan lain secara tertulis.

2.4 Perpindahan Perangkat
Karena Device ID berubah, Pelanggan wajib meminta file lisensi terbaru kepada Penerbit saat berpindah perangkat. Perangkat lama tidak menerima renewal berikutnya dan dapat tetap berjalan sampai periode aktivasi yang telah diterbitkan berakhir.

2.5 Koreksi dan Pembatalan
Pelanggan wajib segera melaporkan kesalahan data lisensi. Penerbit dapat menerbitkan file koreksi dengan License ID yang sama dan urutan aktivasi lebih baru. Penerbitan yang salah dan belum didistribusikan dapat ditandai Void dalam administrasi Penerbit, disertai alasan pembatalan.

2.6 Batasan Lisensi Offline
Accounting Soft dapat digunakan tanpa internet. Karena itu, file lisensi yang telah berada pada perangkat Pelanggan tidak dapat dicabut, diubah, atau dinonaktifkan jarak jauh. Status Void atau koreksi dicatat pada administrasi Penerbit; Pelanggan wajib memasang file koreksi yang sah. Koreksi yang memendekkan masa aktivasi tidak dapat dipaksakan terhadap file lama yang telah diterima atau dipasang.

BAB III - PENGGUNAAN DAN LARANGAN

3.1 Penggunaan
Pelanggan boleh menggunakan aplikasi untuk kebutuhan administrasi dan akuntansi internal sesuai edisi lisensinya.

3.2 Edisi Trial, Basic, dan Standard
Semua edisi memperoleh fitur pembukuan inti, keamanan, backup, serta export dan import data. Trial hanya untuk evaluasi selama 30 hari, terikat pada satu Device ID, tidak dapat diperpanjang, dan menampilkan watermark Trial pada setiap export PDF. Basic menampilkan footer identitas Accounting Soft pada setiap export PDF dan hanya mendukung export buku tabungan satu pihak per file. Standard tidak menampilkan footer tersebut dan mendukung export massal buku tabungan dalam satu file ZIP. Logo, kop surat, nama organisasi, dan branding dokumen tetap tersedia pada kedua edisi berbayar.

3.3 Larangan
Pelanggan dilarang merekayasa balik, memodifikasi mekanisme lisensi, memalsukan signature, membagikan file lisensi atau recovery, menjual kembali, atau membuat produk turunan tanpa izin tertulis Penerbit.

BAB IV - DATA, KEAMANAN, DAN PEMULIHAN PASSWORD

4.1 Data dan Backup
Data transaksi, dokumen bukti, dan database menjadi tanggung jawab Pelanggan. Pelanggan wajib membuat backup berkala. Berakhirnya aktivasi tidak menghapus database Pelanggan.

4.2 Keamanan Akun
Pelanggan wajib menjaga password administrator dan membatasi akses komputer serta folder data aplikasi.

4.3 Dukungan dan Retensi Data
Database atau dokumen hanya dikirim kepada Penerbit secara sukarela untuk dukungan. Data tersebut hanya digunakan untuk menangani permintaan dan dihapus paling lambat 30 hari setelah tiket selesai, kecuali diwajibkan hukum.

4.4 Pemulihan Password
File recovery diterbitkan setelah verifikasi, terikat pada lisensi dan perangkat, serta hanya dapat digunakan satu kali. Pemulihan password tidak memperpanjang aktivasi.

BAB V - JAMINAN KELAYAKAN TEKNIS DAN KELUHAN

5.1 Jaminan Satu Tahun
Selama 1 tahun sejak pembelian, apabila aplikasi tidak dapat diaktifkan atau dijalankan pada perangkat yang memenuhi persyaratan dan masalah terbukti berasal dari aplikasi, Penerbit akan mengupayakan perbaikan, patch, pemindahan lisensi, atau lisensi pengganti.

5.2 Pengecualian dan Keluhan
Jaminan tidak berlaku untuk perangkat rusak, malware, sistem operasi tidak didukung, modifikasi aplikasi, atau kesalahan penggunaan. Keluhan disampaikan ke adityaprasetyo.b17@gmail.com.

5.3 Refund
Tidak ada refund sukarela. Ketentuan ini tidak mengurangi hak Pelanggan yang diwajibkan peraturan perundang-undangan.

BAB VI - KEKAYAAN INTELEKTUAL, TANGGUNG JAWAB, DAN PENUTUP

6.1 Kekayaan Intelektual
Hak cipta, merek, kode program, desain, dokumentasi, dan mekanisme lisensi tetap milik Penerbit atau pemberi lisensinya.

6.2 Batasan Tanggung Jawab
Sejauh diizinkan hukum, Penerbit tidak bertanggung jawab atas kerugian akibat kesalahan input, tidak tersedianya backup, kerusakan perangkat, malware, kehilangan data, gangguan sistem operasi, atau penggunaan yang bertentangan dengan petunjuk.

6.3 Hukum dan Persetujuan
Ketentuan ini tunduk pada hukum Republik Indonesia. Perselisihan diselesaikan terlebih dahulu melalui musyawarah. Dengan memilih Setujui dan Aktifkan Lisensi atau Setujui dan Perbarui Aktivasi, Pelanggan menyatakan telah membaca, memahami, dan menyetujui Ketentuan ini.
""".strip()


def terms_hash():
    return hashlib.sha256(TERMS_CONTENT.encode("utf-8")).hexdigest()


def ensure_terms_archive(archive_root):
    """Simpan snapshot tak berubah berikut hash dan PDF pada data penerbit."""
    target = Path(archive_root) / "legal" / f"terms-v{TERMS_VERSION}"
    target.mkdir(parents=True, exist_ok=True)
    text_path = target / f"terms-v{TERMS_VERSION}.txt"
    hash_path = target / f"terms-v{TERMS_VERSION}.sha256"
    pdf_path = target / f"terms-v{TERMS_VERSION}.pdf"
    digest = terms_hash()
    if text_path.exists() and text_path.read_text(encoding="utf-8") not in (TERMS_CONTENT, TERMS_CONTENT + "\n"):
        raise RuntimeError("Arsip Terms yang ada berbeda dari snapshot aplikasi. Penerbitan dihentikan.")
    # Hash dihitung dari byte TXT yang dikirim ke pelanggan; jangan tambahkan newline.
    if not text_path.exists() or text_path.read_text(encoding="utf-8") != TERMS_CONTENT:
        text_path.write_bytes(TERMS_CONTENT.encode("utf-8"))
    hash_path.write_text(digest + "\n", encoding="ascii")
    (target / "manifest.json").write_text(json.dumps({
        "version": TERMS_VERSION, "effective_date": TERMS_EFFECTIVE_DATE, "sha256": digest,
    }, indent=2) + "\n", encoding="utf-8")
    if not pdf_path.exists():
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import cm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
        styles = getSampleStyleSheet()
        story = [Paragraph("Syarat dan Ketentuan Accounting Soft", styles["Title"]),
                 Paragraph(f"Versi {TERMS_VERSION} | Berlaku {TERMS_EFFECTIVE_DATE}", styles["Normal"]), Spacer(1, 12)]
        for line in TERMS_CONTENT.splitlines():
            if not line:
                story.append(Spacer(1, 6))
            elif line.startswith("BAB "):
                story.append(Paragraph(line, styles["Heading2"]))
            elif len(line) > 2 and line[1:2] == ".":
                story.append(Paragraph(line, styles["Heading3"]))
            else:
                story.append(Paragraph(line, styles["BodyText"]))
        story.extend([Spacer(1, 12), Paragraph(f"SHA-256: {digest}", styles["Code"])])
        SimpleDocTemplate(str(pdf_path), pagesize=A4, leftMargin=2*cm, rightMargin=2*cm, topMargin=2*cm, bottomMargin=2*cm).build(story)
    return {"directory": target, "text": text_path, "hash": hash_path, "pdf": pdf_path, "sha256": digest}


def list_terms_archives(archive_root):
    legal = Path(archive_root) / "legal"
    rows = []
    for directory in sorted(legal.glob("terms-v*"), reverse=True):
        text = directory / f"{directory.name}.txt"
        if not text.is_file():
            continue
        raw = text.read_bytes()
        content = raw.decode("utf-8")
        rows.append({"version": directory.name.removeprefix("terms-v"), "text": text,
                     "pdf": directory / f"{directory.name}.pdf", "sha256": hashlib.sha256(raw).hexdigest(),
                     "content": content})
    return rows


def import_terms_text(file_storage, archive_root):
    filename = Path(file_storage.filename or "").name
    match = re.fullmatch(r"terms-v([0-9][A-Za-z0-9._-]*)\.txt", filename, re.IGNORECASE)
    if not match:
        raise ValueError("Nama file harus memakai format terms-vX.txt, misalnya terms-v1.3.txt.")
    try:
        raw = file_storage.read()
        content = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("Dokumen Terms harus berupa TXT UTF-8.") from exc
    if not content.strip():
        raise ValueError("Dokumen Terms tidak boleh kosong.")
    version = match.group(1)
    directory = Path(archive_root) / "legal" / f"terms-v{version}"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"terms-v{version}.txt"
    if target.exists() and target.read_text(encoding="utf-8") != content:
        raise ValueError("Versi Terms tersebut sudah ada dengan isi berbeda; gunakan nomor versi baru.")
    target.write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    (directory / f"terms-v{version}.sha256").write_text(digest + "\n", encoding="ascii")
    return {"version": version, "text": target, "pdf": directory / f"terms-v{version}.pdf", "sha256": digest, "content": content}


def get_terms_archive(archive_root, version):
    for item in list_terms_archives(archive_root):
        if item["version"] == str(version):
            return item
    raise ValueError("Versi Syarat dan Ketentuan tidak ditemukan di arsip penerbit.")
