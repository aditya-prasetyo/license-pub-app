# License Accounting Soft

Tool internal untuk menerbitkan lisensi offline aplikasi **accounting-soft**.

## Skema lisensi

Lisensi menggunakan skema **Perpetual dengan Aktivasi Tahunan**: pembelian satu
kali, sedangkan file aktivasi berlaku satu tahun dengan masa tenggang 30 hari.
Renewal gratis hanya diterbitkan untuk perangkat terakhir yang terdaftar.

Registry pelanggan, kontak, perangkat aktif, dan audit penerbitan tersimpan lokal
di `<folder arsip>/data/issuer.db`. Backup database dan private key tersebut; jangan
kirimkan kepada pelanggan atau memasukkannya ke Git.

Gunakan **Terbitkan Aktivasi** untuk pelanggan baru dan isi kontak verifikasi.
Gunakan **Renewal / Pindah Device** dengan License ID yang sama; kosongkan Device ID
untuk perangkat yang sama atau isi Device ID baru untuk perpindahan. Lisensi lama
akan diimpor ke registry saat pertama kali direnewal.

## Dashboard browser lokal

Penerbit Lisensi adalah aplikasi Flask lokal yang berjalan pada
`http://127.0.0.1:5100` dan membukanya pada browser default. Tidak ada EXE,
installer, maupun proses build. Jalankan `start_license_issuer.bat`; skrip akan
membuat `venv` dan memasang dependency saat penggunaan pertama. Aplikasi hanya
mendengarkan `127.0.0.1`, bukan jaringan publik.

Di Linux, jalankan:

```bash
chmod +x start_license_issuer.sh
./start_license_issuer.sh
```

Pada penggunaan pertama, dashboard meminta pembuatan password admin. Dashboard
menyediakan penerbitan Aktivasi, Renewal/Pindah Device, Recovery Password, serta
**Periksa Lisensi Sekarang** dan pengaturan startup Windows. Snapshot Syarat dan
Ketentuan tersimpan di `%LOCALAPPDATA%\AccountingSoftLicenseIssuer\legal\terms-v1.2`
dalam format TXT, SHA-256, manifest, dan PDF; versi/hash tersebut ikut ditandatangani
pada setiap aktivasi dan renewal.
Database, konfigurasi, serta log disimpan di
`%LOCALAPPDATA%\AccountingSoftLicenseIssuer`. Registry serta arsip pelanggan lama
langsung terbaca.

Integrasi Gmail masih memerlukan OAuth Client dari Google. Dashboard sudah
menyiapkan monitoring renewal; jangan menyimpan `client_secret.json` atau token
Gmail ke Git.

## Menerbitkan Lisensi melalui Browser

1. Jalankan `start_license_issuer.bat`.
2. Browser membuka `http://127.0.0.1:5100`.
3. Buat password dashboard pada penggunaan pertama.
4. Masukkan path private key dan passwordnya hanya saat menerbitkan file; keduanya tidak disimpan.
5. Klik **Terbitkan & Unduh JSON**, **Terbitkan & Unduh Renewal**, atau **Terbitkan & Unduh Recovery**.
   Renewal membuka halaman untuk mengunduh JSON dan menyiapkan draf Gmail. Tombol
   **Unduh Syarat & Ketentuan v1.2 (PDF)** tersedia pada dashboard.

Arsip default berada di `%LOCALAPPDATA%\AccountingSoftLicenseIssuer\issued`. Setiap lisensi
memiliki satu `activation.json`, sementara setiap permintaan reset menghasilkan file baru:

```text
issued\ACS-XXXXXXXXXX\
├── activation.json
└── recoveries\
    ├── 20260813-101500_RST-XXXXXXXXXXXX.json
    └── 20260815-083000_RST-YYYYYYYYYYYY.json
```

File aktivasi yang sama boleh dikirim berkali-kali. Aplikasi membandingkan isi dan signature;
arsip lama tidak ditimpa. Jika License ID sama tetapi isinya berbeda, penerbitan dihentikan.

Private key tidak boleh dimasukkan ke repository, aplikasi pelanggan, atau dibagikan ke pihak lain. Tool akan meminta password untuk mengenkripsi private key saat dibuat dan untuk membukanya saat menerbitkan lisensi.

## Membuat pasangan key

```powershell
python -m pip install -r requirements.txt
python tools/generate_license_keypair.py --private-key C:\secure\accounting-soft-license-private.pem
```

Simpan private key di tempat aman di luar folder proyek, misalnya `F:\Secure\accounting-soft-private.pem`, lalu buat satu salinan cadangan pada device kedua atau USB terenkripsi. Salin public key yang ditampilkan ke
`F:\Coding\accounting-soft\app\license_public_key.py` sebelum membuat paket rilis.

## Menerbitkan lisensi

Pelanggan membuka halaman Aktivasi pada aplikasi lalu mengirim Device ID secara sadar.

```powershell
python tools/issue_license.py
```

Tool akan menanyakan lokasi private key, nama pelanggan, Device ID, edisi, masa dukungan, dan nama file output. Kirim file JSON hasilnya kepada pelanggan untuk dipasang melalui halaman Aktivasi.
Tool terminal juga menghasilkan format aktivasi tahunan yang mengikat versi serta hash
Syarat dan Ketentuan saat ini.

Argumen tetap tersedia bila Anda ingin otomasi, misalnya `--private-key`, `--customer`, `--device-id`, dan `--output`.

## Keamanan

- Public key boleh ditanam di aplikasi pelanggan; hanya digunakan memverifikasi signature.
- Private key harus dicadangkan secara terenkripsi dan tidak pernah dibagikan.
- Tool dan aplikasi tidak mengirim telemetri, email, atau data perangkat otomatis.
- Jangan pernah menyimpan password private key dalam file teks biasa.

## Recovery password admin

Terbitkan lisensi recovery khusus (contoh masa berlaku 48 jam):

```powershell
python tools/issue_license.py --private-key private_key.pem --customer "Nama Pelanggan" --device-id "DEVICE-ID" --target-license-id "ACS-XXXXXXXXXX" --output recovery.json --reset-admin-password --reset-valid-hours 48
```

File hanya berlaku pada Device ID yang sesuai dan setiap `reset_id` hanya dapat digunakan
sekali. Setelah diunggah melalui **Lupa Password Admin**, password akun `admin` menjadi
`admin123` dan wajib langsung diganti. Data akuntansi tidak dihapus.
