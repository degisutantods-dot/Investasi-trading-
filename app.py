import streamlit as st
import sqlite3, csv, io, calendar, hashlib, secrets, os
from datetime import date, datetime, timedelta
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.units import mm

st.set_page_config(page_title="Investment Management System V4.1", page_icon="📊", layout="wide")
DB = os.getenv("INVESTMENT_DB", "investment_v3.db")  # mempertahankan database V3 agar data lama tetap terbaca

def db_connect():
    c = sqlite3.connect(DB, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY, username TEXT UNIQUE, salt TEXT, password_hash TEXT
    );
    CREATE TABLE IF NOT EXISTS businesses(
      id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT UNIQUE, name TEXT NOT NULL,
      category TEXT, description TEXT, location TEXT, status TEXT DEFAULT 'Aktif',
      created_at TEXT
    );
    CREATE TABLE IF NOT EXISTS investors(
      id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT UNIQUE, name TEXT NOT NULL,
      identity TEXT, phone TEXT, email TEXT, address TEXT, created_at TEXT
    );
    CREATE TABLE IF NOT EXISTS contracts(
      id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT UNIQUE,
      investor_id INTEGER NOT NULL, business_id INTEGER NOT NULL,
      amount REAL NOT NULL, rate REAL NOT NULL DEFAULT 0.5,
      start_date TEXT NOT NULL, term_months INTEGER NOT NULL DEFAULT 12,
      payment_day INTEGER NOT NULL, principal_return_date TEXT,
      principal_return_method TEXT, status TEXT DEFAULT 'Menunggu pemeriksaan',
      legal_review TEXT DEFAULT 'Belum diperiksa', purpose TEXT, notes TEXT,
      created_at TEXT,
      FOREIGN KEY(investor_id) REFERENCES investors(id),
      FOREIGN KEY(business_id) REFERENCES businesses(id)
    );
    CREATE TABLE IF NOT EXISTS payments(
      id INTEGER PRIMARY KEY AUTOINCREMENT, contract_id INTEGER NOT NULL,
      period_no INTEGER NOT NULL, due_date TEXT NOT NULL, amount REAL NOT NULL,
      paid_date TEXT, status TEXT DEFAULT 'Belum dibayar', receipt_no TEXT,
      reference TEXT, note TEXT, UNIQUE(contract_id,period_no),
      FOREIGN KEY(contract_id) REFERENCES contracts(id)
    );
    CREATE TABLE IF NOT EXISTS capital_transactions(
      id INTEGER PRIMARY KEY AUTOINCREMENT, contract_id INTEGER NOT NULL,
      txn_date TEXT NOT NULL, txn_type TEXT NOT NULL, amount REAL NOT NULL,
      reference TEXT, note TEXT,
      FOREIGN KEY(contract_id) REFERENCES contracts(id)
    );
    CREATE TABLE IF NOT EXISTS extensions(
      id INTEGER PRIMARY KEY AUTOINCREMENT, contract_id INTEGER NOT NULL,
      old_end TEXT NOT NULL, new_start TEXT NOT NULL, new_end TEXT NOT NULL,
      amount REAL NOT NULL, rate REAL NOT NULL, term_months INTEGER NOT NULL,
      approved INTEGER DEFAULT 0, created_at TEXT,
      FOREIGN KEY(contract_id) REFERENCES contracts(id)
    );
    CREATE TABLE IF NOT EXISTS collateral(
      id INTEGER PRIMARY KEY AUTOINCREMENT, contract_id INTEGER NOT NULL UNIQUE,
      collateral_value REAL NOT NULL, weight_gram REAL, purity TEXT,
      certificate_no TEXT, handover_date TEXT, status TEXT DEFAULT 'Belum diserahkan',
      photo BLOB, photo_name TEXT, notes TEXT,
      FOREIGN KEY(contract_id) REFERENCES contracts(id)
    );
    """)
    c.commit()
    return c

con = db_connect()

def hash_pw(p, salt):
    return hashlib.pbkdf2_hmac("sha256", p.encode(), salt.encode(), 180000).hex()

if con.execute("SELECT COUNT(*) n FROM users").fetchone()["n"] == 0:
    salt = secrets.token_hex(16)
    con.execute("INSERT INTO users(username,salt,password_hash) VALUES(?,?,?)",
                ("admin", salt, hash_pw("GantiPassword123!", salt)))
    con.commit()

def rupiah(x):
    return "Rp" + f"{float(x or 0):,.0f}".replace(",", ".")

def add_months(d, n):
    m = d.month - 1 + n
    y = d.year + m // 12
    m = m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y,m)[1]))

def contract_end(c):
    return add_months(date.fromisoformat(c["start_date"]), int(c["term_months"]))

def make_schedule(c):
    start = date.fromisoformat(c["start_date"])
    for n in range(1, int(c["term_months"])+1):
        target = add_months(start, n)
        due = date(target.year, target.month, min(int(c["payment_day"]), calendar.monthrange(target.year,target.month)[1]))
        amt = float(c["amount"]) * float(c["rate"]) / 100
        con.execute("INSERT OR IGNORE INTO payments(contract_id,period_no,due_date,amount) VALUES(?,?,?,?)",
                    (c["id"], n, due.isoformat(), amt))
    con.commit()

def new_code(prefix):
    return prefix + "-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f")[-18:]

def pdf_doc(title, paragraphs):
    b = io.BytesIO()
    doc = SimpleDocTemplate(b, pagesize=A4, rightMargin=18*mm, leftMargin=18*mm,
                            topMargin=18*mm, bottomMargin=18*mm)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="T", parent=styles["Title"], alignment=TA_CENTER, fontSize=14, leading=18))
    styles.add(ParagraphStyle(name="B", parent=styles["BodyText"], fontSize=9, leading=13))
    story = [Paragraph(title, styles["T"]), Spacer(1, 6*mm)]
    for p in paragraphs:
        story.extend([Paragraph(p, styles["B"]), Spacer(1, 3*mm)])
    doc.build(story)
    b.seek(0)
    return b

def contract_pdf(c):
    inv = con.execute("SELECT * FROM investors WHERE id=?", (c["investor_id"],)).fetchone()
    bus = con.execute("SELECT * FROM businesses WHERE id=?", (c["business_id"],)).fetchone()
    end = contract_end(c)
    j = con.execute("SELECT * FROM collateral WHERE contract_id=?", (c["id"],)).fetchone()
    jaminan_text = (
        f"Jaminan yang dicatat: logam mulia dengan nilai target 70% dari dana, yaitu <b>{rupiah(j['collateral_value'])}</b>. "
        f"Berat: {j['weight_gram'] or '-'} gram; kadar: {j['purity'] or '-'}; nomor sertifikat: {j['certificate_no'] or '-'}. "
        f"Tanggal penyerahan: {j['handover_date'] or '-'}; status: {j['status']}. "
        "Nilai target ini bukan penilaian independen atas emas dan tidak menjamin pengembalian penuh modal."
        if j else
        f"Jaminan logam mulia yang direncanakan: 70% dari nilai dana, yaitu <b>{rupiah(float(c['amount'])*0.70)}</b>. "
        "Rincian berat, kadar, sertifikat, bukti kepemilikan, penyerahan, penyimpanan, dan mekanisme eksekusi wajib dilengkapi serta disepakati tertulis."
    )
    return pdf_doc("DRAF ADMINISTRASI KERJA SAMA PENDANAAN", [
        "<b>PERHATIAN: DRAF INI BUKAN KONTRAK SIAP TANDA TANGAN.</b> Struktur penghimpunan dana, perizinan, pajak, dan ketentuan imbal hasil wajib ditelaah advokat/notaris serta penasihat perizinan yang kompeten terlebih dahulu.",
        f"Nomor referensi: <b>{c['code']}</b>",
        f"Pihak investor: <b>{inv['name']}</b>, identitas: {inv['identity'] or '-'}, alamat: {inv['address'] or '-'}, telepon: {inv['phone'] or '-'}",
        f"Pengelola/perorangan: ________________________________ (isi nama lengkap dan identitas hukum).",
        f"Unit usaha yang dicatat: <b>{bus['name']}</b> ({bus['category'] or 'Kategori belum diisi'}). Satu kontrak hanya terhubung ke satu investor dan satu unit usaha.",
        f"Nilai dana yang dicatat: <b>{rupiah(c['amount'])}</b>. Tujuan penggunaan: {c['purpose'] or 'Belum diisi'}.",
        jaminan_text,
        f"Periode administrasi: {date.fromisoformat(c['start_date']).strftime('%d-%m-%Y')} sampai {end.strftime('%d-%m-%Y')} ({c['term_months']} bulan).",
        f"Parameter simulasi pembayaran: {c['rate']}% per bulan dari nilai awal, yaitu <b>{rupiah(c['amount']*c['rate']/100)}</b> per bulan. Angka ini merupakan parameter pencatatan, bukan pernyataan bahwa pembayaran dijamin atau bahwa skema ini telah memperoleh izin.",
        "Sebelum digunakan, para pihak dan penasihat hukum harus menentukan secara tertulis sifat hubungan hukumnya (misalnya pinjaman, penyertaan modal, atau instrumen lain), dasar pembayaran, risiko, kondisi gagal bayar, pengembalian modal, hak informasi, pajak, serta mekanisme penyelesaian sengketa. Jangan menyebut pembayaran tetap sebagai bagi hasil laba aktual.",
        f"Jadwal administrasi pembayaran: tanggal {c['payment_day']} setiap bulan. Kewajiban aktual hanya mengikuti dokumen final yang telah diperiksa dan disepakati secara sah.",
        f"Pengembalian modal: tanggal rencana {c['principal_return_date'] or 'belum ditentukan'}; metode/cara: {c['principal_return_method'] or 'belum ditentukan'}. Ketentuan final wajib dirumuskan dan ditelaah.",
        "Perpanjangan hanya dicatat setelah persetujuan tertulis para pihak dan pemeriksaan ulang ketentuan hukum yang berlaku.",
        "Tempat dan tanggal: ________________________________",
        "<br/><br/>PENGELOLA                              INVESTOR",
        "<br/><br/><br/>(____________________)                 (" + inv["name"] + ")"
    ])

def receipt_pdf(c, p, inv):
    return pdf_doc("KUITANSI PEMBAYARAN", [
        f"Nomor kuitansi: <b>{p['receipt_no'] or '-'}</b>",
        f"Nama investor: <b>{inv['name']}</b>",
        f"Nomor kontrak: {c['code']}",
        f"Pembayaran periode ke-{p['period_no']} dengan nilai <b>{rupiah(p['amount'])}</b>.",
        f"Tanggal jatuh tempo: {p['due_date']}; tanggal diterima: <b>{p['paid_date'] or '-'}</b>.",
        f"Referensi transaksi: {p['reference'] or '-'}; catatan: {p['note'] or '-'}",
        "<br/><br/>Penerima, <br/><br/><br/>(____________________)"
    ])

def login_screen():
    st.title("🔐 Investment Management System V4.1 — Pengelola")
    with st.form("login"):
        u = st.text_input("Username", "admin")
        p = st.text_input("Password", type="password")
        ok = st.form_submit_button("Masuk", type="primary")
    if ok:
        user = con.execute("SELECT * FROM users WHERE username=?", (u,)).fetchone()
        if user and secrets.compare_digest(hash_pw(p, user["salt"]), user["password_hash"]):
            st.session_state.logged = True
            st.rerun()
        st.error("Username atau password salah.")
    st.info("Login awal: admin / GantiPassword123! — ubah segera melalui menu Keamanan.")
    st.stop()

if not st.session_state.get("logged"):
    login_screen()

st.title("📊 Investment Management System V4.1")
st.caption("ADMIN/PENGELOLA: Anda mengelola data investor, kontrak, pembayaran, dan pencatatan jaminan logam mulia.")

with st.sidebar:
    page = st.radio("Menu", ["Dashboard", "Unit usaha", "Investor", "Buat kontrak", "Daftar kontrak & dokumen", "Jaminan logam mulia",
                             "Pembayaran bulanan", "Pengembalian modal", "Perpanjangan", "Laporan & ekspor", "Keamanan"])
    if st.button("Keluar"):
        st.session_state.logged = False
        st.rerun()

businesses = con.execute("SELECT * FROM businesses ORDER BY name").fetchall()
investors = con.execute("SELECT * FROM investors ORDER BY name").fetchall()
contracts = con.execute("SELECT * FROM contracts ORDER BY id DESC").fetchall()
all_payments = con.execute("SELECT * FROM payments").fetchall()
today = date.today()

if page == "Dashboard":
    active = [c for c in contracts if c["status"] == "Aktif"]
    pending = [c for c in contracts if c["status"] == "Menunggu pemeriksaan"]
    paid = sum(p["amount"] for p in all_payments if p["status"] == "Sudah dibayar")
    unpaid = sum(p["amount"] for p in all_payments if p["status"] == "Belum dibayar")
    cols = st.columns(5)
    cols[0].metric("Investor", len(investors))
    cols[1].metric("Unit usaha", len(businesses))
    cols[2].metric("Kontrak aktif", len(active))
    cols[3].metric("Pembayaran tercatat", rupiah(paid))
    cols[4].metric("Jadwal belum lunas", rupiah(unpaid))
    collateral_total = con.execute("SELECT COALESCE(SUM(collateral_value),0) n FROM collateral").fetchone()["n"]
    st.metric("Total nilai jaminan logam mulia (target 70%)", rupiah(collateral_total))
    st.subheader("Ringkasan jaminan per investor")
    jrows = con.execute("""SELECT c.code, i.name investor, c.amount,
        COALESCE(j.collateral_value,c.amount*0.70) target_value,
        j.weight_gram, j.purity, j.certificate_no,
        COALESCE(j.status,'Belum dicatat') collateral_status
        FROM contracts c JOIN investors i ON i.id=c.investor_id
        LEFT JOIN collateral j ON j.contract_id=c.id ORDER BY c.id DESC""").fetchall()
    if jrows:
        st.dataframe([{"Investor":r["investor"],"Kontrak":r["code"],"Investasi":rupiah(r["amount"]),
            "Target jaminan 70%":rupiah(r["target_value"]),"Berat (gram)":r["weight_gram"] or "-",
            "Kadar":r["purity"] or "-","No. sertifikat":r["certificate_no"] or "-",
            "Status jaminan":r["collateral_status"]} for r in jrows], use_container_width=True, hide_index=True)
    else:
        st.info("Belum ada kontrak untuk ditampilkan.")
    st.subheader("Status pemeriksaan sebelum aktivasi")
    st.warning(f"{len(pending)} kontrak masih menunggu pemeriksaan. Jangan menerima/menawarkan dana hanya berdasarkan aplikasi ini. Aktifkan kontrak setelah pemeriksaan legalitas dan persetujuan terdokumentasi.")
    st.subheader("Jatuh tempo terdekat")
    rows = con.execute("""SELECT p.*,c.code,i.name FROM payments p JOIN contracts c ON c.id=p.contract_id
                          JOIN investors i ON i.id=c.investor_id WHERE p.status='Belum dibayar'
                          ORDER BY p.due_date LIMIT 15""").fetchall()
    if rows:
        st.dataframe([{"Investor":r["name"],"Kontrak":r["code"],"Periode":r["period_no"],"Jatuh tempo":r["due_date"],
                       "Nominal simulasi":rupiah(r["amount"]),"Status waktu":"Terlambat" if date.fromisoformat(r["due_date"])<today else "Akan datang"} for r in rows],
                     use_container_width=True, hide_index=True)
    else: st.info("Belum ada jadwal pembayaran.")

elif page == "Unit usaha":
    st.subheader("Tambah unit usaha")
    with st.form("business"):
        name = st.text_input("Nama unit usaha *")
        cat = st.selectbox("Kategori", ["Perdagangan", "Kuliner", "Properti", "Peternakan", "Jasa", "Lainnya"])
        desc = st.text_area("Deskripsi")
        loc = st.text_input("Lokasi usaha")
        ok = st.form_submit_button("Simpan unit usaha", type="primary")
    if ok:
        if not name.strip(): st.error("Nama unit usaha wajib diisi.")
        else:
            code = new_code("BUS")
            try:
                con.execute("INSERT INTO businesses(code,name,category,description,location,created_at) VALUES(?,?,?,?,?,?)",
                            (code,name.strip(),cat,desc,loc,datetime.now().isoformat()))
                con.commit(); st.success(f"Unit usaha tersimpan: {code}"); st.rerun()
            except sqlite3.IntegrityError: st.error("Kode unit usaha duplikat, silakan coba lagi.")
    st.subheader("Daftar unit usaha")
    if businesses:
        st.dataframe([{"Kode":b["code"],"Nama":b["name"],"Kategori":b["category"],"Lokasi":b["location"],"Status":b["status"]} for b in businesses],
                     use_container_width=True, hide_index=True)
    else: st.info("Belum ada unit usaha.")

elif page == "Investor":
    st.subheader("Tambah data investor")
    with st.form("investor", clear_on_submit=True):
        name = st.text_input("Nama lengkap *")
        ident = st.text_input("Nomor identitas (catat seperlunya)")
        phone = st.text_input("Telepon")
        email = st.text_input("Email")
        address = st.text_area("Alamat")
        ok = st.form_submit_button("Simpan investor", type="primary")
    if ok:
        if not name.strip(): st.error("Nama wajib diisi.")
        else:
            code = new_code("INV")
            con.execute("INSERT INTO investors(code,name,identity,phone,email,address,created_at) VALUES(?,?,?,?,?,?,?)",
                        (code,name.strip(),ident,phone,email,address,datetime.now().isoformat()))
            con.commit(); st.success(f"Investor tersimpan: {code}"); st.rerun()
    st.subheader("Daftar investor")
    if investors:
        st.dataframe([{"Kode":i["code"],"Nama":i["name"],"Telepon":i["phone"],"Email":i["email"]} for i in investors],
                     use_container_width=True, hide_index=True)
        st.divider()
        st.subheader("Hapus data investor")
        st.warning("Demi menjaga riwayat transaksi, investor yang sudah memiliki kontrak tidak dapat dihapus. Hapus hanya tersedia untuk data investor yang belum pernah terhubung ke kontrak.")
        deletable = []
        for investor in investors:
            linked = con.execute("SELECT COUNT(*) n FROM contracts WHERE investor_id=?", (investor["id"],)).fetchone()["n"]
            if linked == 0:
                deletable.append(investor)
        if deletable:
            delete_map = {f"{i['code']} — {i['name']}": i["id"] for i in deletable}
            with st.form("delete_investor_form"):
                selected_delete = st.selectbox("Pilih investor yang akan dihapus", list(delete_map))
                confirm_delete = st.checkbox("Saya yakin ingin menghapus data investor ini secara permanen")
                delete_submit = st.form_submit_button("Hapus investor", type="primary")
            if delete_submit:
                if not confirm_delete:
                    st.error("Centang konfirmasi terlebih dahulu.")
                else:
                    try:
                        con.execute("DELETE FROM investors WHERE id=?", (delete_map[selected_delete],))
                        con.commit()
                        st.success("Data investor berhasil dihapus.")
                        st.rerun()
                    except sqlite3.IntegrityError:
                        con.rollback()
                        st.error("Data tidak dapat dihapus karena sudah memiliki keterkaitan dengan catatan lain.")
        else:
            st.info("Tidak ada investor yang bisa dihapus. Investor yang sudah memiliki kontrak tetap disimpan untuk menjaga riwayat administrasi.")
    else:
        st.info("Belum ada investor.")

elif page == "Buat kontrak":
    st.subheader("Buat catatan kontrak investasi")
    st.info("Satu kontrak hanya untuk satu investor dan satu unit usaha. Parameter 0,5% dicatat sebagai simulasi imbal hasil tetap, bukan bagi hasil laba aktual.")
    if not businesses or not investors:
        st.warning("Tambahkan minimal satu unit usaha dan satu investor terlebih dahulu.")
    else:
        with st.form("contract"):
            inv_map = {f"{i['code']} — {i['name']}":i["id"] for i in investors}
            bus_map = {f"{b['code']} — {b['name']}":b["id"] for b in businesses}
            inv_label = st.selectbox("Investor", list(inv_map))
            bus_label = st.selectbox("Unit usaha", list(bus_map))
            amount = st.number_input("Nominal dana (Rp)", min_value=1_000_000, value=10_000_000, step=1_000_000)
            rate = st.number_input("Parameter imbal hasil bulanan (%)", min_value=0.0, max_value=100.0, value=0.5, step=0.1)
            start = st.date_input("Tanggal mulai", value=today)
            term = st.selectbox("Jangka waktu", [12], format_func=lambda x:"12 bulan")
            pday = st.number_input("Tanggal jadwal bulanan", min_value=1, max_value=28, value=min(today.day,28))
            return_date = st.date_input("Tanggal rencana pengembalian modal", value=add_months(today,12))
            return_method = st.text_input("Metode pengembalian modal", "Transfer bank sesuai kesepakatan final")
            purpose = st.text_area("Tujuan penggunaan dana")
            st.markdown("#### Jaminan logam mulia dari pengelola kepada investor")
            collateral_value = float(amount) * 0.70
            st.metric("Nilai jaminan target (70%)", rupiah(collateral_value))
            st.caption("Nilai rupiah jaminan adalah target pencatatan. Berat gram harus diisi berdasarkan harga emas yang disepakati dan bukti fisik/sertifikat; aplikasi tidak mengambil harga emas otomatis.")
            gold_gram = st.number_input("Berat logam mulia (gram)", min_value=0.0, value=0.0, step=0.1, format="%.2f")
            gold_purity = st.text_input("Kadar logam mulia", "999.9")
            certificate_no = st.text_input("Nomor sertifikat")
            handover_date = st.date_input("Tanggal penyerahan jaminan", value=today)
            collateral_status = st.selectbox("Status jaminan", ["Belum diserahkan", "Sudah diserahkan kepada investor"])
            collateral_photo = st.file_uploader("Foto sertifikat/bukti logam mulia", type=["png", "jpg", "jpeg", "pdf"])
            collateral_notes = st.text_area("Catatan jaminan")
            legal = st.selectbox("Status pemeriksaan legalitas", ["Belum diperiksa","Sedang diperiksa","Telah diperiksa oleh penasihat kompeten"])
            approved = st.checkbox("Dokumen final dan persetujuan tertulis telah diperiksa; saya berwenang mencatat status aktif")
            ok = st.form_submit_button("Simpan kontrak", type="primary")
        if ok:
            code = new_code("CTR")
            status = "Aktif" if approved and legal == "Telah diperiksa oleh penasihat kompeten" else "Menunggu pemeriksaan"
            cur = con.execute("""INSERT INTO contracts(code,investor_id,business_id,amount,rate,start_date,term_months,payment_day,
                              principal_return_date,principal_return_method,status,legal_review,purpose,created_at)
                              VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                              (code,inv_map[inv_label],bus_map[bus_label],amount,rate,start.isoformat(),term,pday,
                               return_date.isoformat(),return_method,status,legal,purpose,datetime.now().isoformat()))
            con.commit()
            c = con.execute("SELECT * FROM contracts WHERE id=?", (cur.lastrowid,)).fetchone()
            make_schedule(c)
            photo_bytes = collateral_photo.getvalue() if collateral_photo is not None else None
            photo_name = collateral_photo.name if collateral_photo is not None else None
            con.execute("""INSERT INTO collateral(contract_id,collateral_value,weight_gram,purity,certificate_no,
                           handover_date,status,photo,photo_name,notes) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                        (c["id"],collateral_value,gold_gram or None,gold_purity or None,certificate_no or None,
                         handover_date.isoformat() if collateral_status == "Sudah diserahkan kepada investor" else None,
                         collateral_status,photo_bytes,photo_name,collateral_notes))
            con.execute("INSERT INTO capital_transactions(contract_id,txn_date,txn_type,amount,note) VALUES(?,?,?,?,?)",
                        (c["id"],start.isoformat(),"Penerimaan modal dicatat",amount,"Isi referensi bukti transfer pada menu laporan/database sesuai SOP."))
            con.commit()
            st.success(f"Kontrak {code} tersimpan dengan status: {status}. Jadwal 12 bulan dibuat sebagai rencana administrasi.")

elif page == "Daftar kontrak & dokumen":
    if not contracts: st.info("Belum ada kontrak.")
    else:
        labels = {f"{c['code']} — {c['status']}":c["id"] for c in contracts}
        selected = st.selectbox("Pilih kontrak", list(labels))
        c = con.execute("SELECT * FROM contracts WHERE id=?", (labels[selected],)).fetchone()
        inv = con.execute("SELECT * FROM investors WHERE id=?", (c["investor_id"],)).fetchone()
        bus = con.execute("SELECT * FROM businesses WHERE id=?", (c["business_id"],)).fetchone()
        st.write(f"**Investor:** {inv['name']} | **Unit usaha:** {bus['name']}")
        st.write(f"**Nominal:** {rupiah(c['amount'])} | **Parameter bulanan:** {c['rate']}% = {rupiah(c['amount']*c['rate']/100)}")
        st.write(f"**Periode:** {c['start_date']} s.d. {contract_end(c)} | **Status:** {c['status']} | **Pemeriksaan:** {c['legal_review']}")
        j = con.execute("SELECT * FROM collateral WHERE contract_id=?", (c["id"],)).fetchone()
        if j:
            st.markdown("#### Jaminan logam mulia")
            st.write(f"Nilai target 70%: **{rupiah(j['collateral_value'])}** | Berat: **{j['weight_gram'] or '-'} gram** | Kadar: **{j['purity'] or '-'}**")
            st.write(f"Sertifikat: **{j['certificate_no'] or '-'}** | Status: **{j['status']}** | Tanggal serah: **{j['handover_date'] or '-'}**")
            if j["photo"]:
                st.download_button("Unduh foto/berkas bukti jaminan", bytes(j["photo"]), j["photo_name"] or f"Bukti_jaminan_{c['code']}", "application/octet-stream")
        st.download_button("Unduh draf administrasi PDF", contract_pdf(c), f"Draf_{c['code']}.pdf", "application/pdf")
        if j:
            with st.form("collateral_update"):
                st.markdown("#### Perbarui catatan jaminan")
                new_weight = st.number_input("Berat emas (gram)", min_value=0.0, value=float(j["weight_gram"] or 0.0), step=0.1, format="%.2f")
                new_purity = st.text_input("Kadar", value=j["purity"] or "")
                new_cert = st.text_input("Nomor sertifikat", value=j["certificate_no"] or "")
                new_status = st.selectbox("Status jaminan", ["Belum diserahkan", "Sudah diserahkan kepada investor", "Dikembalikan kepada pengelola"],
                    index=["Belum diserahkan", "Sudah diserahkan kepada investor", "Dikembalikan kepada pengelola"].index(j["status"]) if j["status"] in ["Belum diserahkan", "Sudah diserahkan kepada investor", "Dikembalikan kepada pengelola"] else 0)
                new_handover = st.date_input("Tanggal penyerahan", value=date.fromisoformat(j["handover_date"]) if j["handover_date"] else today)
                new_notes = st.text_area("Catatan jaminan", value=j["notes"] or "")
                save_j = st.form_submit_button("Simpan perubahan jaminan")
            if save_j:
                con.execute("""UPDATE collateral SET weight_gram=?,purity=?,certificate_no=?,status=?,handover_date=?,notes=?
                               WHERE contract_id=?""",
                    (new_weight or None,new_purity or None,new_cert or None,new_status,
                     new_handover.isoformat() if new_status == "Sudah diserahkan kepada investor" else None,new_notes,c["id"]))
                con.commit()
                st.success("Catatan jaminan diperbarui.")
                st.rerun()
        with st.form("contract_status"):
            legal = st.selectbox("Status pemeriksaan", ["Belum diperiksa","Sedang diperiksa","Telah diperiksa oleh penasihat kompeten"],
                                 index=["Belum diperiksa","Sedang diperiksa","Telah diperiksa oleh penasihat kompeten"].index(c["legal_review"]))
            status = st.selectbox("Status kontrak", ["Menunggu pemeriksaan","Aktif","Selesai","Dihentikan"],
                                  index=["Menunggu pemeriksaan","Aktif","Selesai","Dihentikan"].index(c["status"]))
            save = st.form_submit_button("Simpan status")
        if save:
            if status == "Aktif" and legal != "Telah diperiksa oleh penasihat kompeten":
                st.error("Kontrak tidak dapat diaktifkan sebelum status pemeriksaan dinyatakan selesai.")
            else:
                con.execute("UPDATE contracts SET legal_review=?,status=? WHERE id=?", (legal,status,c["id"]))
                con.commit(); st.success("Status diperbarui.")

elif page == "Jaminan logam mulia":
    st.subheader("Jaminan logam mulia — tanggung jawab pengelola kepada investor")
    st.info("Halaman ini mencatat jaminan yang disediakan PENGELOLA kepada INVESTOR. Nilai target dihitung 70% dari nominal investasi. Catatan aplikasi bukan bukti kepemilikan, penilaian, atau penyerahan fisik emas.")
    jrows = con.execute("""SELECT c.id contract_id,c.code,c.amount,i.name investor,
        j.id collateral_id,j.collateral_value,j.weight_gram,j.purity,j.certificate_no,
        j.handover_date,j.status,j.notes
        FROM contracts c JOIN investors i ON i.id=c.investor_id
        LEFT JOIN collateral j ON j.contract_id=c.id ORDER BY c.id DESC""").fetchall()
    if jrows:
        st.dataframe([{"Investor":r["investor"],"Kontrak":r["code"],"Investasi":rupiah(r["amount"]),
            "Target 70%":rupiah(float(r["amount"])*0.70),
            "Nilai dicatat":rupiah(r["collateral_value"]) if r["collateral_value"] is not None else "Belum dicatat",
            "Berat gram":r["weight_gram"] or "-","Kadar":r["purity"] or "-",
            "Sertifikat":r["certificate_no"] or "-","Status":r["status"] or "Belum dicatat"} for r in jrows],
            use_container_width=True, hide_index=True)
        labels = {f"{r['code']} — {r['investor']}":r["contract_id"] for r in jrows}
        chosen = st.selectbox("Pilih kontrak untuk melengkapi/memperbarui jaminan", list(labels))
        cid = labels[chosen]
        c = con.execute("SELECT * FROM contracts WHERE id=?", (cid,)).fetchone()
        j = con.execute("SELECT * FROM collateral WHERE contract_id=?", (cid,)).fetchone()
        target = float(c["amount"])*0.70
        st.metric("Target pencatatan jaminan (70% dari investasi)", rupiah(target))
        if j:
            st.caption(f"Status saat ini: {j['status']} • Nilai jaminan tercatat: {rupiah(j['collateral_value'])}")
        else:
            st.warning("Kontrak ini belum memiliki baris catatan jaminan. Isi formulir berikut untuk membuat catatan.")
        with st.form("collateral_v41_form"):
            weight = st.number_input("Berat logam mulia (gram)", min_value=0.0, value=float(j["weight_gram"] or 0.0) if j else 0.0, step=0.1, format="%.2f")
            purity = st.text_input("Kadar logam mulia", value=(j["purity"] or "") if j else "999.9")
            cert = st.text_input("Nomor sertifikat", value=(j["certificate_no"] or "") if j else "")
            status_options = ["Belum diserahkan", "Sudah diserahkan kepada investor", "Dikembalikan kepada pengelola"]
            current_status = j["status"] if j and j["status"] in status_options else "Belum diserahkan"
            status = st.selectbox("Status penyerahan", status_options, index=status_options.index(current_status))
            handover = st.date_input("Tanggal penyerahan", value=date.fromisoformat(j["handover_date"]) if j and j["handover_date"] else today)
            notes = st.text_area("Catatan", value=(j["notes"] or "") if j else "")
            evidence = st.file_uploader("Unggah bukti/sertifikat (opsional)", type=["png","jpg","jpeg","pdf"])
            save_j = st.form_submit_button("Simpan catatan jaminan", type="primary")
        if save_j:
            ev_bytes = evidence.getvalue() if evidence is not None else (bytes(j["photo"]) if j and j["photo"] else None)
            ev_name = evidence.name if evidence is not None else (j["photo_name"] if j else None)
            handover_iso = handover.isoformat() if status == "Sudah diserahkan kepada investor" else None
            if j:
                con.execute("""UPDATE collateral SET collateral_value=?,weight_gram=?,purity=?,certificate_no=?,
                    handover_date=?,status=?,photo=?,photo_name=?,notes=? WHERE contract_id=?""",
                    (target,weight or None,purity or None,cert or None,handover_iso,status,ev_bytes,ev_name,notes,cid))
            else:
                con.execute("""INSERT INTO collateral(contract_id,collateral_value,weight_gram,purity,certificate_no,
                    handover_date,status,photo,photo_name,notes) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (cid,target,weight or None,purity or None,cert or None,handover_iso,status,ev_bytes,ev_name,notes))
            con.commit()
            st.success("Catatan jaminan berhasil disimpan.")
            st.rerun()
    else:
        st.info("Belum ada kontrak. Buat kontrak terlebih dahulu pada menu Buat kontrak.")

elif page == "Pembayaran bulanan":
    rows = con.execute("""SELECT p.*,c.code,c.status AS contract_status,i.name FROM payments p
                          JOIN contracts c ON c.id=p.contract_id JOIN investors i ON i.id=c.investor_id
                          ORDER BY p.due_date""").fetchall()
    if not rows: st.info("Belum ada jadwal.")
    else:
        filter_status = st.selectbox("Filter pembayaran", ["Semua","Belum dibayar","Sudah dibayar"])
        shown = [r for r in rows if filter_status=="Semua" or r["status"]==filter_status]
        st.dataframe([{"Investor":r["name"],"Kontrak":r["code"],"Periode":r["period_no"],"Jatuh tempo":r["due_date"],
                       "Nilai rencana":rupiah(r["amount"]),"Status":r["status"]} for r in shown],
                     use_container_width=True, hide_index=True)
        mapping = {f"{r['code']} | {r['name']} | bulan {r['period_no']}":r["id"] for r in shown}
        if mapping:
            pick = st.selectbox("Pilih jadwal", list(mapping))
            p = con.execute("SELECT * FROM payments WHERE id=?", (mapping[pick],)).fetchone()
            c = con.execute("SELECT * FROM contracts WHERE id=?", (p["contract_id"],)).fetchone()
            inv = con.execute("SELECT * FROM investors WHERE id=?", (c["investor_id"],)).fetchone()
            with st.form("payform"):
                status = st.selectbox("Status", ["Belum dibayar","Sudah dibayar"], index=0 if p["status"]=="Belum dibayar" else 1)
                paid_date = st.date_input("Tanggal pembayaran diterima", value=today)
                reference = st.text_input("Referensi transfer")
                note = st.text_input("Catatan")
                ok = st.form_submit_button("Simpan pembayaran")
            if ok:
                receipt = p["receipt_no"] or new_code("KWT")
                con.execute("UPDATE payments SET status=?,paid_date=?,reference=?,note=?,receipt_no=? WHERE id=?",
                            (status,paid_date.isoformat() if status=="Sudah dibayar" else None,reference,note,
                             receipt if status=="Sudah dibayar" else None,p["id"]))
                con.commit(); st.success("Pembayaran diperbarui."); st.rerun()
            if p["status"]=="Sudah dibayar":
                p = con.execute("SELECT * FROM payments WHERE id=?", (p["id"],)).fetchone()
                st.download_button("Unduh kuitansi PDF", receipt_pdf(c,p,inv), f"Kuitansi_{p['receipt_no']}.pdf", "application/pdf")

elif page == "Pengembalian modal":
    if not contracts: st.info("Belum ada kontrak.")
    else:
        cmap = {f"{c['code']} — {c['status']}":c["id"] for c in contracts}
        sel = st.selectbox("Pilih kontrak", list(cmap))
        c = con.execute("SELECT * FROM contracts WHERE id=?", (cmap[sel],)).fetchone()
        existing = con.execute("SELECT COALESCE(SUM(amount),0) n FROM capital_transactions WHERE contract_id=? AND txn_type='Pengembalian modal'", (c["id"],)).fetchone()["n"]
        st.write(f"Modal awal: **{rupiah(c['amount'])}** | Pengembalian tercatat: **{rupiah(existing)}** | Sisa pencatatan: **{rupiah(max(0,c['amount']-existing))}**")
        with st.form("capital_return"):
            dt = st.date_input("Tanggal transaksi", value=today)
            amount = st.number_input("Nominal pengembalian (Rp)", min_value=1_000, value=max(1_000,int(max(0,c["amount"]-existing))))
            ref = st.text_input("Referensi transfer")
            note = st.text_input("Catatan")
            ok = st.form_submit_button("Catat pengembalian modal")
        if ok:
            if existing + amount > c["amount"]:
                st.error("Jumlah pengembalian melebihi modal awal.")
            else:
                con.execute("INSERT INTO capital_transactions(contract_id,txn_date,txn_type,amount,reference,note) VALUES(?,?,?,?,?,?)",
                            (c["id"],dt.isoformat(),"Pengembalian modal",amount,ref,note))
                con.commit(); st.success("Pengembalian modal dicatat.")
        history = con.execute("SELECT * FROM capital_transactions WHERE contract_id=? ORDER BY txn_date", (c["id"],)).fetchall()
        if history:
            st.dataframe([{"Tanggal":h["txn_date"],"Jenis":h["txn_type"],"Nominal":rupiah(h["amount"]),"Referensi":h["reference"],"Catatan":h["note"]} for h in history],
                         use_container_width=True, hide_index=True)

elif page == "Perpanjangan":
    if not contracts: st.info("Belum ada kontrak.")
    else:
        cmap = {f"{c['code']} — {c['status']}":c["id"] for c in contracts}
        sel = st.selectbox("Pilih kontrak", list(cmap))
        c = con.execute("SELECT * FROM contracts WHERE id=?", (cmap[sel],)).fetchone()
        old_end = contract_end(c)
        st.write(f"Akhir periode saat ini: **{old_end}**")
        with st.form("extend"):
            start = st.date_input("Mulai periode baru", value=old_end)
            amount = st.number_input("Nominal periode baru (Rp)", min_value=1_000_000, value=int(c["amount"]), step=1_000_000)
            rate = st.number_input("Parameter bulanan (%)", min_value=0.0, max_value=100.0, value=float(c["rate"]), step=0.1)
            approved = st.checkbox("Persetujuan tertulis kedua pihak dan pemeriksaan ulang telah selesai")
            ok = st.form_submit_button("Catat perpanjangan")
        if ok:
            new_end = add_months(start,12)
            con.execute("INSERT INTO extensions(contract_id,old_end,new_start,new_end,amount,rate,term_months,approved,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                        (c["id"],old_end.isoformat(),start.isoformat(),new_end.isoformat(),amount,rate,12,1 if approved else 0,datetime.now().isoformat()))
            if approved:
                # Keep prior schedule/history; create a new contract record for clean audit trail.
                code = new_code("CTR")
                cur = con.execute("""INSERT INTO contracts(code,investor_id,business_id,amount,rate,start_date,term_months,payment_day,
                                  principal_return_date,principal_return_method,status,legal_review,purpose,notes,created_at)
                                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                                  (code,c["investor_id"],c["business_id"],amount,rate,start.isoformat(),12,c["payment_day"],
                                   add_months(start,12).isoformat(),c["principal_return_method"],"Menunggu pemeriksaan",
                                   "Belum diperiksa",c["purpose"],"Kontrak baru dari perpanjangan; perlu pemeriksaan dan aktivasi tersendiri.",datetime.now().isoformat()))
                con.commit()
                newc = con.execute("SELECT * FROM contracts WHERE id=?", (cur.lastrowid,)).fetchone()
                make_schedule(newc)
                st.success(f"Perpanjangan dicatat sebagai kontrak baru {code} dan menunggu pemeriksaan.")
            else:
                con.commit(); st.warning("Perpanjangan tercatat menunggu persetujuan; kontrak baru belum dibuat.")

elif page == "Laporan & ekspor":
    st.subheader("Laporan portofolio")
    total_capital = sum(c["amount"] for c in contracts)
    paid = sum(p["amount"] for p in all_payments if p["status"]=="Sudah dibayar")
    pending = sum(p["amount"] for p in all_payments if p["status"]=="Belum dibayar")
    x,y,z = st.columns(3)
    x.metric("Total modal tercatat",rupiah(total_capital))
    y.metric("Pembayaran tercatat",rupiah(paid))
    z.metric("Jadwal belum lunas",rupiah(pending))
    collateral_total = con.execute("SELECT COALESCE(SUM(collateral_value),0) n FROM collateral").fetchone()["n"]
    st.metric("Total jaminan logam mulia tercatat", rupiah(collateral_total))
    if contracts:
        rows=[]
        for c in contracts:
            inv=con.execute("SELECT name FROM investors WHERE id=?",(c["investor_id"],)).fetchone()
            bus=con.execute("SELECT name FROM businesses WHERE id=?",(c["business_id"],)).fetchone()
            j=con.execute("SELECT collateral_value,weight_gram,purity,status FROM collateral WHERE contract_id=?",(c["id"],)).fetchone()
            rows.append({"Kontrak":c["code"],"Investor":inv["name"],"Unit usaha":bus["name"],"Modal":rupiah(c["amount"]),
                         "Jaminan 70%":rupiah(j["collateral_value"]) if j else "-",
                         "Berat emas (gram)":j["weight_gram"] if j else "-",
                         "Status jaminan":j["status"] if j else "-",
                         "Parameter %":c["rate"],"Status":c["status"],"Akhir":contract_end(c).isoformat()})
        st.dataframe(rows,use_container_width=True,hide_index=True)
        out=io.StringIO(); w=csv.writer(out)
        w.writerow(["Kode kontrak","Investor","Unit usaha","Modal","Persentase","Mulai","Durasi","Status"])
        for c in contracts:
            inv=con.execute("SELECT name FROM investors WHERE id=?",(c["investor_id"],)).fetchone()
            bus=con.execute("SELECT name FROM businesses WHERE id=?",(c["business_id"],)).fetchone()
            w.writerow([c["code"],inv["name"],bus["name"],c["amount"],c["rate"],c["start_date"],c["term_months"],c["status"]])
        st.download_button("Unduh laporan kontrak CSV",out.getvalue().encode("utf-8-sig"),"laporan_kontrak.csv","text/csv")
    payout=io.StringIO(); pw=csv.writer(payout)
    pw.writerow(["Kontrak","Investor","Periode","Jatuh tempo","Nominal","Status","Tanggal bayar","Kuitansi","Referensi"])
    for p in con.execute("""SELECT p.*,c.code,i.name FROM payments p JOIN contracts c ON c.id=p.contract_id
                            JOIN investors i ON i.id=c.investor_id ORDER BY p.due_date"""):
        pw.writerow([p["code"],p["name"],p["period_no"],p["due_date"],p["amount"],p["status"],p["paid_date"],p["receipt_no"],p["reference"]])
    st.download_button("Unduh laporan pembayaran CSV",payout.getvalue().encode("utf-8-sig"),"laporan_pembayaran.csv","text/csv")
    capout=io.StringIO(); cw=csv.writer(capout)
    cw.writerow(["Kontrak","Tanggal","Jenis transaksi","Nominal","Referensi","Catatan"])
    for t in con.execute("SELECT ct.*,c.code FROM capital_transactions ct JOIN contracts c ON c.id=ct.contract_id ORDER BY txn_date"):
        cw.writerow([t["code"],t["txn_date"],t["txn_type"],t["amount"],t["reference"],t["note"]])
    st.download_button("Unduh mutasi modal CSV",capout.getvalue().encode("utf-8-sig"),"mutasi_modal.csv","text/csv")

elif page == "Keamanan":
    st.subheader("Ganti password administrator")
    with st.form("change_password"):
        old=st.text_input("Password saat ini",type="password")
        new=st.text_input("Password baru (minimal 12 karakter)",type="password")
        confirm=st.text_input("Ulangi password",type="password")
        ok=st.form_submit_button("Ubah password")
    if ok:
        u=con.execute("SELECT * FROM users WHERE username='admin'").fetchone()
        if not secrets.compare_digest(hash_pw(old,u["salt"]),u["password_hash"]): st.error("Password saat ini salah.")
        elif len(new)<12: st.error("Password minimal 12 karakter.")
        elif new!=confirm: st.error("Konfirmasi tidak sama.")
        else:
            salt=secrets.token_hex(16)
            con.execute("UPDATE users SET salt=?,password_hash=? WHERE username='admin'",(salt,hash_pw(new,salt)))
            con.commit(); st.success("Password berhasil diubah.")
    st.warning("V3 menyimpan data dalam SQLite lokal tanpa enkripsi database. Untuk penggunaan nyata: gunakan hosting privat dengan HTTPS, database persisten, backup terenkripsi, kontrol akses, audit log, dan uji pemulihan data. Jangan unggah data identitas asli ke repositori publik.")

st.divider()
st.caption("V4 • Modul administrasi dan pencatatan. Bukan platform berizin penghimpunan dana dan bukan penilaian legalitas investasi.")
