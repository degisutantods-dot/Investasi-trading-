import streamlit as st
import sqlite3
import pandas as pd
import calendar
from datetime import date
from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet

# =========================
# KONFIGURASI
# =========================

st.set_page_config(
    page_title="Manajemen Investasi",
    page_icon="💰",
    layout="wide"
)

DB = "investasi.db"
BAGI_HASIL = 0.005

# =========================
# DATABASE
# =========================

def koneksi():
    return sqlite3.connect(DB)

def inisialisasi():
    conn = koneksi()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS investor (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nama TEXT NOT NULL,
            nominal REAL NOT NULL,
            tanggal_mulai TEXT NOT NULL,
            status TEXT DEFAULT 'Aktif'
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS pembayaran (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            investor_id INTEGER,
            bulan INTEGER,
            tanggal_bayar TEXT,
            jumlah REAL,
            UNIQUE(investor_id, bulan)
        )
    """)

    conn.commit()
    conn.close()

inisialisasi()

# =========================
# FUNGSI
# =========================

def ambil_investor():
    conn = koneksi()
    df = pd.read_sql_query(
        "SELECT * FROM investor ORDER BY id DESC",
        conn
    )
    conn.close()
    return df

def tambah_investor(nama, nominal, tanggal):
    conn = koneksi()
    conn.execute("""
        INSERT INTO investor
        (nama, nominal, tanggal_mulai)
        VALUES (?, ?, ?)
    """, (nama, nominal, str(tanggal)))
    conn.commit()
    conn.close()

def pembayaran_sudah(id_investor, bulan):
    conn = koneksi()
    hasil = conn.execute("""
        SELECT id FROM pembayaran
        WHERE investor_id=? AND bulan=?
    """, (id_investor, bulan)).fetchone()
    conn.close()
    return hasil is not None

def catat_pembayaran(id_investor, bulan, jumlah):
    conn = koneksi()
    conn.execute("""
        INSERT INTO pembayaran
        (investor_id, bulan, tanggal_bayar, jumlah)
        VALUES (?, ?, ?, ?)
    """, (id_investor, bulan, str(date.today()), jumlah))
    conn.commit()
    conn.close()

def tambah_bulan(tanggal, bulan):
    total = tanggal.month - 1 + bulan
    tahun = tanggal.year + total // 12
    bulan_baru = total % 12 + 1

    hari = min(
        tanggal.day,
        calendar.monthrange(tahun, bulan_baru)[1]
    )

    return date(tahun, bulan_baru, hari)

# =========================
# HEADER
# =========================

st.title("💰 MANAJEMEN DANA INVESTASI")
st.caption("Sistem Administrasi Investor dan Pembayaran Bagi Hasil")
st.divider()

investor = ambil_investor()

total_investasi = investor["nominal"].sum() if not investor.empty else 0
jumlah_investor = len(investor)

conn = koneksi()
total_dibayar = conn.execute(
    "SELECT COALESCE(SUM(jumlah),0) FROM pembayaran"
).fetchone()[0]
conn.close()

# =========================
# DASHBOARD
# =========================

c1, c2, c3 = st.columns(3)

c1.metric(
    "Total Dana Investasi",
    f"Rp {total_investasi:,.0f}"
)

c2.metric(
    "Jumlah Investor",
    jumlah_investor
)

c3.metric(
    "Total Bagi Hasil Dibayar",
    f"Rp {total_dibayar:,.0f}"
)

st.divider()

# =========================
# MENU
# =========================

menu = st.sidebar.radio(
    "MENU UTAMA",
    [
        "Dashboard",
        "Tambah Investor",
        "Data Investor",
        "Pembayaran Bagi Hasil",
        "Laporan"
    ]
)

# =========================
# DASHBOARD
# =========================

if menu == "Dashboard":

    st.subheader("Ringkasan Investasi")

    if not investor.empty:
        st.dataframe(
            investor,
            use_container_width=True,
            hide_index=True
        )
    else:
        st.info("Belum ada data investor.")

    st.info(
        "Bagi hasil ditetapkan sebesar 0,5% per bulan "
        "dari nilai investasi awal."
    )

# =========================
# TAMBAH INVESTOR
# =========================

elif menu == "Tambah Investor":

    st.subheader("Registrasi Investor Baru")

    with st.form("form_investor"):

        nama = st.text_input("Nama Investor")

        nominal = st.number_input(
            "Nominal Investasi (Rp)",
            min_value=100000,
            step=100000
        )

        tanggal = st.date_input(
            "Tanggal Mulai Investasi",
            value=date.today()
        )

        st.write("Bagi hasil: 0,5% per bulan")
        st.write(f"Estimasi bulanan: Rp {nominal * BAGI_HASIL:,.0f}")
        st.write("Masa kontrak: 12 bulan")

        setuju = st.checkbox(
            "Data telah diperiksa dan sesuai kontrak."
        )

        submit = st.form_submit_button(
            "SIMPAN INVESTOR",
            use_container_width=True
        )

        if submit:
            if not nama.strip():
                st.error("Nama investor harus diisi.")
            elif not setuju:
                st.warning("Mohon konfirmasi data terlebih dahulu.")
            else:
                tambah_investor(nama, nominal, tanggal)
                st.success("Investor berhasil ditambahkan.")
                st.rerun()

# =========================
# DATA INVESTOR
# =========================

elif menu == "Data Investor":

    st.subheader("Daftar Investor")

    if not investor.empty:

        for _, row in investor.iterrows():

            with st.expander(
                f"{row['nama']} - Rp {row['nominal']:,.0f}"
            ):

                st.write(f"ID Investor: {row['id']}")
                st.write(f"Nominal: Rp {row['nominal']:,.0f}")
                st.write(f"Mulai: {row['tanggal_mulai']}")

                hasil = row["nominal"] * BAGI_HASIL

                st.write(
                    f"Bagi hasil bulanan: Rp {hasil:,.0f}"
                )

                st.write(
                    f"Estimasi bagi hasil 12 bulan: "
                    f"Rp {hasil * 12:,.0f}"
                )

                st.write("Status:", row["status"])

    else:
        st.info("Belum ada investor.")

# =========================
# PEMBAYARAN
# =========================

elif menu == "Pembayaran Bagi Hasil":

    st.subheader("Pencatatan Pembayaran")

    if not investor.empty:

        pilihan = {
            f"{row['nama']} (ID {row['id']})": row["id"]
            for _, row in investor.iterrows()
            if row["status"] == "Aktif"
        }

        if pilihan:

            nama_pilihan = st.selectbox(
                "Pilih Investor",
                list(pilihan.keys())
            )

            id_pilihan = pilihan[nama_pilihan]

            data = investor[
                investor["id"] == id_pilihan
            ].iloc[0]

            jumlah_bagi_hasil = data["nominal"] * BAGI_HASIL

            st.metric(
                "Bagi Hasil Per Bulan",
                f"Rp {jumlah_bagi_hasil:,.0f}"
            )

            bulan = st.selectbox(
                "Periode Pembayaran",
                list(range(1, 13)),
                format_func=lambda x: f"Bulan ke-{x}"
            )

            tanggal_mulai = date.fromisoformat(
                data["tanggal_mulai"]
            )

            tanggal_jatuh_tempo = tambah_bulan(
                tanggal_mulai, bulan
            )

            st.write(
                f"Tanggal jadwal: {tanggal_jatuh_tempo}"
            )

            if pembayaran_sudah(id_pilihan, bulan):

                st.success("Pembayaran periode ini sudah tercatat.")

            else:

                if st.button(
                    "KONFIRMASI PEMBAYARAN",
                    use_container_width=True
                ):

                    catat_pembayaran(
                        id_pilihan,
                        bulan,
                        jumlah_bagi_hasil
                    )

                    st.success("Pembayaran berhasil dicatat.")
                    st.rerun()

        else:
            st.info("Tidak ada investor aktif.")

    else:
        st.info("Belum ada data investor.")

# =========================
# LAPORAN
# =========================

elif menu == "Laporan":

    st.subheader("Laporan Investasi")

    if not investor.empty:

        laporan = investor.copy()

        laporan["Bagi Hasil Bulanan"] = (
            laporan["nominal"] * BAGI_HASIL
        )

        laporan["Estimasi Bagi Hasil 12 Bulan"] = (
            laporan["Bagi Hasil Bulanan"] * 12
        )

        st.dataframe(
            laporan,
            use_container_width=True,
            hide_index=True
        )

        st.divider()

        st.subheader("Cetak Laporan PDF")

        if st.button("BUAT LAPORAN PDF"):

            buffer = BytesIO()

            pdf = SimpleDocTemplate(
                buffer,
                pagesize=A4
            )

            styles = getSampleStyleSheet()

            isi = []

            isi.append(
                Paragraph(
                    "LAPORAN DANA INVESTASI",
                    styles["Title"]
                )
            )

            isi.append(Spacer(1, 20))

            isi.append(
                Paragraph(
                    f"Tanggal laporan: {date.today()}",
                    styles["Normal"]
                )
            )

            isi.append(Spacer(1, 20))

            tabel = [[
                "Investor",
                "Investasi (Rp)",
                "Bagi Hasil/Bulan"
            ]]

            for _, row in laporan.iterrows():

                tabel.append([
                    row["nama"],
                    f"{row['nominal']:,.0f}",
                    f"{row['Bagi Hasil Bulanan']:,.0f}"
                ])

            tabel.append([
                "TOTAL",
                f"{total_investasi:,.0f}",
                ""
            ])

            table = Table(tabel)

            table.setStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.darkblue),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("PADDING", (0, 0), (-1, -1), 7)
            ])

            isi.append(table)

            pdf.build(isi)

            buffer.seek(0)

            st.download_button(
                "DOWNLOAD LAPORAN PDF",
                data=buffer,
                file_name="laporan_investasi.pdf",
                mime="application/pdf"
            )

        csv = laporan.to_csv(index=False).encode("utf-8-sig")

        st.download_button(
            "DOWNLOAD LAPORAN EXCEL/CSV",
            data=csv,
            file_name="laporan_investasi.csv",
            mime="text/csv"
        )

    else:
        st.info("Belum ada data untuk dilaporkan.")

st.sidebar.divider()
st.sidebar.caption("Manajemen Investasi V3")
st.sidebar.caption("Administrasi Internal")
