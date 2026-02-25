"""
app.py
------
Streamlit dashboard for the Automated Data Pipeline System (ADPS).

Displays:
  - KPI cards  : total transactions, total amount, large transaction count
  - Data table : paginated, searchable view of cleaned.csv
  - Bar chart  : transaction amounts by category (Plotly)
  - Line chart : daily transaction volume over time (Plotly)
"""

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

# ---------------------------------------------------------------------------
# Page config — must be the very first Streamlit call
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="ADPS Dashboard",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
CLEANED_CSV = _PROJECT_ROOT / "data" / "processed" / "cleaned.csv"
QUALITY_JSON = _PROJECT_ROOT / "data" / "logs" / "data_quality.json"

# ---------------------------------------------------------------------------
# Custom CSS — professional dark theme accent
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
    /* ---- Global font ---- */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700&display=swap');
    html, body, [class*="css"] { font-family: 'Inter', sans-serif; }

    /* ---- Sidebar ---- */
    section[data-testid="stSidebar"] {
        background: linear-gradient(160deg, #0f172a 0%, #1e293b 100%);
    }
    section[data-testid="stSidebar"] * { color: #e2e8f0 !important; }

    /* ---- KPI cards ---- */
    .kpi-card {
        background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
        border: 1px solid #334155;
        border-radius: 14px;
        padding: 24px 28px;
        text-align: center;
        box-shadow: 0 4px 24px rgba(0,0,0,0.3);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }
    .kpi-card:hover {
        transform: translateY(-3px);
        box-shadow: 0 8px 32px rgba(0,0,0,0.5);
    }
    .kpi-label  { color: #94a3b8; font-size: 0.78rem; font-weight: 600;
                  letter-spacing: 0.08em; text-transform: uppercase; margin-bottom: 8px; }
    .kpi-value  { color: #f1f5f9; font-size: 2.1rem; font-weight: 700; line-height: 1.1; }
    .kpi-sub    { color: #38bdf8; font-size: 0.82rem; margin-top: 6px; }

    /* ---- Section headers ---- */
    .section-header {
        font-size: 1.1rem; font-weight: 700; color: #e2e8f0;
        border-left: 4px solid #38bdf8; padding-left: 10px;
        margin: 28px 0 14px;
    }

    /* ---- Status badge ---- */
    .badge-pass { background:#064e3b; color:#6ee7b7; border-radius:20px;
                  padding:3px 12px; font-size:0.78rem; font-weight:600; }
    .badge-fail { background:#7f1d1d; color:#fca5a5; border-radius:20px;
                  padding:3px 12px; font-size:0.78rem; font-weight:600; }
    .badge-skip { background:#1e3a5f; color:#93c5fd; border-radius:20px;
                  padding:3px 12px; font-size:0.78rem; font-weight:600; }

    /* ---- Divider ---- */
    hr { border-color: #1e293b; }

    /* ---- DataFrame ---- */
    .stDataFrame { border-radius: 10px; overflow: hidden; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

@st.cache_data(ttl=300)
def load_data(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    df = pd.read_csv(path)
    # Parse date column if present
    for col in df.columns:
        if any(hint in col.lower() for hint in ("date", "time", "timestamp")):
            df[col] = pd.to_datetime(df[col], errors="coerce")
    # Ensure boolean column is bool
    if "is_large_txn" in df.columns:
        df["is_large_txn"] = df["is_large_txn"].astype(bool)
    return df


@st.cache_data(ttl=300)
def load_quality_report(path: Path) -> dict:
    import json
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("## 📊 ADPS Dashboard")
    st.markdown("*Automated Data Pipeline System*")
    st.markdown("---")

    st.markdown("### ⚙️ Filters")
    amount_min, amount_max = st.slider(
        "Amount range (₹)",
        min_value=0,
        max_value=100_000,
        value=(0, 100_000),
        step=500,
    )
    show_large_only = st.checkbox("Show large transactions only (> ₹5,000)")
    st.markdown("---")
    st.caption("Data source: `data/processed/cleaned.csv`")
    if st.button("🔄 Refresh data"):
        st.cache_data.clear()
        st.rerun()

# ---------------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------------
df_full = load_data(CLEANED_CSV)
quality  = load_quality_report(QUALITY_JSON)

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
st.markdown(
    "<h1 style='color:#f1f5f9; font-size:2rem; font-weight:800; margin-bottom:4px;'>"
    "📊 ADPS Pipeline Dashboard"
    "</h1>"
    "<p style='color:#94a3b8; margin-top:0;'>Real-time view of your automated data pipeline output</p>",
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Empty state guard
# ---------------------------------------------------------------------------
if df_full.empty:
    st.warning(
        "⚠️ No data found at `data/processed/cleaned.csv`. "
        "Run the pipeline first:\n\n```bash\npython main.py\n```",
        icon="⚠️",
    )
    st.stop()

# ---------------------------------------------------------------------------
# Apply sidebar filters
# ---------------------------------------------------------------------------
df = df_full.copy()
if "amount" in df.columns:
    df = df[(df["amount"] >= amount_min) & (df["amount"] <= amount_max)]
if show_large_only and "is_large_txn" in df.columns:
    df = df[df["is_large_txn"] == True]

# ---------------------------------------------------------------------------
# KPI Cards
# ---------------------------------------------------------------------------
total_txns   = len(df)
total_amount = df["amount"].sum() if "amount" in df.columns else 0
large_txns   = int(df["is_large_txn"].sum()) if "is_large_txn" in df.columns else 0
avg_amount   = df["amount"].mean() if "amount" in df.columns else 0

st.markdown('<div class="section-header">Key Metrics</div>', unsafe_allow_html=True)

c1, c2, c3, c4 = st.columns(4)
for col, label, value, sub in [
    (c1, "Total Transactions",    f"{total_txns:,}",         f"from {df['_source_file'].nunique()} source file(s)" if "_source_file" in df.columns else ""),
    (c2, "Total Amount",          f"₹{total_amount:,.2f}",   f"avg ₹{avg_amount:,.2f} / txn"),
    (c3, "Large Transactions",    f"{large_txns:,}",         f"{(large_txns/total_txns*100):.1f}% of total" if total_txns else "0%"),
    (c4, "Rows After Cleaning",   f"{len(df_full):,}",       f"{len(df_full) - total_txns:,} filtered out"),
]:
    col.markdown(
        f'<div class="kpi-card">'
        f'<div class="kpi-label">{label}</div>'
        f'<div class="kpi-value">{value}</div>'
        f'<div class="kpi-sub">{sub}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

st.markdown("<br>", unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------
chart_col1, chart_col2 = st.columns(2)

# Bar chart — amount by category
with chart_col1:
    st.markdown('<div class="section-header">Amount by Category</div>', unsafe_allow_html=True)
    if "category" in df.columns and "amount" in df.columns:
        cat_df = (
            df.groupby("category", as_index=False)["amount"]
            .sum()
            .sort_values("amount", ascending=False)
        )
        fig_bar = px.bar(
            cat_df,
            x="category",
            y="amount",
            color="amount",
            color_continuous_scale="Blues",
            labels={"amount": "Total Amount (₹)", "category": "Category"},
            template="plotly_dark",
        )
        fig_bar.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(15,23,42,0.6)",
            font=dict(family="Inter", color="#e2e8f0"),
            coloraxis_showscale=False,
            margin=dict(l=10, r=10, t=10, b=10),
            xaxis=dict(tickangle=-30),
        )
        st.plotly_chart(fig_bar, use_container_width=True)
    else:
        st.info("No `category` or `amount` column found.")

# Line chart — daily volume
with chart_col2:
    st.markdown('<div class="section-header">Daily Transaction Volume</div>', unsafe_allow_html=True)
    date_col = next(
        (c for c in df.columns if any(h in c.lower() for h in ("date", "time", "timestamp"))),
        None,
    )
    if date_col and "amount" in df.columns:
        time_df = (
            df.dropna(subset=[date_col])
            .assign(day=df[date_col].dt.date)
            .groupby("day", as_index=False)["amount"]
            .sum()
        )
        fig_line = px.line(
            time_df,
            x="day",
            y="amount",
            markers=True,
            labels={"amount": "Total Amount (₹)", "day": "Date"},
            template="plotly_dark",
        )
        fig_line.update_traces(
            line=dict(color="#38bdf8", width=2.5),
            marker=dict(size=6, color="#7dd3fc"),
        )
        fig_line.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(15,23,42,0.6)",
            font=dict(family="Inter", color="#e2e8f0"),
            margin=dict(l=10, r=10, t=10, b=10),
        )
        st.plotly_chart(fig_line, use_container_width=True)
    else:
        st.info("No date column found for time-series chart.")

# ---------------------------------------------------------------------------
# Data Table
# ---------------------------------------------------------------------------
st.markdown('<div class="section-header">Transaction Records</div>', unsafe_allow_html=True)

search = st.text_input("🔍 Search table (any column)", placeholder="e.g. food, T001, …")
display_df = df.copy()
if search:
    mask = display_df.apply(
        lambda col: col.astype(str).str.contains(search, case=False, na=False)
    ).any(axis=1)
    display_df = display_df[mask]

st.caption(f"Showing **{len(display_df):,}** of **{len(df):,}** records")
st.dataframe(
    display_df.reset_index(drop=True),
    use_container_width=True,
    height=380,
)

# ---------------------------------------------------------------------------
# Data Quality Report Panel
# ---------------------------------------------------------------------------
if quality:
    st.markdown('<div class="section-header">Data Quality Report</div>', unsafe_allow_html=True)

    def badge(status: str) -> str:
        cls = {"PASS": "badge-pass", "FAIL": "badge-fail"}.get(status, "badge-skip")
        return f'<span class="{cls}">{status}</span>'

    overall = quality.get("overall_status", "UNKNOWN")
    gen_at  = quality.get("generated_at", "—")
    shape   = quality.get("dataset_shape", {})

    st.markdown(
        f"**Overall status:** {badge(overall)} &nbsp;&nbsp; "
        f"**Generated:** {gen_at} &nbsp;&nbsp; "
        f"**Shape:** {shape.get('rows', '—')} rows × {shape.get('columns', '—')} cols",
        unsafe_allow_html=True,
    )

    qc1, qc2, qc3, qc4 = st.columns(4)
    checks = [
        (qc1, "Missing Values",   quality.get("missing_values",   {})),
        (qc2, "Duplicates",       quality.get("duplicates",       {})),
        (qc3, "Invalid Dates",    quality.get("invalid_dates",    {})),
        (qc4, "Negative Amounts", quality.get("negative_amounts", {})),
    ]
    for col, label, result in checks:
        with col:
            s = result.get("status", "—")
            col.markdown(
                f"<div class='kpi-card' style='padding:16px 20px;'>"
                f"<div class='kpi-label'>{label}</div>"
                f"<div style='margin-top:8px;'>{badge(s)}</div>"
                f"</div>",
                unsafe_allow_html=True,
            )

# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------
st.markdown("<br><hr>", unsafe_allow_html=True)
st.caption("ADPS • Automated Data Pipeline System • Built with Streamlit & Plotly")
