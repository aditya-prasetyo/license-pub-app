# License Accounting Soft

Tool internal untuk menerbitkan lisensi offline aplikasi **accounting-soft**.

## Aplikasi GUI Windows

Jalankan langsung dari source:

```powershell
python issuer_app.py
```

Atau buat executable Windows dengan `build_windows.bat`, lalu gunakan:

```text
dist\AccountingSoftLicenseIssuer.exe
```

Aplikasi menyediakan tiga menu:

- **Terbitkan Aktivasi** untuk membuat lisensi pelanggan baru.
- **Recovery Password** untuk memverifikasi file aktivasi yang dikirim pelanggan dan membuat recovery baru.
- **Arsip Lisensi** untuk melihat lisensi dan jumlah recovery yang pernah diterbitkan.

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
