# Instrument — Automatic Data Dashboard

Upload a CSV/Excel file, get it auto-cleaned, auto-charted, and summarized by Claude.

## What it does

- **Cleans messy data**: trims whitespace, standardizes/deduplicates headers, drops empty/duplicate rows, strips `$`/`%`/commas from numbers, infers column types.
- **Auto-builds charts**: KPI cards for numeric columns, line charts for date+numeric pairs, bar/pie charts for categorical breakdowns.
- **AI report**: sends aggregated stats (not raw rows) to the Claude API and writes a short written report.

## Run locally

```bash
git clone <your-repo-url>
cd <your-repo>
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Then open the local URL Streamlit prints (usually `http://localhost:8501`).

## Setting your Anthropic API key

You have three options, pick one:

1. **In the app sidebar** — paste it directly into the "Anthropic API key" field each session (simplest for local testing).
2. **Environment variable**:
   ```bash
   export ANTHROPIC_API_KEY="sk-ant-..."
   streamlit run streamlit_app.py
   ```
3. **Streamlit secrets** (recommended for deployment) — create `.streamlit/secrets.toml`:
   ```toml
   ANTHROPIC_API_KEY = "sk-ant-..."
   ```
   Then change the sidebar default in `streamlit_app.py` from `os.environ.get(...)` to `st.secrets.get("ANTHROPIC_API_KEY", "")`.

Get a key at https://console.anthropic.com.

## Deploy

### Streamlit Community Cloud
1. Push this repo to GitHub.
2. Go to https://share.streamlit.io, connect the repo, set `streamlit_app.py` as the entry point.
3. In the app's "Secrets" settings, add `ANTHROPIC_API_KEY = "sk-ant-..."`.

### Git setup from scratch
```bash
git init
git add .
git commit -m "Initial commit: auto dashboard generator"
git branch -M main
git remote add origin <your-repo-url>
git push -u origin main
```

Add a `.gitignore` with:
```
.streamlit/secrets.toml
__pycache__/
*.pyc
.venv/
```
(so you never commit your API key by accident).

## Files

- `streamlit_app.py` — the whole app
- `requirements.txt` — Python dependencies
- `README.md` — this file
