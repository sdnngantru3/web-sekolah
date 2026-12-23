import re
import json
import requests
from Crypto.Cipher import AES
from mcp.server.fastmcp import FastMCP

# ==========================================
# 1. KONFIGURASI INFINITYFREE (SEKOLAH)
# ==========================================
INFINITYFREE_URL = "https://raporsd.page.gd/xiaozhi_api.php"
INFINITYFREE_API_KEY = "SDN3NGANTRU2026"

# ==========================================
# 2. KONFIGURASI SUPABASE
# ==========================================
SUPABASE_URL = "https://ebxtrlurcigfbitdxghn.supabase.co"
SUPABASE_ANON_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImVieHRybHVyY2lnZmJpdGR4Z2huIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTExMDU0MjIsImV4cCI6MjEwNjY4MTQyMn0.M10w3Zek3MmmyTrN-4aW9zFS80fmuj8WFMxq2uJo-SU"

# Inisialisasi Server MCP
mcp = FastMCP("Asisten-SDN3-Ngantru")


def _supabase_headers(prefer_return: bool = False) -> dict:
    headers = {
        "apikey": SUPABASE_ANON_KEY,
        "Authorization": f"Bearer {SUPABASE_ANON_KEY}",
        "Content-Type": "application/json",
    }
    if prefer_return:
        headers["Prefer"] = "return=representation"
    return headers


def _pecahkan_cookie_infinityfree(html: str) -> str:
    """Mendekripsi proteksi JS slowAES.decrypt milik InfinityFree menjadi nilai cookie __test."""
    a_match = re.search(r'a=toNumbers\("([0-9a-fA-F]{32})"\)', html)
    b_match = re.search(r'b=toNumbers\("([0-9a-fA-F]{32})"\)', html)
    c_match = re.search(r'c=toNumbers\("([0-9a-fA-F]{32})"\)', html)

    if not (a_match and b_match and c_match):
        return ""

    key = bytes.fromhex(a_match.group(1))
    iv = bytes.fromhex(b_match.group(1))
    cipher_text = bytes.fromhex(c_match.group(1))

    cipher = AES.new(key, AES.MODE_CBC, iv)
    plain = cipher.decrypt(cipher_text)
    return plain.hex().lower()


def _verifikasi_rfid_bendahara(kelas: str, jenis: str, rfid_scan: str) -> dict:
    """Memeriksa apakah RFID yang di-scan adalah pemegang kas/tabungan resmi untuk kelas tersebut."""
    url = f"{SUPABASE_URL.rstrip('/')}/rest/v1/bendahara_kelas"
    params = (
        f"select=*&kelas=eq.{kelas}&jenis=eq.{jenis}"
        f"&rfid_bendahara=eq.{rfid_scan.strip()}"
    )
    res = requests.get(f"{url}?{params}", headers=_supabase_headers(), timeout=10)
    if res.status_code != 200:
        return {"valid": False, "pesan": f"Gagal verifikasi ke Supabase: {res.text}"}

    data = res.json()
    if not data:
        return {
            "valid": False,
            "pesan": f"AKSES DITOLAK: Kartu RFID '{rfid_scan}' bukan bendahara resmi untuk {jenis} {kelas}."
        }

    return {"valid": True, "bendahara": data[0]}


# ==========================================
# TOOL 1: CEK ABSEN (INFINITYFREE)
# ==========================================
@mcp.tool()
def cek_absen_sekolah(tanggal: str = "", nama_siswa: str = "") -> str:
    """
    Mengambil data presensi siswa SD Negeri 3 Ngantru dari server InfinityFree.
    - tanggal: format YYYY-MM-DD (kosongkan untuk hari ini).
    - nama_siswa: opsional, isi jika ingin mencari kehadiran siswa tertentu.
    """
    session = requests.Session()
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    params = {"key": INFINITYFREE_API_KEY}
    if tanggal:
        params["tanggal"] = tanggal
    if nama_siswa:
        params["nama"] = nama_siswa

    try:
        res = session.get(INFINITYFREE_URL, params=params, headers=headers, timeout=10)

        if "slowAES.decrypt" in res.text:
            cookie_val = _pecahkan_cookie_infinityfree(res.text)
            if not cookie_val:
                return json.dumps({"status": "error", "pesan": "Gagal memecahkan cookie InfinityFree."})
            session.cookies.set("__test", cookie_val, domain="raporsd.page.gd")
            params["i"] = "1"
            res = session.get(INFINITYFREE_URL, params=params, headers=headers, timeout=10)

        return res.text
    except Exception as e:
        return json.dumps({"status": "error", "pesan": f"Gagal akses InfinityFree: {str(e)}"})


# ==========================================
# TOOL 2: CEK DATA UMUM SUPABASE
# ==========================================
@mcp.tool()
def cek_data_supabase(nama_tabel: str, filter_query: str = "", batas: int = 10) -> str:
    """
    Mengambil data dari database Supabase melalui REST API.
    - nama_tabel: nama tabel di Supabase (contoh: 'bendahara_kelas', 'transaksi_keuangan').
    - filter_query: filter opsional format PostgREST (contoh: 'kelas=eq.Kelas 5').
    - batas: jumlah maksimal baris yang diambil (default 10).
    """
    if "PROJECT_ID_ANDA" in SUPABASE_URL:
        return json.dumps({"status": "error", "pesan": "SUPABASE_URL belum dikonfigurasi."})

    url = f"{SUPABASE_URL.rstrip('/')}/rest/v1/{nama_tabel}"
    query_params = f"select=*&limit={batas}"
    if filter_query:
        query_params += f"&{filter_query}"

    try:
        res = requests.get(f"{url}?{query_params}", headers=_supabase_headers(), timeout=10)
        if res.status_code == 200:
            return res.text
        return json.dumps({"status": "error", "http_code": res.status_code, "pesan": res.text})
    except Exception as e:
        return json.dumps({"status": "error", "pesan": f"Gagal akses Supabase: {str(e)}"})


# ==========================================
# TOOL 3: CEK SALDO KAS / TABUNGAN PER KELAS
# ==========================================
@mcp.tool()
def cek_saldo_kas_atau_tabungan(kelas: str, jenis: str = "kas", nama_siswa: str = "") -> str:
    """
    Menghitung total saldo uang kas atau tabungan untuk kelas tertentu (Kelas 1 s.d. Kelas 6).
    - kelas: contoh 'Kelas 1', 'Kelas 2', ..., 'Kelas 6'.
    - jenis: 'kas' atau 'tabungan'.
    - nama_siswa: opsional, isi jika ingin cek saldo tabungan siswa tertentu.
    """
    if "PROJECT_ID_ANDA" in SUPABASE_URL:
        return json.dumps({"status": "error", "pesan": "SUPABASE_URL belum dikonfigurasi."})

    url = f"{SUPABASE_URL.rstrip('/')}/rest/v1/transaksi_keuangan"
    query_params = f"select=tipe,nominal,nama_siswa,keterangan,created_at&kelas=eq.{kelas}&jenis=eq.{jenis}"
    if nama_siswa:
        query_params += f"&nama_siswa=ilike.*{nama_siswa}*"

    try:
        res = requests.get(f"{url}?{query_params}", headers=_supabase_headers(), timeout=10)
        if res.status_code != 200:
            return json.dumps({"status": "error", "pesan": res.text})

        rows = res.json()
        total_masuk = sum(r["nominal"] for r in rows if r["tipe"] == "masuk")
        total_keluar = sum(r["nominal"] for r in rows if r["tipe"] == "keluar")
        saldo = total_masuk - total_keluar

        return json.dumps({
            "kelas": kelas,
            "jenis": jenis,
            "filter_siswa": nama_siswa or "Semua",
            "total_masuk": total_masuk,
            "total_keluar": total_keluar,
            "saldo_akhir": saldo,
            "jumlah_transaksi": len(rows)
        })
    except Exception as e:
        return json.dumps({"status": "error", "pesan": f"Gagal menghitung saldo: {str(e)}"})


# ==========================================
# TOOL 4: UBAH NOMINAL (WAJIB SCAN RFID BENDAHARA)
# ==========================================
@mcp.tool()
def catat_transaksi_keuangan(
    kelas: str,
    jenis: str,
    tipe: str,
    nominal: int,
    rfid_bendahara_scan: str,
    nama_siswa: str = "Kas Umum",
    nisn_atau_rfid_siswa: str = "",
    keterangan: str = ""
) -> str:
    """
    Mencatat pemasukan/pengeluaran uang kas atau tabungan untuk Kelas 1-6.
    WAJIB menyertakan nomor RFID hasil scan milik bendahara/pemegang kas kelas tersebut.
    - kelas: contoh 'Kelas 1' s.d. 'Kelas 6'.
    - jenis: 'kas' atau 'tabungan'.
    - tipe: 'masuk' (setor/tambah) atau 'keluar' (tarik/kurangi).
    - nominal: angka bulat lebih dari 0 (misal: 5000).
    - rfid_bendahara_scan: nomor RFID yang di-scan oleh bendahara/pemegang kas untuk otorisasi.
    - nama_siswa: nama siswa (atau 'Kas Umum' untuk pengeluaran kelas).
    - nisn_atau_rfid_siswa: opsional, nomor RFID/NISN siswa terkait.
    - keterangan: opsional, catatan transaksi.
    """
    if "PROJECT_ID_ANDA" in SUPABASE_URL:
        return json.dumps({"status": "error", "pesan": "SUPABASE_URL belum dikonfigurasi."})

    jenis = jenis.lower().strip()
    tipe = tipe.lower().strip()
    if jenis not in ("kas", "tabungan"):
        return json.dumps({"status": "error", "pesan": "Parameter 'jenis' harus 'kas' atau 'tabungan'."})
    if tipe not in ("masuk", "keluar"):
        return json.dumps({"status": "error", "pesan": "Parameter 'tipe' harus 'masuk' atau 'keluar'."})
    if nominal <= 0:
        return json.dumps({"status": "error", "pesan": "Nominal harus lebih besar dari 0."})
    if not rfid_bendahara_scan.strip():
        return json.dumps({"status": "error", "pesan": "Otorisasi gagal: wajib scan kartu RFID bendahara."})

    try:
        # 1. Validasi RFID bendahara ke tabel bendahara_kelas
        cek = _verifikasi_rfid_bendahara(kelas, jenis, rfid_bendahara_scan)
        if not cek["valid"]:
            return json.dumps({"status": "ditolak", "pesan": cek["pesan"]})

        nama_bendahara = cek["bendahara"]["nama_bendahara"]

        # 2. Jika valid, simpan transaksi ke Supabase
        url = f"{SUPABASE_URL.rstrip('/')}/rest/v1/transaksi_keuangan"
        payload = {
            "kelas": kelas,
            "jenis": jenis,
            "nisn_atau_rfid_siswa": nisn_atau_rfid_siswa,
            "nama_siswa": nama_siswa,
            "tipe": tipe,
            "nominal": nominal,
            "keterangan": keterangan or f"Transaksi {jenis} {tipe}",
            "diproses_oleh": nama_bendahara,
            "rfid_pemroses": rfid_bendahara_scan.strip(),
        }

        res = requests.post(url, headers=_supabase_headers(prefer_return=True), json=payload, timeout=10)
        if res.status_code in (200, 201):
            return json.dumps({
                "status": "sukses",
                "pesan": f"Transaksi berhasil dicatat oleh bendahara {nama_bendahara}.",
                "data": res.json()
            })
        return json.dumps({"status": "error", "http_code": res.status_code, "pesan": res.text})

    except Exception as e:
        return json.dumps({"status": "error", "pesan": f"Gagal mencatat transaksi: {str(e)}"})


if __name__ == "__main__":
    mcp.run(transport="stdio")