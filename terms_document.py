"""Snapshot kanonis Syarat dan Ketentuan yang diikat ke lisensi."""
import hashlib
import json
import re
from pathlib import Path


PRODUCT_NAME = "BAYANA Nirlaba"
TERMS_VERSION = "1.8"
TERMS_EFFECTIVE_DATE = "23 Agustus 2026"
TERMS_CONTENT = """
SYARAT DAN KETENTUAN LISENSI BAYANA NIRLABA

BAB I - KETENTUAN UMUM

1.1 Penerbit dan Pelanggan
BAYANA Nirlaba disediakan oleh Aditya Prasetyo Budiarso, berdomisili di Kebumen (Penerbit). Pelanggan adalah lembaga nirlaba atau pihak yang menerima hak penggunaan sah untuk dan atas nama lembaga nirlaba tersebut.

1.2 Ruang Lingkup
Ketentuan ini mengatur aplikasi, file lisensi, renewal aktivasi, recovery password, dukungan, dan pembaruan.

1.3 Produk Khusus Nirlaba
BAYANA Nirlaba dirancang khusus untuk administrasi dan akuntansi internal lembaga nirlaba Indonesia. Ketentuan ini merupakan bagian dari lisensi pada setiap edisi aplikasi.

BAB II - LISENSI, AKTIVASI, DAN PERPINDAHAN PERANGKAT

2.1 Pembelian Satu Kali
Lisensi diperoleh melalui pembelian satu kali dan bukan subscription. Hak penggunaan untuk edisi yang sah bersifat perpetual, sepanjang Pelanggan mematuhi Ketentuan ini. Validasi perangkat berkala bukan tagihan berulang dan tidak mengubah hak perpetual tersebut.

2.2 Batas Perangkat
Satu lisensi berlaku untuk satu perangkat aktif yang terdaftar melalui Device ID.

2.3 Validasi Perangkat Berkala
Aplikasi dapat meminta validasi perangkat setiap 30 hari kalender, dengan masa tenggang paling lama 30 hari kalender. Validasi dapat dilakukan melalui manifest lisensi bertanda tangan ketika perangkat terhubung internet, atau melalui paket aktivasi dari Penerbit bila diperlukan. Mekanisme ini tidak menimbulkan biaya langganan atau renewal berkala.

2.4 Perpindahan Perangkat
Karena Device ID berubah, Pelanggan wajib meminta koreksi atau pemindahan perangkat kepada Penerbit saat berpindah perangkat. Perangkat baru hanya dapat memakai aktivasi yang diterbitkan untuk Device ID baru. Perangkat lama tidak menerima validasi berikutnya dan dapat tetap berjalan hanya sampai jendela validasi yang telah diterbitkan berakhir.

2.5 Koreksi, Perubahan Edisi, dan Pembatalan
Pelanggan wajib segera melaporkan kesalahan data lisensi. Penerbit dapat menerbitkan koreksi dengan License ID yang sama dan urutan aktivasi lebih baru, termasuk perubahan edisi Basic, Standard, atau Trial yang sah. Upgrade atau downgrade yang diterima melalui manifest baru berlaku setelah Super Admin pada aplikasi meninjau dan menyetujuinya. Penerbitan yang salah dan belum didistribusikan dapat ditandai Void dalam administrasi Penerbit, disertai alasan pembatalan.

2.6 Batasan Lisensi Offline
BAYANA Nirlaba dapat digunakan tanpa internet. Karena itu, file lisensi yang telah berada pada perangkat Pelanggan tidak dapat dicabut, diubah, atau dinonaktifkan seketika dari jarak jauh. Status Void atau koreksi dicatat pada administrasi Penerbit; Pelanggan wajib memasang koreksi yang sah atau menyinkronkan manifest ketika tersedia. Koreksi yang memendekkan masa aktivasi tidak dapat dipaksakan terhadap file lama yang telah diterima atau dipasang.

2.7 Manifest Lisensi dan Data yang Dipublikasikan
Manifest lisensi adalah daftar status bertanda tangan yang dapat dipublikasikan melalui layanan distribusi file. Manifest hanya dapat memuat referensi hash License ID, referensi hash Device ID, edisi, status, urutan aktivasi, dan jendela validasi. Manifest tidak memuat nama lembaga, nama pengguna, email, nomor telepon, database, bukti transaksi, atau data akuntansi Pelanggan.

2.8 Perubahan Syarat dan Ketentuan
Penerbit dapat menerbitkan versi Syarat dan Ketentuan baru beserta hash integritasnya. Aplikasi hanya menerapkan dokumen yang hash-nya sesuai dengan manifest bertanda tangan. Jika terdapat perubahan edisi atau Syarat dan Ketentuan, aplikasi akan meminta Super Admin membaca dan menyetujui perubahan tersebut sebelum penggunaan normal dilanjutkan.

BAB III - PENGGUNAAN DAN LARANGAN

3.1 Penggunaan Khusus Lembaga Nirlaba
Pelanggan hanya boleh menggunakan BAYANA Nirlaba untuk administrasi dan akuntansi internal lembaga nirlaba yang kegiatan utamanya tidak bertujuan membagikan laba kepada pemilik, pemegang saham, anggota, atau pengelola. Contohnya termasuk yayasan, panti, lembaga sosial, lembaga keagamaan, dan organisasi kemasyarakatan yang memenuhi karakter tersebut.

3.2 Larangan Penggunaan Lembaga Profit
Penggunaan oleh atau untuk badan usaha berorientasi laba dilarang keras, termasuk PT, CV, firma, usaha dagang, UMKM, praktik atau jasa komersial, koperasi usaha, serta unit usaha profit lainnya. Larangan ini tetap berlaku apabila lisensi dibeli, dipinjam, atau dipasang oleh lembaga nirlaba tetapi digunakan untuk membukukan kegiatan komersial atau entitas profit.

3.3 Konsekuensi Ketidaksesuaian
Apabila Penerbit secara wajar mengetahui penggunaan yang tidak sesuai dengan Pasal 3.1 atau 3.2, Penerbit dapat menolak penerbitan aktivasi baru, renewal, pemindahan perangkat, maupun dukungan untuk penggunaan tersebut. Ketentuan ini tidak mengubah batas teknis aplikasi offline atau menghapus tanggung jawab Pelanggan atas data yang telah dibuat.

3.4 Edisi Trial, Basic, dan Standard
Semua edisi memperoleh fitur pembukuan inti, keamanan, backup, serta export dan import data. Trial hanya untuk evaluasi selama 30 hari, terikat pada satu Device ID, tidak dapat diperpanjang, dan menampilkan watermark Trial pada setiap export PDF. Basic menampilkan footer identitas BAYANA Nirlaba pada setiap export PDF dan hanya mendukung export buku tabungan satu pihak per file. Standard tidak menampilkan footer tersebut dan mendukung export massal buku tabungan dalam satu file ZIP. Logo, kop surat, nama organisasi, dan branding dokumen tetap tersedia pada kedua edisi berbayar.

3.5 Larangan Lain
Pelanggan dilarang merekayasa balik, memodifikasi mekanisme lisensi, memalsukan signature, membagikan file lisensi atau recovery, menjual kembali, atau membuat produk turunan tanpa izin tertulis Penerbit.

BAB IV - DATA, KEAMANAN, DAN PEMULIHAN PASSWORD

4.1 Data dan Backup
Data transaksi, dokumen bukti, dan database menjadi tanggung jawab Pelanggan serta tetap tersimpan pada perangkat atau media yang dikendalikan Pelanggan. Pelanggan wajib membuat backup berkala. Berakhirnya aktivasi tidak menghapus database Pelanggan.

4.2 Keamanan Akun
Pelanggan wajib menjaga password administrator dan membatasi akses komputer serta folder data aplikasi.

4.3 Dukungan dan Retensi Data
Sinkronisasi lisensi tidak mengirim database, transaksi, bukti, nama lembaga, maupun kontak Pelanggan kepada Penerbit. Database atau dokumen hanya dikirim kepada Penerbit secara sukarela untuk dukungan. Data tersebut hanya digunakan untuk menangani permintaan dan dihapus paling lambat 30 hari setelah tiket selesai, kecuali diwajibkan hukum.

4.4 Pemulihan Password
File recovery diterbitkan setelah verifikasi, terikat pada lisensi dan perangkat, serta hanya dapat digunakan satu kali. Pemulihan password tidak memperpanjang aktivasi.

BAB V - JAMINAN KELAYAKAN TEKNIS DAN KELUHAN

5.1 Jaminan Satu Tahun
Selama 1 tahun sejak pembelian, apabila aplikasi tidak dapat diaktifkan atau dijalankan pada perangkat yang memenuhi persyaratan dan masalah terbukti berasal dari aplikasi, Penerbit akan mengupayakan perbaikan, patch, pemindahan lisensi, atau lisensi pengganti.

5.2 Pengecualian dan Keluhan
Jaminan tidak berlaku untuk perangkat rusak, malware, sistem operasi tidak didukung, modifikasi aplikasi, penggunaan untuk entitas profit, atau kesalahan penggunaan. Untuk kendala lisensi, Pelanggan cukup menyampaikan License ID, Device ID, ringkasan masalah, dan bukti pembelian bila diminta; jangan mengirim password, private key, atau database kecuali diminta secara terpisah untuk dukungan. Keluhan disampaikan ke adityaprasetyo.b17@gmail.com.

5.3 Refund
Tidak ada refund sukarela. Ketentuan ini tidak mengurangi hak Pelanggan yang diwajibkan peraturan perundang-undangan.

BAB VI - KEKAYAAN INTELEKTUAL, TANGGUNG JAWAB, DAN PENUTUP

6.1 Kekayaan Intelektual
Hak cipta, merek, kode program, desain, dokumentasi, dan mekanisme lisensi BAYANA Nirlaba tetap milik Penerbit atau pemberi lisensinya.

6.2 Batasan Tanggung Jawab
Sejauh diizinkan hukum, Penerbit tidak bertanggung jawab atas kerugian akibat kesalahan input, tidak tersedianya backup, kerusakan perangkat, malware, kehilangan data, gangguan sistem operasi, atau penggunaan yang bertentangan dengan petunjuk.

6.3 Hukum dan Persetujuan
Ketentuan ini tunduk pada hukum Republik Indonesia. Perselisihan diselesaikan terlebih dahulu melalui musyawarah. Dengan memilih Setujui dan Aktifkan Lisensi, memasang paket lisensi, atau menyetujui perubahan edisi maupun Syarat dan Ketentuan melalui aplikasi, Super Admin menyatakan telah membaca, memahami, dan menyetujui Ketentuan ini untuk dan atas nama Pelanggan.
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
        story = [Paragraph(f"Syarat dan Ketentuan Lisensi {PRODUCT_NAME}", styles["Title"]),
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
