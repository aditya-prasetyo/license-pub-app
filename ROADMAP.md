# Roadmap License Soft

Dokumen ini merangkum arah operasional License Soft sebagai penerbit lisensi offline untuk Accounting Soft. Private key dan password private key tidak boleh disimpan, dikirim melalui email, atau dimasukkan ke arsip pelanggan.

## Prinsip Lisensi

- Lisensi bersifat perpetual per edisi: Trial, Basic, dan Standard.
- Renewal aktivasi tahunan bukan subscription dan tidak mengubah hak fitur pelanggan.
- Pembaruan aplikasi tidak dibatasi nomor versi; hak fitur ditentukan oleh edisi lisensi.
- Upgrade Basic ke Standard dilakukan dengan menerbitkan file lisensi baru pada License ID yang sama dan mencatat event `upgrade`/`correction` secara eksplisit.
- File lisensi yang sudah berada di perangkat pelanggan tidak dapat dicabut jarak jauh karena aplikasi bekerja offline.

## Kondisi Saat Ini

- Penerbitan aktivasi baru, renewal/pindah device, koreksi lisensi, recovery password, Terms package, dan arsip penerbitan sudah tersedia.
- Registry menyimpan email/telepon pelanggan, Device ID aktif, edisi, masa berlaku, serta riwayat penerbitan.
- Dashboard menunjukkan lisensi yang akan habis dalam 90 hari.
- Renewal menghasilkan paket ZIP yang diunduh penerbit; tersedia draf Gmail sebagai bantuan pengiriman manual.

## Tahap 1 - Verifikasi Kontak dan Pengiriman Manual yang Andal

Tujuan: menjaga komunikasi satu-lawan-satu tetap sederhana pada volume pelanggan kecil.

1. Aplikasi pelanggan menyediakan tindakan **Minta Lisensi** yang membuka email client dengan penerima, subjek, Device ID, versi aplikasi, dan kode permintaan terisi otomatis.
2. Penerbit membalas dari satu alamat email resmi yang konsisten.
3. Pelanggan membalas email tersebut. Admin mencatat `email_verified_at`, metode `customer_reply`, dan petugas yang memverifikasi.
4. Pada email awal dan renewal, tambahkan instruksi singkat: **“Jika email ini berada di folder Spam, pilih Bukan spam agar pembaruan lisensi berikutnya masuk ke Kotak Masuk.”**
5. Renewal tetap diterbitkan dan dikirim manual; ZIP dapat dilampirkan langsung. Jika email gagal, penerbit menggunakan unduhan manual sebagai cadangan.

Tidak perlu meminta pelanggan menyimpan alamat penerbit sebagai kontak. Balasan pelanggan dan tindakan “Bukan spam” bila diperlukan cukup untuk tahap awal.

## Tahap 2 - Antrean dan Pengingat Renewal

Tujuan: mengurangi lisensi terlewat tanpa otomatis menerbitkan file pada perangkat yang mungkin sudah berubah.

- Tambahkan status kontak: `belum_terverifikasi`, `terverifikasi`, `batal`, dan waktu verifikasi.
- Tambahkan antrean renewal dengan status: `H-90`, `H-30`, `H-7`, `menunggu_konfirmasi`, `siap_terbit`, `terkirim`, dan `gagal_kirim`.
- Kirim pengingat operasional tanpa lampiran lisensi hanya ke alamat yang telah terverifikasi.
- Catat waktu kirim, penerima, template, hasil, dan pesan kesalahan.
- Pindah perangkat selalu memerlukan Device ID baru dan persetujuan admin; tidak masuk otomasi.

## Tahap 3 - Terbitkan dan Kirim dengan Persetujuan Admin

Tujuan: mempercepat pekerjaan admin tanpa menyimpan kredensial penandatanganan.

1. Admin memilih pelanggan pada antrean `siap_terbit`.
2. Admin memasukkan lokasi private key dan password saat proses berjalan.
3. License Soft menerbitkan ZIP bertanda tangan untuk Device ID aktif.
4. License Soft mengirim email dengan ZIP sebagai lampiran melalui Gmail API OAuth atau SMTP domain penerbit.
5. Sistem menyimpan hash ZIP, nomor aktivasi, penerima, waktu, status, dan ID pesan email.
6. Jika gagal, ZIP tetap dapat diunduh dan status menjadi `gagal_kirim`; pengiriman ulang harus eksplisit.

Pengiriman otomatis hanya berlaku untuk email terverifikasi dan Device ID yang tidak berubah. Jangan mengirim renewal otomatis penuh tanpa persetujuan admin.

## Tahap 4 - Kanal dan Keamanan Pengiriman

- Untuk skala kecil, akun Gmail penerbit yang konsisten masih dapat digunakan.
- Saat volume meningkat, gunakan domain email sendiri dengan SPF, DKIM, dan DMARC serta alamat khusus, misalnya `license@domain-penerbit`.
- WhatsApp digunakan untuk pengingat atau tautan, bukan sebagai kanal utama file lisensi.
- Jangan menyertakan private key, recovery secret, atau password dalam email.
- Terapkan pembatasan pengiriman ulang dan audit log untuk mencegah spam maupun salah kirim.

## Pengujian Wajib

- Email tidak terverifikasi tidak dapat menerima renewal otomatis.
- Renewal dengan Device ID berubah wajib masuk jalur manual.
- Kegagalan pengiriman tidak menghapus ZIP maupun riwayat penerbitan.
- Upgrade Basic ke Standard mempertahankan License ID, menaikkan urutan aktivasi, dan tercatat di riwayat.
- Pengiriman ulang tidak menggandakan nomor aktivasi tanpa persetujuan eksplisit.
- Private key/password tidak tersimpan di registry, log, paket lisensi, maupun lampiran email.
