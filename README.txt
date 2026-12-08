INVESTMENT MANAGEMENT SYSTEM V3

Isi:
- app.py
- requirements.txt

Jalankan:
1. Python 3.10+
2. pip install -r requirements.txt
3. streamlit run app.py

Login awal:
Username: admin
Password: GantiPassword123!
Segera ubah melalui menu Keamanan.

Fitur:
- Banyak unit usaha.
- Banyak investor.
- Satu kontrak hanya untuk satu investor dan satu unit usaha.
- Parameter imbal hasil bulanan default 0,5%.
- Jadwal pembayaran 12 bulan.
- Kuitansi pembayaran PDF.
- Draf administrasi PDF.
- Pencatatan pengembalian modal.
- Perpanjangan dicatat sebagai kontrak baru agar riwayat lama tidak tertimpa.
- Laporan kontrak, pembayaran, dan mutasi modal CSV.
- Login administrator.

PENTING:
Aplikasi ini hanya alat administrasi/pencatatan, bukan izin menghimpun dana dan bukan platform investasi berizin.
Skema pembayaran 0,5% tetap per bulan bukan otomatis bagi hasil keuntungan aktual. Sebelum menawarkan atau menerima dana dari banyak orang, minta advokat/notaris dan penasihat perizinan memeriksa struktur hukum, perizinan, pajak, pengungkapan risiko, dan kontraknya. PDF kontrak diberi label DRAF dan bukan kontrak siap tanda tangan.
Untuk data nyata, gunakan hosting privat, HTTPS, database persisten, backup terenkripsi, kontrol akses, dan audit log. Jangan menyimpan data identitas sensitif di repo publik.
