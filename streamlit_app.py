import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import requests
import json
import os

st.set_page_config(page_title="Instrument — Auto Dashboard", layout="wide", page_icon="📊")

# ---------------------------------------------------------------------------
# Theme
# ---------------------------------------------------------------------------
AMBER = "#E1A23D"
TEAL = "#4FB9A8"
CORAL = "#E2685B"
INK = "#161B22"
PANEL = "#1E2530"

st.markdown(f"""
<style>
.stApp {{ background-color: {INK}; color: #F2EFE7; }}
.metric-card {{
    background: {PANEL}; border: 1px solid #2A323F; border-radius: 10px;
    padding: 16px 18px; margin-bottom: 8px;
}}
.health-box {{
    background: {PANEL}; border: 1px solid #2A323F; border-radius: 10px;
    padding: 14px 18px; margin-bottom: 20px;
}}
code, .mono {{ font-family: 'JetBrains Mono', monospace; }}
</style>
""", unsafe_allow_html=True)

st.title("📊 Instrument — Automatic Data Dashboard")
st.caption("Upload a CSV or Excel file. It auto-cleans the data, builds charts, and can write an AI summary report.")

# ---------------------------------------------------------------------------
# Cleaning
# ---------------------------------------------------------------------------
def infer_type(series: pd.Series) -> str:
    non_empty = series.dropna()
    if len(non_empty) == 0:
        return "empty"
    numeric_try = pd.to_numeric(
        non_empty.astype(str).str.replace(r"[$,%]", "", regex=True), errors="coerce"
    )
    if numeric_try.notna().mean() > 0.85:
        return "numeric"
    date_try = pd.to_datetime(non_empty, errors="coerce", format="mixed")
    if date_try.notna().mean() > 0.85:
        return "date"
    return "categorical"


def clean_dataset(df: pd.DataFrame):
    log = []
    df = df.copy()

    # Standardize headers
    original_cols = list(df.columns)
    new_cols = []
    seen = set()
    for c in original_cols:
        clean = str(c).strip()
        clean = " ".join(clean.split())
        if not clean or clean.lower().startswith("unnamed"):
            clean = "Unnamed Column"
        unique = clean
        i = 2
        while unique in seen:
            unique = f"{clean} ({i})"
            i += 1
        seen.add(unique)
        new_cols.append(unique)
    if new_cols != original_cols:
        log.append("Standardized column headers (trimmed whitespace, removed duplicates).")
    df.columns = new_cols

    # Trim string cells, blank -> NaN
    for c in df.columns:
        if df[c].dtype == object:
            df[c] = df[c].astype(str).str.strip()
            df[c] = df[c].replace({"": np.nan, "nan": np.nan, "None": np.nan, "NaT": np.nan})

    before = len(df)
    df = df.dropna(how="all")
    if len(df) != before:
        log.append(f"Removed {before - len(df)} fully empty row(s).")

    before = len(df)
    df = df.drop_duplicates()
    if len(df) != before:
        log.append(f"Removed {before - len(df)} duplicate row(s).")

    col_types = {c: infer_type(df[c]) for c in df.columns}
    missing_counts = {c: int(df[c].isna().sum()) for c in df.columns}

    coerced = 0
    for c, t in col_types.items():
        if t == "numeric":
            original_str = df[c].astype(str)
            cleaned_num = pd.to_numeric(
                original_str.str.replace(r"[$,%]", "", regex=True), errors="coerce"
            )
            coerced += int((original_str != cleaned_num.astype(str)).sum())
            df[c] = cleaned_num
        elif t == "date":
            df[c] = pd.to_datetime(df[c], errors="coerce", format="mixed").dt.strftime("%Y-%m-%d")

    if coerced > 0:
        log.append(f"Normalized {coerced} numeric value(s) (stripped $, %, commas).")

    missing_total = sum(missing_counts.values())
    cols_with_missing = sum(1 for v in missing_counts.values() if v > 0)
    if missing_total > 0:
        log.append(f"Found {missing_total} missing cell(s) across {cols_with_missing} column(s) — left as gaps, excluded from aggregates.")

    empty_cols = [c for c, t in col_types.items() if t == "empty"]
    if empty_cols:
        log.append(f"{len(empty_cols)} column(s) had no usable data and were excluded from charts.")
        df = df.drop(columns=empty_cols)
        for c in empty_cols:
            col_types.pop(c, None)
            missing_counts.pop(c, None)

    if not log:
        log.append("Data was already clean — no fixes needed.")

    return df, col_types, missing_counts, log


# ---------------------------------------------------------------------------
# Chart planning
# ---------------------------------------------------------------------------
def build_charts(df: pd.DataFrame, col_types: dict):
    numeric_cols = [c for c, t in col_types.items() if t == "numeric"]
    categorical_cols = [c for c, t in col_types.items() if t == "categorical"]
    date_cols = [c for c, t in col_types.items() if t == "date"]

    kpis = []
    for c in numeric_cols[:4]:
        vals = df[c].dropna()
        kpis.append({
            "name": c,
            "sum": float(vals.sum()) if len(vals) else 0,
            "avg": float(vals.mean()) if len(vals) else 0,
            "max": float(vals.max()) if len(vals) else 0,
        })

    charts = []  # list of (title, plotly fig, kind)

    if date_cols and numeric_cols:
        date_col = date_cols[0]
        for num_col in numeric_cols[:2]:
            grouped = df.dropna(subset=[date_col, num_col]).groupby(date_col)[num_col].sum().reset_index()
            grouped = grouped.sort_values(date_col)
            if len(grouped) > 1:
                fig = px.line(grouped, x=date_col, y=num_col, markers=True)
                fig.update_traces(line_color=TEAL)
                charts.append((f"{num_col} over time", fig))

    for cat_col in categorical_cols[:3]:
        work = df.copy()
        work[cat_col] = work[cat_col].fillna("Unspecified")
        if numeric_cols:
            grouped = work.groupby(cat_col)[numeric_cols[0]].sum().reset_index()
            grouped.columns = [cat_col, "value"]
            value_label = numeric_cols[0]
        else:
            grouped = work.groupby(cat_col).size().reset_index(name="value")
            value_label = "count"
        grouped = grouped.sort_values("value", ascending=False)

        if len(grouped) > 8:
            top = grouped.head(7)
            other_val = grouped.iloc[7:]["value"].sum()
            grouped = pd.concat([top, pd.DataFrame([{cat_col: "Other", "value": other_val}])], ignore_index=True)

        if len(grouped) >= 2:
            title = f"{value_label} by {cat_col}"
            if len(grouped) <= 6:
                fig = px.pie(grouped, names=cat_col, values="value", color_discrete_sequence=[AMBER, TEAL, CORAL, "#9A8FD6", "#6FA8DC", "#D6A26F"])
            else:
                fig = px.bar(grouped, x=cat_col, y="value", color_discrete_sequence=[AMBER])
            charts.append((title, fig))

    return charts[:6], kpis


def style_fig(fig):
    fig.update_layout(
        paper_bgcolor=PANEL, plot_bgcolor=PANEL,
        font_color="#F2EFE7", margin=dict(l=10, r=10, t=10, b=10), height=320,
        legend=dict(font=dict(color="#F2EFE7")),
    )
    fig.update_xaxes(gridcolor="#2A323F")
    fig.update_yaxes(gridcolor="#2A323F")
    return fig


def fmt(n):
    if n is None or (isinstance(n, float) and np.isnan(n)):
        return "—"
    if abs(n) >= 1_000_000:
        return f"{n/1_000_000:.1f}M"
    if abs(n) >= 1_000:
        return f"{n/1_000:.1f}k"
    return f"{n:.0f}" if float(n).is_integer() else f"{n:.2f}"


# ---------------------------------------------------------------------------
# AI report (Claude API)
# ---------------------------------------------------------------------------
def generate_ai_report(api_key, stat_block):
    prompt = (
        "You are a data analyst writing a short executive report based on aggregated statistics "
        "from a dataset (not raw rows). Here is the data summary as JSON:\n\n"
        f"{json.dumps(stat_block, indent=2, default=str)}\n\n"
        "Write a concise report (150-250 words) with: 1) a one-sentence headline finding, "
        "2) 3-4 key observations grounded in the numbers given, 3) one suggested next step. "
        "Plain prose, no markdown headers, no bullet symbols beyond simple dashes if needed. "
        "Do not invent figures not present in the data."
    )
    resp = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": "claude-sonnet-4-6",
            "max_tokens": 1000,
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()
    return "\n".join(block.get("text", "") for block in data.get("content", [])).strip()


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("Settings")
    api_key = st.text_input(
        "Anthropic API key",
        type="password",
        value=os.environ.get("ANTHROPIC_API_KEY", ""),
        help="Used only for the AI report. Get one at console.anthropic.com. "
             "You can also set ANTHROPIC_API_KEY as an environment variable / Streamlit secret instead.",
    )
    st.markdown("---")
    st.caption("Data is processed in this session only and is not stored.")

uploaded = st.file_uploader("Drop a spreadsheet here", type=["csv", "xlsx", "xls"])

if uploaded:
    try:
        if uploaded.name.endswith(".csv"):
            raw_df = pd.read_csv(uploaded)
        else:
            raw_df = pd.read_excel(uploaded)
    except Exception as e:
        st.error(f"Couldn't read this file: {e}")
        st.stop()

    with st.spinner("Cleaning data..."):
        df, col_types, missing_counts, log = clean_dataset(raw_df)

    usable_cols = [c for c in col_types if col_types[c] != "empty"]

    st.markdown(f"""
    <div class="health-box">
    <span class="mono">📋 DATA HEALTH</span> &nbsp; <b>{len(df)} rows</b> · <b>{len(usable_cols)} usable columns</b>
    </div>
    """, unsafe_allow_html=True)
    for item in log:
        st.markdown(f"- {item}")

    if len(df) == 0:
        st.warning("No usable rows were found in this file. Try a different export.")
        st.stop()

    charts, kpis = build_charts(df, col_types)

    if kpis:
        cols = st.columns(len(kpis))
        for col, k in zip(cols, kpis):
            with col:
                st.markdown(f"""
                <div class="metric-card">
                <div class="mono" style="font-size:11px;color:#7D8694;text-transform:uppercase;">{k['name']}</div>
                <div style="font-size:26px;font-weight:700;">{fmt(k['sum'])}</div>
                <div class="mono" style="font-size:11px;color:#7D8694;">avg {fmt(k['avg'])} · max {fmt(k['max'])}</div>
                </div>
                """, unsafe_allow_html=True)

    if charts:
        chart_cols = st.columns(2)
        for i, (title, fig) in enumerate(charts):
            with chart_cols[i % 2]:
                st.subheader(title)
                st.plotly_chart(style_fig(fig), use_container_width=True)
    else:
        st.info("Not enough structured columns found to build charts automatically.")

    st.markdown("---")
    st.subheader("✨ AI Report")

    if "ai_summary" not in st.session_state:
        st.session_state.ai_summary = ""

    if st.button("Generate report", disabled=not api_key):
        stat_block = {
            "rowCount": len(df),
            "columns": [{"name": c, "type": col_types[c], "missing": missing_counts.get(c, 0)} for c in usable_cols],
            "kpis": kpis,
            "cleaningLog": log,
            "sampleCharts": [{"title": t} for t, _ in charts],
        }
        with st.spinner("Writing report..."):
            try:
                st.session_state.ai_summary = generate_ai_report(api_key, stat_block)
            except Exception as e:
                st.error(f"Couldn't generate the report: {e}")

    if not api_key:
        st.caption("Enter your Anthropic API key in the sidebar to enable AI reports.")

    if st.session_state.ai_summary:
        st.write(st.session_state.ai_summary)

    with st.expander("View cleaned data"):
        st.dataframe(df, use_container_width=True)

else:
    st.info("⬆️ Upload a CSV or Excel file to get started.")
