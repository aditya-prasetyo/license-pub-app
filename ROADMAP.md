# Roadmap License Soft

Dokumen ini merangkum arah operasional License Soft sebagai penerbit lisensi offline untuk BAYANA Nirlaba. Private key dan password private key tidak boleh disimpan, dikirim melalui email, atau dimasukkan ke arsip pelanggan.

## Prinsip Lisensi

- Lisensi bersifat perpetual per edisi: Trial, Basic, dan Standard.
- Renewal aktivasi tahunan bukan subscription dan tidak mengubah hak fitur pelanggan.
- Pembaruan aplikasi tidak dibatasi nomor versi; hak fitur ditentukan oleh edisi lisensi.
- Upgrade Basic ke Standard dilakukan dengan menerbitkan file lisensi baru pada License ID yang sama dan mencatat event `upgrade`/`correction` secara eksplisit.
- File lisensi yang sudah berada di perangkat pelanggan tidak dapat dicabut jarak jauh karena aplikasi bekerja offline.
- Pasangan key SSH/GitHub milik perangkat hanya dipakai untuk autentikasi ke
  GitHub dan tidak boleh dipakai untuk menandatangani lisensi atau manifest.
  Saat fitur manifest bertanda tangan mulai dikerjakan, License Soft membuat
  pasangan signing key tersendiri. Private key disimpan lokal dan dilindungi;
  hanya public key yang didistribusikan ke aplikasi BAYANA. Repository GitHub
  tidak menyimpan private key tersebut.
- PC dan laptop penerbit harus dapat menjalankan fungsi yang sama. Karena itu,
  masing-masing memakai signing key dan fine-grained GitHub PAT **berbeda**
  dengan hak yang setara pada repository manifest. Artefak lisensi/manifest
  memuat `key_id`; aplikasi memverifikasi terhadap keyring public key
  tepercaya. Kehilangan satu perangkat memungkinkan key/token perangkat itu
  dicabut dan dirotasi tanpa menghentikan perangkat penerbit lainnya.

## Tata Kelola Syarat dan Ketentuan

- `terms_document.py` adalah sumber kanonis Terms yang diterbitkan dan diikat ke paket lisensi.
- Sebelum menerbitkan Terms baru, perbarui dan review redaksi perpetual per edisi, renewal aktivasi tahunan gratis, dampak aktivasi terlambat, matriks fitur, upgrade edisi, serta penggunaan email/telepon untuk kebutuhan operasional lisensi.
- Naikkan nomor versi Terms untuk setiap perubahan material; arsipkan TXT, PDF, manifest, dan SHA-256 secara tetap.
- Perubahan Terms tidak boleh mengurangi hak perpetual pelanggan lama tanpa persetujuan, kecuali diwajibkan hukum atau diperlukan untuk keamanan/integritas layanan.
- Snapshot/fallback Terms di BAYANA Nirlaba harus disinkronkan dengan versi kanonis dan diuji hash-nya sebelum paket aplikasi dirilis.

## Kondisi Saat Ini

- Penerbitan aktivasi baru, renewal/pindah device, koreksi lisensi, recovery password, Terms package, dan arsip penerbitan sudah tersedia.
- Registry menyimpan email/telepon pelanggan, Device ID aktif, edisi, masa berlaku, serta riwayat penerbitan.
- Dashboard menunjukkan lisensi yang akan habis dalam 90 hari.
- Renewal menghasilkan paket ZIP yang diunduh penerbit; tersedia draf Gmail sebagai bantuan pengiriman manual.
- Format paket lisensi v3 telah tersedia dan tetap kompatibel dengan validator
  paket v2. Paket v3 memisahkan hak perpetual dari token aktivasi perangkat
  30 hari, masa tenggang 30 hari, `device_ref`, dan `issuer_key_id` bertanda
  tangan. Konfigurasi `key_id` lokal, keyring public key lokal, serta audit
  penerbit per `key_id` telah tersedia. BAYANA mempertahankan key legacy dan
  telah mempercayai public key `license-soft-pc`; public key laptop perlu
  ditambahkan setelah dibuat. Manifest publik anonim bertanda tangan kini dapat
  dibuat serta diarsipkan secara lokal dari perangkat PC melalui
  `tools/generate_license_manifest.py`; GitHub Release publisher dan paket
  aktivasi offline khusus masih pekerjaan tahap berikutnya.

## Tahap 1 - Verifikasi Kontak dan Pengiriman Manual yang Andal

Tujuan: menjaga komunikasi satu-lawan-satu tetap sederhana pada volume pelanggan kecil.

1. Aplikasi pelanggan menyediakan tindakan **Minta Lisensi** yang membuka email client dengan penerima, subjek, Device ID, versi aplikasi, dan kode permintaan terisi otomatis.
2. Penerbit membalas dari satu alamat email resmi yang konsisten.
3. Pelanggan membalas email tersebut. Admin mencatat `email_verified_at`, metode `customer_reply`, dan petugas yang memverifikasi.
4. Pada email awal dan renewal, tambahkan instruksi singkat: **"Jika email ini berada di folder Spam, pilih Bukan spam agar pembaruan lisensi berikutnya masuk ke Kotak Masuk."**
5. Renewal tetap diterbitkan dan dikirim manual; ZIP dapat dilampirkan langsung. Jika email gagal, penerbit menggunakan unduhan manual sebagai cadangan.

Tidak perlu meminta pelanggan menyimpan alamat penerbit sebagai kontak. Balasan pelanggan dan tindakan "Bukan spam" bila diperlukan cukup untuk tahap awal.

## Tahap 2 - Antrean dan Pengingat Renewal

Tujuan: mengurangi lisensi terlewat tanpa otomatis menerbitkan file pada perangkat yang mungkin sudah berubah.

- Tambahkan status kontak: `belum_terverifikasi`, `terverifikasi`, `batal`, dan waktu verifikasi.
- Tambahkan antrean renewal dengan status: `H-90`, `H-30`, `H-7`, `siap_terbit`, `terkirim`, dan `gagal_kirim`.
- Kirim pengingat operasional tanpa lampiran lisensi hanya ke alamat yang telah terverifikasi.
- Catat waktu kirim, penerima, template, hasil, dan pesan kesalahan.
- Renewal memakai Device ID aktif terakhir dan tidak menunggu konfirmasi pelanggan. Jika pelanggan sudah berpindah perangkat, pelanggan menghubungi penerbit untuk alur Pindah Device setelah menerima kegagalan pemasangan.

## Tahap 3 - Terbitkan dan Kirim dengan Persetujuan Admin

Tujuan: mempercepat pekerjaan admin tanpa menyimpan kredensial penandatanganan.

1. Admin memfilter antrean `siap_terbit`, memilih baris tertentu atau **Pilih semua hasil filter** lintas pagination.
2. Admin menekan **Terbitkan & Kirim Renewal Terpilih**; dialog konfirmasi menampilkan jumlah penerima dan periode aktivasi.
3. Admin memasukkan lokasi private key dan password sekali untuk satu batch proses.
4. License Soft menerbitkan ZIP bertanda tangan untuk Device ID aktif terakhir milik setiap pelanggan.
5. License Soft mengirim satu email individual dengan satu ZIP yang sesuai kepada setiap pelanggan melalui Gmail API OAuth atau SMTP domain penerbit. Jangan memakai CC atau BCC.
6. Sistem menyimpan hash ZIP, nomor aktivasi, penerima, waktu, status, dan ID pesan email untuk setiap pelanggan.
7. Jika satu pelanggan gagal, pelanggan lain dalam batch tetap diproses. ZIP yang gagal tetap dapat diunduh; status menjadi `gagal_kirim` dan pengiriman ulang harus eksplisit.

Pengiriman batch hanya berlaku untuk email terverifikasi. Pindah perangkat tidak termasuk batch renewal dan tetap memakai alur khusus dengan Device ID baru.

## Tahap 4 - Kanal dan Keamanan Pengiriman

- Untuk skala kecil, akun Gmail penerbit yang konsisten masih dapat digunakan.
- Saat volume meningkat, gunakan domain email sendiri dengan SPF, DKIM, dan DMARC serta alamat khusus, misalnya `license@domain-penerbit`.
- WhatsApp digunakan untuk pengingat atau tautan, bukan sebagai kanal utama file lisensi.
- Jangan menyertakan private key, recovery secret, atau password dalam email.
- Terapkan pembatasan pengiriman ulang dan audit log untuk mencegah spam maupun salah kirim.
- Batasi ukuran batch (misalnya 25--50 penerima) dan proses berurutan agar kegagalan dapat dilokalisasi dan pengiriman tidak menyerupai spam.

## Tahap 5 - Manifest Lisensi Bertanda Tangan melalui GitHub Release

Tujuan: mendistribusikan status dan token validasi aktivasi perangkat tanpa
menjadikan GitHub sebagai penerbit lisensi atau penyimpan data pelanggan.

- Buat repository aset publik terpisah, misalnya `bayana-license-manifest`,
  tanpa source code dan tanpa data pelanggan.
- Repository hanya menerima aset Release seperti `license-manifest.json` dan
  signature-nya. GitHub token, bila dipakai untuk unggah otomatis, hanya
  otorisasi publikasi dan bukan signing key.
- Signing key dibuat khusus oleh License Soft saat tahap ini dimulai; jangan
  menggunakan ulang SSH key perangkat yang public key-nya terdaftar di GitHub.
- Siapkan satu signing key dan satu GitHub PAT untuk setiap perangkat
  penerbit. Kedua perangkat mempunyai kemampuan menerbitkan dan
  mempublikasikan yang setara, tetapi audit harus mencatat `key_id`/perangkat
  yang dipakai.
- Private key tidak masuk repository, Release, paket installer, registry
  pelanggan, log, maupun email. Public key menjadi bagian dari aplikasi untuk
  verifikasi signature manifest.
- Manifest hanya berisi referensi lisensi anonim, edisi, status, revision,
  `device_ref` terhash, dan masa token aktivasi; tidak memuat PII atau Device
  ID mentah.
- Sebelum dirilis, lakukan pengujian signature, anti-rollback, cache offline,
  masa tenggang, perpindahan perangkat, rotasi key, serta pencabutan salah
  satu key penerbit.

### Status implementasi awal (PC)

- Selesai: License Soft membentuk `license-manifest.json` anonim dan
  `license-manifest.sig` Ed25519 dari arsip penerbit. Setiap manifest dicatat
  lokal per revision pada `manifests/revision-XXXXXX/`; tidak memuat nama,
  email, nomor telepon, Device ID mentah, maupun private key.
- Perintah PC:
  `venv/Scripts/python.exe tools/generate_license_manifest.py --archive-root <folder-instance> --private-key F:/LicenseKeys/license-soft-pc-private.pem --key-id license-soft-pc`.
  Password diminta interaktif dan tidak disimpan.
- Selesai: publisher GitHub Release tersedia pada
  `tools/publish_license_manifest.py`. Ia hanya menerima PAT dari environment
  variable sementara, menolak menimpa aset pada revision yang sama, dan tidak
  menyimpan token.
- Selesai: dashboard License Soft memiliki aksi **Publikasi Manifest Lisensi**.
  Aksi meminta lokasi/private-key password setiap kali, menggunakan PAT dari
  environment proses saja, dan mengarsipkan revision sebelum mengunggahnya.
- Selesai: manifest awal PC revision `000001` telah dipublikasikan sebagai
  Release `manifest-r000001` pada repository `bayana-license-manifest`.
- Operasional setelah PAT PC tersedia: set `BAYANA_GITHUB_TOKEN` pada sesi
  terminal lalu jalankan publisher dengan repository
  `aditya-prasetyo/bayana-license-manifest`, berkas manifest/signature hasil
  generator, dan tag misalnya `manifest-r000001`.
- Tertunda: key laptop (`license-soft-laptop`) dan public key-nya pada BAYANA.

## Pengujian Wajib

- Email tidak terverifikasi tidak dapat menerima renewal otomatis.
- Renewal dengan Device ID berubah wajib masuk jalur manual.
- Kegagalan pengiriman tidak menghapus ZIP maupun riwayat penerbitan.
- Pemilihan semua hasil filter mencakup lintas pagination, tetapi setiap pelanggan diproses sebagai pengiriman terpisah tanpa CC/BCC.
- Satu pelanggan gagal tidak membatalkan pelanggan lain dalam batch; daftar hasil menunjukkan pelanggan yang perlu dikirim ulang.
- Upgrade Basic ke Standard mempertahankan License ID, menaikkan urutan aktivasi, dan tercatat di riwayat.
- Pengiriman ulang tidak menggandakan nomor aktivasi tanpa persetujuan eksplisit.
- Private key/password tidak tersimpan di registry, log, paket lisensi, maupun lampiran email.
