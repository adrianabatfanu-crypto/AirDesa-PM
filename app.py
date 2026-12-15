import streamlit as st
import pandas as pd
import json
import io
import csv
import plotly.graph_objects as go
import streamlit.components.v1 as components

from pathlib import Path
from datetime import date, timedelta
from engine import validate, schedule, pert

# Untuk Word & PDF export
from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors


# =========================================================
# 1. KONFIGURASI HALAMAN
# =========================================================

st.set_page_config(
    page_title="AirDesa PM",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)


# =========================================================
# 2. TEMA WARNA
# =========================================================

st.markdown("""
<style>

.stApp {
    background: linear-gradient(135deg, #F1F5F9, #E8EEF7);
    color: #1E293B;
}

[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #14243A, #1D3557);
}

[data-testid="stSidebar"] * {
    color: white !important;
}

[data-testid="stSidebar"] h1,
[data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3 {
    color: #F4B942 !important;
}

.block-container {
    padding-top: 1.5rem;
    padding-bottom: 2rem;
}

h1 {
    color: #14243A !important;
    font-weight: 800 !important;
}

h2 {
    color: #1D3557 !important;
    font-weight: 700 !important;
}

h3 {
    color: #2563EB !important;
    font-weight: 700 !important;
}

[data-testid="stMetric"] {
    background: linear-gradient(135deg, #FFFFFF, #DCEAF7);
    padding: 18px;
    border-radius: 15px;
    border: 1px solid #D3E0F0;
    box-shadow: 0 4px 12px rgba(20,36,58,0.08);
}

[data-testid="stMetricLabel"] {
    color: #475569 !important;
    font-weight: 600;
}

[data-testid="stMetricValue"] {
    color: #2563EB !important;
    font-weight: 800;
}

.stButton > button {
    background: linear-gradient(135deg, #2563EB, #1D4ED8);
    color: white;
    border: none;
    border-radius: 10px;
    padding: 10px 18px;
    font-weight: bold;
    transition: 0.2s;
}

.stButton > button:hover {
    background: #14243A;
    color: #F4B942;
    border: 1px solid #F4B942;
}

[data-testid="stDownloadButton"] button {
    background: #0F766E;
    color: white;
    border-radius: 10px;
    font-weight: bold;
}

[data-testid="stDownloadButton"] button:hover {
    background: #115E59;
    color: white;
}

[data-testid="stForm"] {
    background: #FFFFFF;
    border: 1px solid #DCE5F1;
    border-radius: 15px;
    padding: 20px;
}

[data-testid="stDataFrame"] {
    border: 1px solid #D5E1EF;
    border-radius: 12px;
    overflow: hidden;
}

[data-testid="stAlert"] {
    border-radius: 12px;
}

[data-testid="stExpander"] {
    background: #FFFFFF;
    border: 1px solid #DCE5F1;
    border-radius: 12px;
}

hr {
    border-color: #CBD5E1;
}

footer {
    visibility: hidden;
}

</style>
""", unsafe_allow_html=True)


# =========================================================
# 3. KONFIGURASI DATA & PENYIMPANAN
# =========================================================

ROOT = Path(__file__).parent
SAVE_DIR = ROOT / "data" / "projects"
SAVE_DIR.mkdir(parents=True, exist_ok=True)

COLS = [
    "id",
    "nama",
    "predecessor",
    "durasi_cpm",
    "a",
    "m",
    "b"
]


# =========================================================
# 4. MEMUAT DATA AKTIVITAS
# =========================================================

def sample_rows():
    file_path = ROOT / "data" / "aktivitas.csv"
    if not file_path.exists():
        st.error("File data/aktivitas.csv tidak ditemukan.")
        st.stop()
    with open(file_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    clean, pred, succ, order = validate(rows)
    return clean


# =========================================================
# 5. UTILITAS & EKSPOR FILE (EXCEL, WORD, PDF)
# =========================================================

def csv_bytes(df):
    return df.to_csv(index=False).encode("utf-8-sig")


def critical_ids(result):
    return {
        str(row["id"])
        for row in result["table"]
        if float(row.get("slack", 0)) <= 1e-8
    }


def save_project_to_disk(project_data, activity_rows):
    proj_id = project_data.get("id", "AIR-001").strip() or "AIR-001"
    payload = {
        "project": project_data,
        "activities": activity_rows,
        "saved_at": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M")
    }
    file_path = SAVE_DIR / f"{proj_id}.json"
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=4, ensure_ascii=False)
    # Sinkronisasi ke aktivitas.csv utama
    pd.DataFrame(activity_rows).to_csv(ROOT / "data" / "aktivitas.csv", index=False, encoding="utf-8-sig")


def export_excel_bytes(project_data, cpm_res, pert_res):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        info_df = pd.DataFrame([
            {"Parameter": "ID Proyek", "Nilai": project_data["id"]},
            {"Parameter": "Nama Proyek", "Nilai": project_data["nama"]},
            {"Parameter": "Lokasi", "Nilai": project_data.get("lokasi", "-")},
            {"Parameter": "Tanggal Mulai", "Nilai": project_data["mulai"]},
            {"Parameter": "Durasi CPM", "Nilai": f"{cpm_res['duration']:.2f} {project_data['satuan']}"},
            {"Parameter": "Durasi Harapan PERT", "Nilai": f"{pert_res['schedule']['duration']:.2f} {project_data['satuan']}"},
            {"Parameter": "Target Penyelesaian", "Nilai": f"{project_data['target']} {project_data['satuan']}"},
        ])
        info_df.to_excel(writer, sheet_name="Ringkasan_Proyek", index=False)
        pd.DataFrame(cpm_res["table"]).to_excel(writer, sheet_name="Analisis_CPM", index=False)
        pd.DataFrame(pert_res["activity"]).to_excel(writer, sheet_name="Aktivitas_PERT", index=False)
        pd.DataFrame(pert_res["schedule"]["table"]).to_excel(writer, sheet_name="Jadwal_PERT", index=False)
        if pert_res.get("path_stats"):
            pd.DataFrame(pert_res["path_stats"]).to_excel(writer, sheet_name="Statistik_Jalur_PERT", index=False)
    return buf.getvalue()


def export_word_bytes(project_data, cpm_res, pert_res):
    doc = Document()
    doc.add_heading(f"Laporan Jadwal Proyek: {project_data['nama']}", level=1)
    doc.add_paragraph(
        f"ID Proyek: {project_data['id']} | Lokasi: {project_data.get('lokasi', '-')} | "
        f"Mulai: {project_data['mulai']} | Target: {project_data['target']} {project_data['satuan']}"
    )
    doc.add_paragraph(project_data.get("deskripsi", ""))

    doc.add_heading("1. Ringkasan Hasil CPM & PERT", level=2)
    doc.add_paragraph(f"• Durasi Total CPM: {cpm_res['duration']:.2f} {project_data['satuan']}")
    doc.add_paragraph(f"• Durasi Harapan PERT: {pert_res['schedule']['duration']:.2f} {project_data['satuan']}")
    jalur_str = "; ".join([" → ".join(str(x) for x in path) for path in cpm_res["paths"]])
    doc.add_paragraph(f"• Jalur Kritis CPM: {jalur_str}")

    doc.add_heading("2. Tabel Jadwal CPM", level=2)
    cpm_df = pd.DataFrame(cpm_res["table"])
    tbl = doc.add_table(rows=1, cols=len(cpm_df.columns))
    tbl.style = "Table Grid"
    for idx, col_name in enumerate(cpm_df.columns):
        tbl.rows[0].cells[idx].text = str(col_name)
    for _, row in cpm_df.iterrows():
        cells = tbl.add_row().cells
        for idx, val in enumerate(row):
            cells[idx].text = f"{val:.2f}" if isinstance(val, float) else str(val)

    doc.add_heading("3. Tabel Perhitungan PERT", level=2)
    pert_df = pd.DataFrame(pert_res["activity"])
    tbl2 = doc.add_table(rows=1, cols=len(pert_df.columns))
    tbl2.style = "Table Grid"
    for idx, col_name in enumerate(pert_df.columns):
        tbl2.rows[0].cells[idx].text = str(col_name)
    for _, row in pert_df.iterrows():
        cells = tbl2.add_row().cells
        for idx, val in enumerate(row):
            cells[idx].text = f"{val:.4f}" if isinstance(val, float) else str(val)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_pdf_bytes(project_data, cpm_res, pert_res):
    buf = io.BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph(f"Laporan Proyek: {project_data['nama']}", styles["Title"]))
    elements.append(Paragraph(
        f"ID: {project_data['id']} | Mulai: {project_data['mulai']} | "
        f"Durasi CPM: {cpm_res['duration']:.2f} {project_data['satuan']} | "
        f"Durasi PERT: {pert_res['schedule']['duration']:.2f} {project_data['satuan']}",
        styles["Normal"]
    ))
    elements.append(Spacer(1, 12))

    elements.append(Paragraph("Tabel Jadwal CPM", styles["Heading2"]))
    cpm_df = pd.DataFrame(cpm_res["table"])[["id", "nama", "durasi", "ES", "EF", "LS", "LF", "slack"]]
    data_table = [list(cpm_df.columns)] + [
        [f"{v:.2f}" if isinstance(v, float) else str(v) for v in row]
        for row in cpm_df.values
    ]
    t = Table(data_table, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#14243A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
    ]))
    elements.append(t)

    pdf.build(elements)
    return buf.getvalue()


def gantt(result, title, satuan="hari"):
    df = pd.DataFrame(result["table"])
    if df.empty:
        return None
    fig = go.Figure()
    for _, row in df.iterrows():
        critical_row = float(row["slack"]) <= 1e-8
        color = "#F4B942" if critical_row else "#2563EB"
        fig.add_trace(
            go.Bar(
                x=[row["durasi"]],
                y=[row["nama"]],
                base=[row["ES"]],
                orientation="h",
                marker_color=color,
                text=f'{row["id"]} | {row["durasi"]}',
                textposition="inside",
                hovertemplate=(
                    "<b>%{y}</b><br>"
                    "Mulai: %{base}<br>"
                    "Durasi: %{x}<br>"
                    "<extra></extra>"
                )
            )
        )
    fig.update_layout(
        title=title,
        height=max(400, len(df) * 42),
        xaxis_title=f"Waktu ({satuan})",
        yaxis_title="Aktivitas",
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        font=dict(color="#14243A"),
        showlegend=False,
        bargap=0.35
    )
    fig.update_xaxes(showgrid=True, gridcolor="#DCE5F1")
    fig.update_yaxes(autorange="reversed")
    return fig


def gantt_compare(ref, sim, title, satuan="hari", delayed_id=None):
    """Gantt perbandingan: batang abu-abu = jadwal awal, batang berwarna = setelah simulasi."""
    if not ref["table"] or not sim["table"]:
        return None
    sim_by_id = {str(r["id"]): r for r in sim["table"]}

    labels, d_awal, s_awal, d_sim, s_sim, warna = [], [], [], [], [], []
    for r in ref["table"]:
        rid = str(r["id"])
        s = sim_by_id.get(rid, r)
        labels.append(f'{rid} · {r["nama"]}')
        d_awal.append(float(r["durasi"]))
        s_awal.append(float(r["ES"]))
        d_sim.append(float(s["durasi"]))
        s_sim.append(float(s["ES"]))
        if delayed_id is not None and rid == str(delayed_id):
            warna.append("#EF4444")
        elif float(s["slack"]) <= 1e-8:
            warna.append("#F4B942")
        else:
            warna.append("#2563EB")

    fig = go.Figure()
    fig.add_trace(go.Bar(
        name="Jadwal awal", x=d_awal, y=labels, base=s_awal, orientation="h",
        marker_color="#CBD5E1", text=[f"{v:g}" for v in d_awal], textposition="inside",
        hovertemplate="<b>%{y}</b><br>Mulai: %{base}<br>Durasi: %{x}<extra>Jadwal awal</extra>",
    ))
    fig.add_trace(go.Bar(
        name="Setelah simulasi", x=d_sim, y=labels, base=s_sim, orientation="h",
        marker_color=warna, text=[f"{v:g}" for v in d_sim], textposition="inside",
        showlegend=False,
        hovertemplate="<b>%{y}</b><br>Mulai: %{base}<br>Durasi: %{x}<extra>Setelah simulasi</extra>",
    ))

    # keterangan warna (legenda manual)
    for nama, warna_l in [
        ("Terlambat (disimulasikan)", "#EF4444"),
        ("Kritis setelah simulasi", "#F4B942"),
        ("Nonkritis setelah simulasi", "#2563EB"),
    ]:
        fig.add_trace(go.Scatter(
            x=[None], y=[None], mode="markers", name=nama,
            marker=dict(size=11, symbol="square", color=warna_l),
        ))

    d0, d1 = float(ref["duration"]), float(sim["duration"])
    if abs(d1 - d0) > 1e-8:
        fig.add_vline(x=d0, line_dash="dash", line_color="#64748B",
                      annotation_text=f"Selesai awal: {d0:g}", annotation_position="top left")
        fig.add_vline(x=d1, line_dash="dash", line_color="#EF4444",
                      annotation_text=f"Selesai simulasi: {d1:g}", annotation_position="top right")
    else:
        fig.add_vline(x=d0, line_dash="dash", line_color="#16A34A",
                      annotation_text=f"Selesai (tidak berubah): {d0:g}", annotation_position="top left")

    fig.update_layout(
        title=title,
        barmode="group", bargap=0.25, bargroupgap=0.05,
        height=max(480, len(labels) * 58 + 140),
        xaxis_title=f"Waktu ({satuan})",
        plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF",
        font=dict(color="#14243A"),
        legend=dict(orientation="h", yanchor="bottom", y=1.04, xanchor="left", x=0),
        margin=dict(t=110),
    )
    fig.update_xaxes(showgrid=True, gridcolor="#DCE5F1")
    fig.update_yaxes(autorange="reversed")
    return fig


def comparison(base, new):
    df1 = pd.DataFrame(base["table"])
    df2 = pd.DataFrame(new["table"])
    df = df1[
        ["id", "nama", "durasi", "ES", "EF", "slack"]
    ].merge(
        df2[
            ["id", "durasi", "ES", "EF", "slack"]
        ],
        on="id",
        suffixes=("_awal", "_simulasi")
    )
    df["perubahan_durasi"] = df["durasi_simulasi"] - df["durasi_awal"]
    df["perubahan_slack"] = df["slack_simulasi"] - df["slack_awal"]
    return df


# =========================================================
# 5b. DIAGRAM JARINGAN AON (LAYOUT OTOMATIS)
# =========================================================

def compute_layout(res, fallback_pred, x_gap=3.2, y_gap=2.4, anchor_path=None):
    """
    Hitung posisi node secara otomatis.
    - level  = jalur terpanjang dari awal
    - garis yang melompati >1 level diberi 'dummy node' agar tidak menembus node lain
    - urutan node per kolom dioptimalkan dengan metode barycenter (mengurangi garis bersilangan)
    """
    order_ids = [str(x) for x in res["order"]]
    idset = set(order_ids)
    pred_map = res.get("pred") or fallback_pred
    pred = {
        a: [str(q) for q in pred_map.get(a, []) if str(q) in idset]
        for a in order_ids
    }

    level = {}
    for a in order_ids:
        level[a] = max((level[q] for q in pred[a]), default=-1) + 1

    layers = {}
    for a in order_ids:
        layers.setdefault(level[a], []).append(a)
    max_level = max(layers) if layers else 0

    # rantai tiap garis (dengan dummy node untuk garis panjang)
    chains = []
    for a in order_ids:
        for q in pred[a]:
            chain = [q]
            for lv in range(level[q] + 1, level[a]):
                dummy = f"__{q}_{a}_{lv}"
                layers[lv].append(dummy)
                chain.append(dummy)
            chain.append(a)
            chains.append((q, a, chain))

    up, down = {}, {}
    for _, _, chain in chains:
        for u, v in zip(chain, chain[1:]):
            down.setdefault(u, []).append(v)
            up.setdefault(v, []).append(u)

    idx = {n: i for lv in layers.values() for i, n in enumerate(lv)}

    for _ in range(8):
        for lv in range(1, max_level + 1):
            layers[lv].sort(key=lambda n: (
                sum(idx[u] for u in up[n]) / len(up[n]) if n in up else idx[n]
            ))
            for i, n in enumerate(layers[lv]):
                idx[n] = i
        for lv in range(max_level - 1, -1, -1):
            layers[lv].sort(key=lambda n: (
                sum(idx[d] for d in down[n]) / len(down[n]) if n in down else idx[n]
            ))
            for i, n in enumerate(layers[lv]):
                idx[n] = i

    pos = {}
    for lv, ids in layers.items():
        ws = [0.5 if n.startswith("__") else 1.0 for n in ids]
        ycs, cur = [], 0.0
        for i, w in enumerate(ws):
            if i > 0:
                cur += (ws[i - 1] + w) / 2
            ycs.append(cur)
        total = ycs[-1] if ycs else 0.0
        for node, yc in zip(ids, ycs):
            pos[node] = (lv * x_gap, (total / 2 - yc) * y_gap)

    # luruskan jalur kritis utama pada satu baris (y = 0), urutan node tidak diubah
    if anchor_path:
        ap = [str(x) for x in anchor_path]
        anchors = set(ap)
        path_edges = set(zip(ap, ap[1:]))
        for q, a, chain in chains:
            if (q, a) in path_edges:
                anchors.update(chain)
        for lv, ids in layers.items():
            anc = [n for n in ids if n in anchors]
            if anc:
                shift = pos[anc[0]][1]
                for n in ids:
                    pos[n] = (pos[n][0], pos[n][1] - shift)

    return pos, chains


def render_aon(res, rows, fallback_pred, is_pert=False, title="Jaringan Proyek"):
    """Gambar diagram AON sebagai SVG berukuran tetap. Return (html, tinggi_px)."""
    import html as _html
    import textwrap

    main_path = res["paths"][0] if res.get("paths") else None
    pos, chains = compute_layout(res, fallback_pred, x_gap=1.0, y_gap=1.0, anchor_path=main_path)
    rows_by_id = {str(r["id"]): r for r in rows}
    table_by_id = {str(r["id"]): r for r in res["table"]}
    crit_ids = {a for a, r in table_by_id.items() if float(r.get("slack", 0)) <= 1e-8}

    crit_edges = set()
    for path in res["paths"]:
        path = [str(x) for x in path]
        for i in range(len(path) - 1):
            crit_edges.add((path[i], path[i + 1]))

    COL_W, ROW_H, R = 210, 175, 38
    LEFT, TOP = 80, 125

    xs = [v[0] for v in pos.values()] or [0]
    ys = [v[1] for v in pos.values()] or [0]
    min_y, max_y = min(ys), max(ys)

    def P(n):
        x, y = pos[n]
        return (LEFT + x * COL_W, TOP + (max_y - y) * ROW_H)

    width = int(LEFT * 2 + max(xs) * COL_W)
    height = int(TOP + (max_y - min_y) * ROW_H + R + 110)
    width = max(width, 900)

    fmt = (lambda v: f"{v:.1f}") if is_pert else (lambda v: f"{v:g}")
    esc = _html.escape
    out = []
    out.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Segoe UI, Arial, sans-serif">'
    )
    out.append(
        '<defs>'
        '<marker id="arrG" markerWidth="11" markerHeight="9" refX="10" refY="4.5" orient="auto" markerUnits="userSpaceOnUse">'
        '<path d="M0,0 L11,4.5 L0,9 z" fill="#94A3B8"/></marker>'
        '<marker id="arrR" markerWidth="14" markerHeight="11" refX="13" refY="5.5" orient="auto" markerUnits="userSpaceOnUse">'
        '<path d="M0,0 L14,5.5 L0,11 z" fill="#DC2626"/></marker>'
        '<linearGradient id="gCrit" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#FFE9E9"/><stop offset="1" stop-color="#F8B9B9"/></linearGradient>'
        '<linearGradient id="gNon" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#E3ECF6"/><stop offset="1" stop-color="#B4C9DF"/></linearGradient>'
        '<linearGradient id="bCrit" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#F47C7C"/><stop offset="1" stop-color="#E24B4B"/></linearGradient>'
        '<linearGradient id="bNon" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#9DBBD9"/><stop offset="1" stop-color="#6F96BE"/></linearGradient>'
        '<filter id="sh" x="-30%" y="-30%" width="160%" height="160%">'
        '<feDropShadow dx="0" dy="2" stdDeviation="2.5" flood-color="#14243A" flood-opacity="0.18"/></filter>'
        '</defs>'
    )
    out.append(f'<rect x="0" y="0" width="{width}" height="{height}" fill="#FFFFFF"/>')

    # --- Judul & legenda ---
    out.append(f'<text x="28" y="36" font-size="22" font-weight="500" fill="#14243A">{esc(title)}</text>')
    out.append('<text x="28" y="62" font-size="13" fill="#14243A">ES | EF  •  ID dan Durasi  •  LS | LF  •  Slack  |</text>')
    out.append('<circle cx="302" cy="57" r="7" fill="#DC2626"/>')
    out.append('<text x="315" y="62" font-size="13" fill="#14243A">merah = kritis</text>')
    out.append('<circle cx="422" cy="57" r="7" fill="#CBD5E1"/>')
    out.append('<text x="435" y="62" font-size="13" fill="#14243A">abu-abu = nonkritis</text>')

    # --- Garis: routing siku, tiap garis punya jalur sendiri di antara kolom ---
    import itertools
    GUT_PAD = 14
    gut_w = COL_W - 2 * R - 2 * GUT_PAD

    chain_segs = []
    segs = []
    for ci, (q, a, chain) in enumerate(chains):
        is_c = (q, a) in crit_edges
        lst = []
        for k in range(len(chain) - 1):
            u, v = chain[k], chain[k + 1]
            s = dict(ci=ci, k=k, u=u, v=v, yu=P(u)[1], yv=P(v)[1],
                     gut=int(round(pos[u][0])))
            lst.append(s)
            segs.append(s)
        chain_segs.append((is_c, chain, lst))

    by_gut = {}
    for s in segs:
        if abs(s["yu"] - s["yv"]) > 1:
            by_gut.setdefault(s["gut"], []).append(s)

    def cross_cost(order):
        c = 0
        for i in range(len(order)):
            for j in range(i + 1, len(order)):
                si, sj = order[i], order[j]
                lo, hi = min(si["yu"], si["yv"]), max(si["yu"], si["yv"])
                if lo + 1 < sj["yu"] < hi - 1:
                    c += 1
                lo2, hi2 = min(sj["yu"], sj["yv"]), max(sj["yu"], sj["yv"])
                if lo2 + 1 < si["yv"] < hi2 - 1:
                    c += 1
        return c

    lane_x = {}
    for g, lst in by_gut.items():
        if len(lst) <= 7:
            best = min(itertools.permutations(lst), key=cross_cost)
        else:
            best = sorted(lst, key=lambda s: s["yu"] + s["yv"])
        n = len(best)
        step = min(16.0, gut_w / (n + 1))
        gut_left = LEFT + g * COL_W + R + GUT_PAD
        start = gut_left + gut_w / 2 - step * (n - 1) / 2
        for i, s in enumerate(best):
            lane_x[(s["ci"], s["k"])] = start + i * step

    def seg_path(s, x_end):
        yu, yv = s["yu"], s["yv"]
        if abs(yu - yv) <= 1:
            return f" L{x_end:.1f},{yv:.1f}"
        xl = lane_x[(s["ci"], s["k"])]
        r = min(9.0, abs(yv - yu) / 2)
        dr = 1 if yv > yu else -1
        return (f" L{xl - r:.1f},{yu:.1f} Q{xl:.1f},{yu:.1f} {xl:.1f},{yu + dr * r:.1f}"
                f" L{xl:.1f},{yv - dr * r:.1f} Q{xl:.1f},{yv:.1f} {xl + r:.1f},{yv:.1f}"
                f" L{x_end:.1f},{yv:.1f}")

    for is_c, chain, lst in sorted(chain_segs, key=lambda c: c[0]):
        color = "#DC2626" if is_c else "#8FA3BF"
        width_l = 3.2 if is_c else 1.7
        marker = "arrR" if is_c else "arrG"
        x0, y0 = P(chain[0])
        d = f"M{x0 + R:.1f},{y0:.1f}"
        for k, s in enumerate(lst):
            last = k == len(lst) - 1
            vx, vy = P(s["v"])
            d += seg_path(s, vx - R - (3 if last else 0))
            if not last:
                d += f" L{vx + R:.1f},{vy:.1f}"
        out.append(
            f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width_l}" '
            f'stroke-linejoin="round" marker-end="url(#{marker})"/>'
        )

    # --- Node ---
    n_idx = 0
    for a in pos:
        if a.startswith("__"):
            continue
        n_idx += 1
        cx, cy = P(a)
        s = table_by_id.get(a, {})
        dur = float(s.get("durasi", 0))
        es, ef = float(s.get("ES", 0)), float(s.get("EF", 0))
        ls, lf = float(s.get("LS", 0)), float(s.get("LF", 0))
        slack = float(s.get("slack", 0))
        crit = a in crit_ids

        fill = "url(#gCrit)" if crit else "url(#gNon)"
        stroke = "#DC2626" if crit else "#6C93BC"
        band = "url(#bCrit)" if crit else "url(#bNon)"
        name = str(rows_by_id.get(a, {}).get("nama", a))

        out.append(f'<clipPath id="clip{n_idx}"><circle cx="{cx:.1f}" cy="{cy:.1f}" r="{R - 1.5}"/></clipPath>')
        out.append('<g>')
        out.append(
            f'<title>{esc(a)} — {esc(name)}\nDurasi: {fmt(dur)}\nES {fmt(es)} | EF {fmt(ef)}\n'
            f'LS {fmt(ls)} | LF {fmt(lf)}\nSlack {fmt(slack)}</title>'
        )
        out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{R}" fill="{fill}" stroke="{stroke}" stroke-width="3" filter="url(#sh)"/>')
        out.append(
            f'<line x1="{cx - R + 3:.1f}" y1="{cy:.1f}" x2="{cx + R - 3:.1f}" y2="{cy:.1f}" '
            f'stroke="#FFFFFF" stroke-width="1.5" opacity="0.8"/>'
        )
        out.append(
            f'<rect x="{cx - 11:.1f}" y="{cy - R:.1f}" width="22" height="{2 * R}" fill="{band}" '
            f'clip-path="url(#clip{n_idx})"/>'
        )
        # sudut: ES | EF (atas), LS | LF (bawah)
        for tx, ty, val in [
            (cx - 25, cy - 8, es), (cx + 25, cy - 8, ef),
            (cx - 25, cy + 17, ls), (cx + 25, cy + 17, lf),
        ]:
            out.append(
                f'<text x="{tx:.1f}" y="{ty:.1f}" font-size="10.5" text-anchor="middle" '
                f'fill="#1E293B">{fmt(val)}</text>'
            )
        # tengah: ID dan durasi
        out.append(
            f'<text x="{cx:.1f}" y="{cy - 3:.1f}" font-size="15" font-weight="700" '
            f'text-anchor="middle" fill="#14243A">{esc(a)}</text>'
        )
        out.append(
            f'<text x="{cx:.1f}" y="{cy + 15:.1f}" font-size="12" font-weight="700" '
            f'text-anchor="middle" fill="#14243A">{fmt(dur)}</text>'
        )
        # slack & nama
        out.append(
            f'<text x="{cx:.1f}" y="{cy + R + 20:.1f}" font-size="12" text-anchor="middle" '
            f'fill="{"#DC2626" if crit else "#334155"}">Slack = {fmt(slack)}</text>'
        )
        lines = textwrap.wrap(name, width=20)[:3] or [name]
        for i, line in enumerate(lines):
            out.append(
                f'<text x="{cx:.1f}" y="{cy + R + 38 + i * 14:.1f}" font-size="11.5" '
                f'text-anchor="middle" fill="#334155">{esc(line)}</text>'
            )
        out.append('</g>')

    out.append('</svg>')
    html_doc = (
        '<div style="overflow:auto;background:#FFFFFF;border-radius:12px;border:1px solid #DCE5F1;">'
        + "".join(out) + '</div>'
    )
    return html_doc, min(height + 24, 900)


# =========================================================
# 6. SESSION STATE
# =========================================================

if "rows" not in st.session_state:
    st.session_state.rows = sample_rows()

if "project" not in st.session_state:
    st.session_state.project = {
        "id": "AIR-001",
        "lokasi": "Desa (isi lokasi proyek)",
        "nama": "Pembangunan Jaringan Air Bersih Desa",
        "deskripsi": (
            "Pembangunan sistem air bersih desa: survei, pengadaan pipa dan pompa, galian, "
            "pemasangan jaringan, pengujian, hingga serah terima. Durasi contoh merupakan asumsi akademik."
        ),
        "mulai": "2026-12-07",
        "target": 32.0,
        "satuan": "hari"
    }

if "revision" not in st.session_state:
    st.session_state.revision = 0


# =========================================================
# 7. COMMIT & SAVE PERMANEN
# =========================================================

def commit(rows, project=None):
    clean, pred, succ, order = validate(rows)
    st.session_state.rows = clean
    if project is not None:
        st.session_state.project = project
    save_project_to_disk(st.session_state.project, clean)
    st.session_state.revision += 1
    st.session_state.pop("scenario", None)


# =========================================================
# 8. SIDEBAR — TIGA KELOMPOK MENU
# =========================================================

def set_active_menu(state_key):
    st.session_state.active_menu = st.session_state[state_key]
    for other_key in ("menu_navigasi", "menu_pemodelan", "menu_hasil"):
        if other_key != state_key:
            st.session_state[other_key] = None

if "active_menu" not in st.session_state:
    st.session_state.active_menu = "🏠 Dashboard"

menu_groups = [
    ("NAVIGASI", "menu_navigasi", [
        "🏠 Dashboard",
        "📁 Manajemen Proyek",
        "📝 Data Aktivitas",
    ]),
    ("PEMODELAN PROYEK", "menu_pemodelan", [
        "🔗 Jaringan Proyek",
        "📊 Analisis CPM",
        "🎲 Analisis PERT",
    ]),
    ("HASIL DAN SIMULASI", "menu_hasil", [
        "📅 Gantt Chart",
        "🔄 Simulasi",
        "📄 Laporan",
    ]),
]

with st.sidebar:
    st.markdown("# 💧 AirDesa PM")
    st.markdown("""
    <div style="
        background:rgba(244,185,66,0.12);
        border:1px solid #F4B942;
        padding:12px;
        border-radius:12px;
        margin-bottom:15px;">
        <b style="color:#F4B942;">Teknik Pemodelan dan Simulasi</b><br>
        <small>CPM • PERT • Jaringan • Simulasi</small>
    </div>
    """, unsafe_allow_html=True)

    for group_title, state_key, options in menu_groups:
        st.markdown(
            f"<div style='color:#F4B942;font-weight:700;font-size:0.78rem;"
            f"letter-spacing:.04em;margin:12px 0 4px'>{group_title}</div>",
            unsafe_allow_html=True
        )
        st.radio(
            group_title,
            options,
            index=options.index(st.session_state.active_menu)
            if st.session_state.active_menu in options else None,
            key=state_key,
            label_visibility="collapsed",
            on_change=set_active_menu,
            args=(state_key,),
        )

    menu = st.session_state.active_menu
    st.divider()
    st.markdown("""
    <div style="text-align:center;color:#F4B942;">
        <small>AirDesa PM</small><br>
        <small>Project Management System</small>
    </div>
    """, unsafe_allow_html=True)


# =========================================================
# 9. PROSES PERHITUNGAN
# =========================================================

rows = st.session_state.rows
project = st.session_state.project
base = schedule(rows)
p = pert(rows, float(project["target"]))
critical = critical_ids(base)

pert_duration = p["schedule"]["duration"]
pert_path_stats = p.get("path_stats", [])
stats_df = pd.DataFrame(pert_path_stats)
pert_first_stats = pert_path_stats[0] if pert_path_stats else None
pert_probability = pert_first_stats.get("probabilitas") if pert_first_stats is not None else None


# =========================================================
# 10. HEADER
# =========================================================

st.markdown("""
<div style="
    background:linear-gradient(120deg,#14243A,#2563EB);
    padding:25px;
    border-radius:18px;
    color:white;
    margin-bottom:20px;">
    <h1 style="color:white !important;margin-bottom:5px;">
        💧 AirDesa PM
    </h1>
    <p style="color:#DBEAFE;margin:0;">
        Sistem perencanaan proyek jaringan air bersih desa dengan CPM, PERT, dan Gantt Chart
    </p>
</div>
""", unsafe_allow_html=True)


# =========================================================
# 11. DASHBOARD
# =========================================================

if menu == "🏠 Dashboard":
    st.title("🏠 Dashboard Proyek")
    st.markdown(f"## {project['nama']}")
    st.caption(
        f"ID Proyek: {project['id']} | "
        f"Lokasi: {project.get('lokasi', '-')} | "
        f"Tanggal Mulai: {project['mulai']} | "
        f"Target: {float(project['target']):g} {project['satuan']}"
    )
    st.write(project["deskripsi"])

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("📋 Total Aktivitas", len(rows))
    col2.metric("⏱️ Durasi CPM", f'{base["duration"]:.2f} {project["satuan"]}')
    col3.metric("🔴 Aktivitas Kritis", len(critical))
    col4.metric("🎲 Durasi PERT", f'{pert_duration:.2f} {project["satuan"]}')

    st.divider()
    left, right = st.columns(2)
    with left:
        st.markdown("### 🔴 Jalur Kritis")
        if base["paths"]:
            for path in base["paths"]:
                st.warning(" → ".join(str(x) for x in path))
        else:
            st.info("Tidak ditemukan jalur kritis.")
    with right:
        st.markdown("### 🎯 Probabilitas PERT")
        if pert_probability is not None:
            st.success(f'{pert_probability * 100:.2f}% (jalur pertama)')
        else:
            st.info("Probabilitas belum tersedia.")

    st.markdown("### 📅 Diagram Gantt")
    fig = gantt(base, "Jadwal Pelaksanaan Proyek", project["satuan"])
    if fig:
        st.plotly_chart(fig, use_container_width=True)

    st.markdown("### 📋 Ringkasan Aktivitas")
    st.dataframe(pd.DataFrame(base["table"]), use_container_width=True, hide_index=True)


# =========================================================
# 12. MANAJEMEN PROYEK
# =========================================================

elif menu == "📁 Manajemen Proyek":
    st.title("📁 Manajemen Proyek")
    st.write("Kelola informasi proyek dan simpan perubahan secara permanen.")

    # Kartu status proyek aktif
    start_date_obj = date.fromisoformat(project["mulai"])
    factor_val = 7 if project["satuan"] == "minggu" else 1
    est_finish = start_date_obj + timedelta(days=float(base["duration"]) * factor_val)

    mcol1, mcol2, mcol3, mcol4 = st.columns(4)
    mcol1.metric("Aktivitas", len(rows))
    mcol2.metric("Durasi CPM", f"{base['duration']:.2f} {project['satuan']}")
    mcol3.metric("Target", f"{float(project['target']):g} {project['satuan']}")
    mcol4.metric("Perkiraan Selesai", est_finish.strftime("%d %b %Y"))

    st.success("🟢 Proyek aktif — Tersimpan otomatis ke sistem.")

    with st.form("project_form"):
        id_proyek = st.text_input("ID Proyek", value=project["id"])
        nama = st.text_input("Nama Proyek", value=project["nama"])
        lokasi = st.text_input("Lokasi Proyek", value=project.get("lokasi", ""))
        deskripsi = st.text_area("Deskripsi", value=project["deskripsi"])
        tanggal = st.date_input("Tanggal Mulai", value=start_date_obj)
        satuan = st.selectbox("Satuan Durasi", ["hari", "minggu"], index=0 if project["satuan"] == "hari" else 1)
        target = st.number_input("Target Penyelesaian", min_value=0.0, value=float(project["target"]), step=1.0)
        submit = st.form_submit_button("💾 Simpan Proyek")

    if submit:
        new_project = {
            "id": id_proyek,
            "nama": nama,
            "lokasi": lokasi,
            "deskripsi": deskripsi,
            "mulai": tanggal.isoformat(),
            "target": target,
            "satuan": satuan
        }
        commit(rows, new_project)
        st.success("Proyek berhasil disimpan ke disk secara permanen.")
        st.rerun()

    st.divider()
    st.subheader("📤 Ekspor Proyek (.json)")
    project_json = json.dumps({"project": project, "activities": rows}, indent=4, ensure_ascii=False)
    st.download_button("⬇️ Download JSON Proyek", project_json, file_name=f"{project['id']}_proyek.json", mime="application/json")


# =========================================================
# 13. DATA AKTIVITAS
# =========================================================

elif menu == "📝 Data Aktivitas":
    st.title("📝 Data Aktivitas")
    st.info("Edit data aktivitas, durasi, dan predecessor. Tombol Simpan langsung merekam perubahan.")

    df = pd.DataFrame(rows)
    edited = st.data_editor(
        df,
        use_container_width=True,
        num_rows="dynamic",
        hide_index=True,
        key="activity_editor"
    )

    if st.button("💾 Simpan Data Aktivitas"):
        try:
            commit(edited.to_dict("records"))
            st.success("Data aktivitas berhasil disimpan dan diperbarui secara permanen.")
            st.rerun()
        except Exception as e:
            st.error(str(e))

    st.divider()
    st.subheader("📤 Download CSV")
    st.download_button("⬇️ Download Aktivitas (CSV)", csv_bytes(df), file_name="aktivitas.csv", mime="text/csv")


# =========================================================
# 14. ANALISIS CPM
# =========================================================

elif menu == "📊 Analisis CPM":
    st.title("📊 Analisis CPM")
    st.markdown("**Critical Path Method (CPM)** menentukan durasi proyek, waktu mulai, waktu selesai, dan aktivitas kritis.")

    col1, col2, col3 = st.columns(3)
    col1.metric("⏱️ Durasi Proyek", f'{base["duration"]:.2f} {project["satuan"]}')
    col2.metric("🔴 Aktivitas Kritis", len(critical))
    col3.metric("🔗 Jumlah Jalur Kritis", len(base["paths"]))

    st.markdown("### 🔴 Jalur Kritis")
    for path in base["paths"]:
        st.warning(" → ".join(str(x) for x in path))

    st.markdown("### 📋 Tabel CPM")
    cpm_df = pd.DataFrame(base["table"])
    st.dataframe(cpm_df, use_container_width=True, hide_index=True)
    st.download_button("⬇️ Download Hasil CPM", csv_bytes(cpm_df), "hasil_cpm.csv", "text/csv")

    st.markdown("### 📐 Rumus CPM")
    st.latex(r"EF = ES + Durasi")
    st.latex(r"LS = LF - Durasi")
    st.latex(r"Slack = LS - ES")
    st.success("Aktivitas dengan Slack = 0 merupakan aktivitas kritis.")


# =========================================================
# 15. ANALISIS PERT
# =========================================================

elif menu == "🎲 Analisis PERT":
    st.title("🎲 Analisis PERT")
    st.markdown("PERT menggunakan estimasi optimistis (a), paling mungkin (m), dan pesimistis (b).")

    st.markdown("### 📐 Rumus PERT")
    st.latex(r"TE = \frac{a+4m+b}{6}")
    st.latex(r"Variance = \left(\frac{b-a}{6}\right)^2")
    st.latex(r"Z = \frac{T-TE}{\sigma}")

    activity_df = pd.DataFrame(p["activity"])
    st.markdown("### 📋 Perhitungan PERT per Aktivitas")
    st.dataframe(activity_df, use_container_width=True, hide_index=True)

    st.divider()
    stats_df = pd.DataFrame(pert_path_stats)
    st.markdown("### 📈 Statistik Setiap Jalur PERT")
    if not stats_df.empty:
        st.dataframe(stats_df, use_container_width=True, hide_index=True)

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("⏱️ Durasi Harapan Proyek", f'{pert_duration:.2f} {project["satuan"]}')
    if pert_first_stats is not None:
        col2.metric("📊 Varians", f'{pert_first_stats["varians"]:.4f}')
        col3.metric("📈 Standar Deviasi", f'{pert_first_stats["standar_deviasi"]:.4f}')
        col4.metric("🎯 Probabilitas", f'{pert_first_stats["probabilitas"] * 100:.2f}%')


# =========================================================
# 16. JARINGAN PROYEK (AON) — TAB CPM & PERT TERPISAH
# =========================================================

elif menu == "🔗 Jaringan Proyek":
    st.title("🔗 Jaringan Proyek (AON)")
    st.markdown(
        "Diagram **Activity on Node (AON)**. Pilih tab untuk melihat jaringan **CPM** atau **PERT**."
    )

    tab_cpm, tab_pert = st.tabs(["📊 Jaringan CPM", "🎲 Jaringan PERT"])

    with tab_cpm:
        st.subheader("Diagram Jaringan CPM")
        st.caption("Format node: ES | EF  •  ID & Durasi  •  LS | LF  •  Slack")
        html_cpm, h_cpm = render_aon(base, rows, base["pred"], is_pert=False,
                                     title="Jaringan Proyek - CPM")
        components.html(html_cpm, height=h_cpm, scrolling=True)
        st.markdown("**Jalur Kritis CPM:**")
        for path in base["paths"]:
            st.warning(" → ".join(str(x) for x in path))

    with tab_pert:
        st.subheader("Diagram Jaringan PERT (Waktu Harapan TE)")
        st.caption("Durasi tiap node = TE = (a + 4m + b) / 6")
        html_pert, h_pert = render_aon(p["schedule"], rows, base["pred"], is_pert=True,
                                       title="Jaringan Proyek - PERT (Waktu Harapan TE)")
        components.html(html_pert, height=h_pert, scrolling=True)
        st.markdown("**Jalur Kritis PERT:**")
        for path in p["schedule"]["paths"]:
            st.warning(" → ".join(str(x) for x in path))
        st.info("Jalur kritis PERT bisa berbeda dari CPM karena durasinya memakai TE.")


# =========================================================
# 17. GANTT CHART
# =========================================================

elif menu == "📅 Gantt Chart":
    st.title("📅 Gantt Chart")
    st.markdown("Aktivitas kritis berwarna **kuning**, aktivitas nonkritis berwarna **biru**.")

    tab_g_cpm, tab_g_pert = st.tabs(["📊 Gantt CPM", "🎲 Gantt PERT"])

    with tab_g_cpm:
        fig_g1 = gantt(base, "Gantt Chart — CPM", project["satuan"])
        if fig_g1:
            st.plotly_chart(fig_g1, use_container_width=True, key="gantt_cpm")

    with tab_g_pert:
        fig_g2 = gantt(p["schedule"], "Gantt Chart — PERT (Waktu Harapan TE)", project["satuan"])
        if fig_g2:
            st.plotly_chart(fig_g2, use_container_width=True, key="gantt_pert")


# =========================================================
# 18. SIMULASI KETERLAMBATAN
# =========================================================

elif menu == "🔄 Simulasi":
    import math

    EPS = 1e-8
    satuan = project["satuan"]

    def fmt_n(v):
        return f"{round(float(v), 2):g}"

    st.title("🔄 Simulasi Keterlambatan")
    st.markdown(
        "Uji dampak keterlambatan aktivitas terhadap waktu selesai proyek. "
        "Pilih metode, lalu jalankan salah satu dari tiga skenario atau atur sendiri secara manual."
    )

    sim_method = st.radio("Metode", ["CPM", "PERT"], horizontal=True, key="sim_method")
    ref_sched = base if sim_method == "CPM" else p["schedule"]

    names = {str(r["id"]): str(r.get("nama", r["id"])) for r in rows}
    slack_of = {str(r["id"]): float(r.get("slack", 0)) for r in ref_sched["table"]}
    ordered = [str(x) for x in ref_sched["order"]]
    crit_list = [x for x in ordered if slack_of.get(x, 0) <= EPS]
    non_list = [x for x in ordered if slack_of.get(x, 0) > EPS]

    # ---------- contoh otomatis untuk tiap skenario ----------
    ex1 = (crit_list[0], 2.0) if crit_list else None

    ex2 = None
    cand2 = [x for x in non_list if slack_of[x] >= 1]
    if cand2:
        a2 = min(cand2, key=lambda x: slack_of[x])
        ex2 = (a2, float(min(3, math.floor(slack_of[a2]))))
    elif non_list:
        a2 = min(non_list, key=lambda x: slack_of[x])
        ex2 = (a2, round(slack_of[a2] / 2, 2))

    ex3 = None
    if non_list:
        a3 = min(non_list, key=lambda x: slack_of[x])
        ex3 = (a3, float(math.ceil(slack_of[a3]) + 2))

    # ---------- fungsi bantu ----------
    def analyze(sc):
        ref, sim = sc["ref"], sc["sim"]
        rid = sc["act_id"]
        r0 = next((r for r in ref["table"] if str(r["id"]) == rid), {})
        r1 = next((r for r in sim["table"] if str(r["id"]) == rid), {})
        slack0 = float(r0.get("slack", 0))
        slack1 = float(r1.get("slack", 0))
        d0, d1 = float(ref["duration"]), float(sim["duration"])
        diff = d1 - d0
        delay = float(sc["delay"])
        if delay <= EPS:
            kind = "none"
        elif slack0 <= EPS:
            kind = "kritis"
        elif delay <= slack0 + EPS:
            kind = "dalam"
        else:
            kind = "lebih"
        crit0 = {str(r["id"]) for r in ref["table"] if float(r.get("slack", 0)) <= EPS}
        crit1 = {str(r["id"]) for r in sim["table"] if float(r.get("slack", 0)) <= EPS}
        paths0 = [" → ".join(str(x) for x in pth) for pth in ref["paths"]]
        paths1 = [" → ".join(str(x) for x in pth) for pth in sim["paths"]]
        return dict(kind=kind, slack0=slack0, slack1=slack1, d0=d0, d1=d1, diff=diff,
                    delay=delay, crit0=crit0, crit1=crit1, paths0=paths0, paths1=paths1)

    def notice(sc, an):
        rid, nm = sc["act_id"], sc["act_name"]
        lab = f"{rid} — {nm}"
        kind, delay, diff = an["kind"], an["delay"], an["diff"]
        d0, d1, s0 = an["d0"], an["d1"], an["slack0"]
        if kind == "none":
            return dict(level="info", icon="ℹ️", title="Tidak ada keterlambatan",
                        detail="Nilai keterlambatan 0, sehingga jadwal proyek tidak berubah.")
        if kind == "kritis":
            return dict(level="error", icon="🔴", title="Peringatan: aktivitas kritis terlambat",
                        detail=(f"Aktivitas **{lab}** berada di jalur kritis (slack = 0). "
                                f"Keterlambatan {fmt_n(delay)} {satuan} langsung memundurkan proyek "
                                f"**{fmt_n(diff)} {satuan}** ({fmt_n(d0)} → {fmt_n(d1)} {satuan})."))
        if kind == "dalam" and diff <= EPS:
            return dict(level="success", icon="🟢", title="Aman: keterlambatan masih dalam slack time",
                        detail=(f"Aktivitas **{lab}** memiliki slack {fmt_n(s0)} {satuan}. "
                                f"Keterlambatan {fmt_n(delay)} {satuan} masih berada dalam slack "
                                f"(sisa slack {fmt_n(s0 - delay)} {satuan}), sehingga waktu selesai proyek "
                                f"**tidak berubah** ({fmt_n(d1)} {satuan})."))
        return dict(level="warning", icon="🟠", title="Perhatian: keterlambatan melebihi slack time",
                    detail=(f"Aktivitas **{lab}** memiliki slack {fmt_n(s0)} {satuan}, "
                            f"tetapi terlambat {fmt_n(delay)} {satuan} (melebihi slack sebesar "
                            f"{fmt_n(max(delay - s0, 0))} {satuan}). Proyek mundur "
                            f"**{fmt_n(diff)} {satuan}** ({fmt_n(d0)} → {fmt_n(d1)} {satuan})."))

    def run_simulation(method, act_id, delay, label=None):
        simulated = [dict(r, tunda=0.0) for r in rows]
        for r in simulated:
            if str(r["id"]) == act_id:
                r["tunda"] = float(delay)
        try:
            if method == "CPM":
                sim, ref = schedule(simulated), base
            else:
                sim, ref = pert(simulated, float(project["target"]))["schedule"], p["schedule"]
        except Exception as e:
            st.error(str(e))
            return
        sc = dict(method=method, act_id=act_id, act_name=names.get(act_id, act_id),
                  delay=float(delay), label=label, ref=ref, sim=sim)
        st.session_state.scenario = sc
        n = notice(sc, analyze(sc))
        st.toast(f"{n['title']} — aktivitas {act_id}", icon=n["icon"])

    # ---------- tiga skenario ----------
    st.markdown("### 🧪 Tiga skenario yang diuji")
    st.caption("Klik untuk menjalankan contoh otomatis dengan metode yang sedang dipilih.")

    cards = [
        ("01 · Aktivitas kritis terlambat",
         "Aktivitas pada jalur kritis diundur. Tidak ada slack, jadi waktu selesai proyek ikut mundur.",
         ex1, "run_s1", "Skenario 1: aktivitas kritis terlambat"),
        ("02 · Non-kritis terlambat DALAM slack time",
         "Aktivitas non-kritis diundur sebesar atau di bawah slack time-nya. Waktu selesai proyek tidak berubah.",
         ex2, "run_s2", "Skenario 2: non-kritis terlambat dalam slack time"),
        ("03 · Non-kritis terlambat MELEBIHI slack time",
         "Aktivitas non-kritis diundur melebihi slack time-nya. Keterlambatannya mendorong waktu selesai proyek.",
         ex3, "run_s3", "Skenario 3: non-kritis terlambat melebihi slack time"),
    ]
    for col, (ttl, desc, ex, key, label) in zip(st.columns(3), cards):
        with col:
            with st.container(border=True):
                st.markdown(f"**{ttl}**")
                st.write(desc)
                if ex:
                    st.caption(
                        f"Contoh: aktivitas {ex[0]} ({names.get(ex[0], ex[0])}) diundur "
                        f"{fmt_n(ex[1])} {satuan} · slack {fmt_n(slack_of.get(ex[0], 0))} {satuan}"
                    )
                else:
                    st.caption("Tidak ada aktivitas yang cocok untuk skenario ini.")
                if st.button("Jalankan contoh", key=key, disabled=ex is None, use_container_width=True):
                    run_simulation(sim_method, ex[0], ex[1], label)

    # ---------- simulasi manual ----------
    with st.expander("🛠️ Simulasi manual (pilih sendiri aktivitas dan lama keterlambatan)"):
        m1, m2 = st.columns(2)
        with m1:
            manual_act = st.selectbox(
                "Aktivitas yang terlambat",
                [f"{r['id']} — {r['nama']}" for r in rows],
                key="manual_act",
            )
        with m2:
            manual_delay = st.number_input(
                f"Mulai diundur ({satuan})", min_value=0.0, value=2.0, step=1.0, key="manual_delay"
            )
        if st.button("▶️ Jalankan Simulasi", key="run_manual"):
            run_simulation(sim_method, manual_act.split(" — ")[0], manual_delay, "Simulasi manual")

    # ---------- hasil ----------
    sc = st.session_state.get("scenario")
    if sc and "ref" in sc:
        an = analyze(sc)
        nt = notice(sc, an)
        kind, diff = an["kind"], an["diff"]
        delay, s0, s1 = an["delay"], an["slack0"], an["slack1"]
        rid = sc["act_id"]

        st.divider()
        st.markdown("## Hasil Simulasi")
        st.caption(
            f"Metode {sc['method']} · aktivitas {rid} diundur {fmt_n(delay)} {satuan}"
            + (f" · {sc['label']}" if sc.get("label") else "")
        )

        {"error": st.error, "warning": st.warning, "success": st.success, "info": st.info}[nt["level"]](
            f"**{nt['title']}**\n\n{nt['detail']}", icon=nt["icon"]
        )

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Durasi proyek", f"{fmt_n(an['d1'])} {satuan}",
                  delta=round(diff, 2), delta_color="inverse")
        k2.metric("Aktivitas kritis", len(an["crit1"]),
                  delta=len(an["crit1"]) - len(an["crit0"]), delta_color="inverse")
        k3.metric("Jalur kritis", len(an["paths1"]),
                  delta=len(an["paths1"]) - len(an["paths0"]), delta_color="inverse")
        k4.metric(f"Slack aktivitas {rid}", f"{fmt_n(s1)} {satuan}", delta=round(s1 - s0, 2))

        with st.container(border=True):
            st.markdown("**📝 Penjelasan**")
            if kind == "kritis":
                st.markdown(
                    f"- Aktivitas {rid} berada di jalur kritis (tanpa slack), sehingga penundaan "
                    f"{fmt_n(delay)} {satuan} langsung memundurkan waktu selesai proyek."
                )
            elif kind == "dalam":
                st.markdown(
                    f"- Aktivitas {rid} memiliki slack {fmt_n(s0)} {satuan}. Penundaan {fmt_n(delay)} {satuan} "
                    f"masih di bawah atau sama dengan slack, sehingga waktu selesai proyek tidak berubah.\n"
                    f"- Sisa slack aktivitas {rid}: {fmt_n(max(s0 - delay, 0))} {satuan}."
                )
            elif kind == "lebih":
                st.markdown(
                    f"- Aktivitas {rid} memiliki slack {fmt_n(s0)} {satuan}, namun ditunda {fmt_n(delay)} {satuan}.\n"
                    f"- Kelebihan {fmt_n(max(delay - s0, 0))} {satuan} di atas slack menambah durasi proyek, "
                    f"dari {fmt_n(an['d0'])} menjadi {fmt_n(an['d1'])} {satuan}."
                )
            else:
                st.markdown("- Tidak ada penundaan, sehingga hasil sama dengan jadwal awal.")

            if set(an["paths0"]) == set(an["paths1"]):
                st.markdown("- Jalur kritis tetap sama seperti sebelum simulasi.")
            else:
                st.markdown("- Jalur kritis **berubah** setelah simulasi.")
                new_crit = sorted(an["crit1"] - an["crit0"])
                if new_crit:
                    st.markdown(f"- Aktivitas yang menjadi kritis: {', '.join(new_crit)}.")

        cc1, cc2 = st.columns(2)
        with cc1:
            st.markdown("**Jalur Kritis Sebelum:**")
            for pth in an["paths0"]:
                st.write(pth)
        with cc2:
            st.markdown("**Jalur Kritis Sesudah:**")
            for pth in an["paths1"]:
                (st.success if set(an["paths0"]) == set(an["paths1"]) else st.warning)(pth)

        tab_chart, tab_cmp = st.tabs(["📊 Grafik Gantt: Sebelum vs Sesudah", "📋 Perbandingan Aktivitas"])
        with tab_chart:
            fig_cmp = gantt_compare(
                sc["ref"], sc["sim"],
                f"Gantt Sebelum vs Sesudah Simulasi ({sc['method']})",
                satuan, delayed_id=sc["act_id"],
            )
            if fig_cmp:
                st.plotly_chart(fig_cmp, use_container_width=True, key="gantt_compare")
                st.caption(
                    "Batang abu-abu: jadwal awal. Batang berwarna: jadwal setelah simulasi. "
                    "Garis putus-putus menandai waktu selesai proyek."
                )
        with tab_cmp:
            st.dataframe(comparison(sc["ref"], sc["sim"]), use_container_width=True, hide_index=True)


# =========================================================
# 19. LAPORAN (DOWNLOAD WORD, PDF, EXCEL)
# =========================================================

elif menu == "📄 Laporan":
    st.title("📄 Laporan Proyek")
    st.markdown("Unduh hasil analisis lengkap dalam format **Word (.docx)**, **PDF (.pdf)**, maupun **Excel (.xlsx)**.")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("📋 Total Aktivitas", len(rows))
    col2.metric("⏱️ Durasi CPM", f'{base["duration"]:.2f}')
    col3.metric("🎲 Durasi PERT", f'{pert_duration:.2f}')
    col4.metric("🎯 Probabilitas", f'{pert_probability * 100:.2f}%' if pert_probability is not None else "—")

    st.divider()
    st.markdown("### 📥 Download File Laporan Hasil")

    c_word, c_pdf, c_xlsx = st.columns(3)
    with c_word:
        st.download_button(
            "📘 Download Word (.docx)",
            data=export_word_bytes(project, base, p),
            file_name=f"Laporan_{project['id']}.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            use_container_width=True
        )
    with c_pdf:
        st.download_button(
            "📕 Download PDF (.pdf)",
            data=export_pdf_bytes(project, base, p),
            file_name=f"Laporan_{project['id']}.pdf",
            mime="application/pdf",
            use_container_width=True
        )
    with c_xlsx:
        st.download_button(
            "📗 Download Excel (.xlsx)",
            data=export_excel_bytes(project, base, p),
            file_name=f"Laporan_{project['id']}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True
        )


# =========================================================
# 20. FOOTER
# =========================================================

st.markdown("---")
st.markdown("""
<div style="text-align:center;color:#64748B;padding:10px;">
    <b>AirDesa PM</b><br>
    Sistem Manajemen Proyek menggunakan CPM, PERT, dan Gantt Chart
</div>
""", unsafe_allow_html=True)