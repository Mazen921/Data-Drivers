# FAERS AI Medication Safety & Patient Advisor

A Streamlit pharmacovigilance exploration dashboard for FDA Adverse Event Reporting System (FAERS) data. It provides a clinical-advisor workflow, report-level reaction summaries, PRR/ROR disproportionality screening, AI-assisted question answering, openFDA label lookups, exports, and English/Arabic UI support.

> **Important:** FAERS is a spontaneous-reporting database. A report is not proof of causality, and report counts cannot estimate incidence or an individual's risk because the number of people exposed to a medicine is unknown. This application is an exploratory pharmacovigilance tool, not a diagnosis or treatment system.

## What's changed in this upgrade

- Visitor notes and cohort bookmarks are stored only in the current Streamlit session. They are no longer read from or written to shared JSON files.
- Server-side model and OpenFDA keys are available only after the configured authentication gate passes. In public mode, a visitor must enter their own key in their current session.
- A missing FAERS dataset now produces a clear data-source error; it is never replaced with random records.
- Cached ingestion builds `REPORT_DF`, reaction counts, and drug counts once per data load. The UI renders one selected section rather than executing every tab on each rerun.
- Data, translations, AI-provider calls, and statistics are separated into `faers_data.py`, `faers_i18n.py`, `faers_llm.py`, and `faers_stats.py`. `app.py` remains the Streamlit UI/orchestrator.
- Signal screening adds Benjamini–Hochberg adjusted p-values, an explicitly approximate Bayesian IC/IC025, and Mantel–Haenszel / CMH sensitivity analysis by age group, sex, or report year.
- Ask the Data is a real conversational assistant. It uses the deterministic query engine for counts, can use an LLM to map a natural-language question to exact dataset values, retains recent conversation context, and sends aggregate cohort summaries—not report IDs or raw row-level records—to the selected provider.
- Successful AI replies are cached in the current session (up to 40 recent responses) and reused for identical prompts with the same provider, model, and API key. Cache hits do not consume another provider request.
- Label summaries are grounded in retrieved openFDA label sections and identify the section names used.
- The Ask chart shows co-reported reactions when a reaction is selected, rather than a tautological chart of the selected reaction itself.
- A report-level analytics layer powers the new workspace pages and preserves one-record-per-report denominators.
- New workspace pages include: Safety Dashboard, Advanced Signal Detection Explorer (PRR/ROR, confidence intervals, BH q-values, approximate Bayesian IC025), Drug–Reaction Heatmap, Safety Timeline, Patient Profiles, Multi-Drug Comparison (2–4 drugs), AI Research Reports, session-only Signal Watchlist, Drug–Reaction Network, Data Quality & Coverage Monitor, and a dedicated FDA Drug Label Evidence Explorer with phrase-match cross-reference and optional AI summary.
- The Ask assistant includes suggested investigations and Markdown conversation export. Layout styling is adjusted for smaller screens.
- The signal watchlist evaluates only when a user opens the page and clicks to capture or compare a baseline. It does not run in the background or send notifications.
- The report generator exports a Markdown research report with the cohort definition, observed report counts, reaction and outcome summaries, exploratory signal table, source/period metadata, and limitations. Optional AI text is generated from aggregate results only.
- Unit tests and a GitHub Actions workflow are included for the added analytics module.

## Project structure

```text
.
├── app.py                         # Streamlit UI and application orchestration
├── faers_data.py                  # Data discovery, loading, deduplication and report collapse
├── faers_i18n.py                  # English and Arabic UI strings
├── faers_llm.py                   # Claude, Gemini, OpenAI adapters and request caps
├── faers_stats.py                 # PRR/ROR, BH, approximate IC and MH/CMH functions
├── faers_features.py              # Report-level dashboard, signal explorer and advanced analysis pages
├── faers_final.csv                # Your existing normalized dataset (not included here)
├── data/faers_quarters/           # Optional quarterly CSV or Parquet extracts
├── .streamlit/config.toml         # Non-secret Streamlit configuration
├── .streamlit/secrets.example.toml
├── requirements.txt
├── tests/
└── .github/workflows/tests.yml
```

## Deployment checklist

See [DEPLOYMENT_CHECKLIST.md](DEPLOYMENT_CHECKLIST.md) for safe file replacement, secrets handling, Community Cloud deployment, and post-deployment smoke tests.

## Run locally

Use Python 3.12.

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

python -m pip install -r requirements.txt
streamlit run app.py
```

Keep your existing normalized `faers_final.csv` in the project root. The required columns are `drugname`, `side_effects`, `suspect`, `age_grp_cleaned`, `sex`, `route_cleaned`, and `outcome_severity`. A `primaryid` column is strongly recommended for unique-report calculations. Include `CASEID` and `CASEVERSION` to enable version-level case deduplication.

### Full quarterly data

Put one normalized quarter per file in `data/faers_quarters/`:

- Use only `.parquet` files in that directory, or only `.csv` files.
- Do not mix formats: the loader intentionally rejects mixed folders to prevent duplicate quarter ingestion.
- Parquet is recommended for large quarterly extracts. DuckDB is used to read multiple Parquet files when installed; otherwise pandas reads and concatenates them.
- Record the source, quarter coverage, download date, and preprocessing procedure before describing an analysis as full-coverage FAERS.

The app's statistics are relative to the files actually loaded. A 50,000-row sample is not the complete FAERS database. The quarterly data files are ignored by Git by default to avoid accidentally committing large extracts; to deploy them from the repository, deliberately adjust the `/data/faers_quarters/*` rule and review repository size limits, or use the sidebar uploader / an approved external data store.

## Streamlit Community Cloud deployment

1. Push the project files to your GitHub repository. Keep your existing `faers_final.csv` in the repository if you are using that source; it is not included in this upgrade bundle.
2. In Streamlit Community Cloud, select the repository and set the main file to `app.py`.
3. The included `runtime.txt` requests Python 3.12. Streamlit 1.67.0 is pinned in `requirements.txt`.
4. Open **Manage app → Settings → Secrets** and copy the relevant configuration from `.streamlit/secrets.example.toml`.
5. For Google OIDC, create an OAuth client. Add `https://YOUR-APP-NAME.streamlit.app/oauth2callback` as an authorized redirect URI, then set `redirect_uri`, `cookie_secret`, `client_id`, and `client_secret` in the `[auth]` section.
6. Set `ALLOWED_EMAILS` at the TOML root (outside `[auth]`) to the exact email addresses allowed to sign in. An empty allowlist intentionally denies access to everyone.
7. Add provider keys at the TOML root only if you want authenticated users to use the app owner's API credits. Set provider-side billing alerts and spend limits as well.
8. Commit `.streamlit/config.toml`; never commit `.streamlit/secrets.toml`.

### Authentication choices

**Recommended: OIDC with an email allowlist.** It allows only explicitly approved accounts to use server-side API keys. Streamlit's native `st.login`, `st.user`, and `st.logout` APIs are used.

**Alternative: shared password.** For a small private demo, remove the `[auth]` table from Secrets and set `APP_ACCESS_PASSWORD` at the TOML root. Anyone who knows the shared password can use the authenticated session, so this is weaker than individual OIDC accounts and is not recommended for a public clinical-facing app.

Without either gate, the app runs in public mode and never reads provider keys from server environment variables or Streamlit Secrets. Visitors can supply their own keys in the sidebar; those keys remain in their own Streamlit session.

**Important:** `ALLOWED_EMAILS` alone does not enable authentication. An empty `[auth]` table also does not activate OIDC. To use `GEMINI_API_KEY` from Streamlit Secrets, configure the complete OIDC `[auth]` settings or set `APP_ACCESS_PASSWORD` at the TOML root (before any `[auth]` header). Otherwise, paste a key in the sidebar and explicitly select the matching provider.

## Ask the Data chatbot

1. In the sidebar **AI Settings**, choose the active provider (Claude, Gemini, or OpenAI). The model name is separate from the provider selection.
2. When you paste a provider key into its field, the app automatically selects that provider. You can still change the active provider manually.
3. For new Gemini projects, use `gemini-3.5-flash-lite` or `gemini-3.8-flash`; the app falls back to these models when an older 2.5 model is unavailable to the project.
4. Provide a key in your own session, or sign in through the configured allowlist when the owner has supplied server-side keys.
5. Open **Ask the Data**, use **Test AI connection** to verify the selected provider, then ask a cohort question or a general FAERS/methodology question.
6. The deterministic parser runs first. When it cannot fully map the wording, the selected LLM may propose candidate filters; the app accepts a filter only when it matches an exact value from the loaded dataset (or a validated numeric year/age bound).
7. The model receives your question, recent conversation turns, applied filters, parser warnings, and aggregate counts. It does not receive report IDs or raw patient-level data from the cohort.

The app limits uncached LLM calls to 20 per Streamlit session per calendar day and truncates prompts to 24,000 characters. Up to 40 successful replies are cached in that same session. These are per-session guardrails, **not** a global billing quota: a visitor can start a new session. Use the identity allowlist and provider-side budget limits for real deployments.

Do not enter names, record IDs, contact details, or private health information in the chat or notes. The question text itself is sent to the selected AI provider when AI is enabled. Review that provider's data handling terms before enabling the feature for other users.

## Statistical methods and interpretation

- **Report unit:** reaction/outcome counts are collapsed by `primaryid`. The loaded data can still contain multiple drug rows per report.
- **Case versions:** when `CASEID` and `CASEVERSION` are present, only the highest numeric case version per known `CASEID` is retained before the primary-ID/drug/suspect duplicate pass. Rows without `CASEID` are retained unchanged. If the fields are absent, version-level deduplication cannot be performed.
- **PRR:** `(a / (a+b)) / (c / (c+d))`.
- **ROR:** `(a × d) / (b × c)` with a log-scale 95% confidence interval.
- **Zero-cell handling:** add 0.5 to all four cells only when any cell is zero.
- **Signal flag:** the existing Evans-style screen (`a ≥ 3`, `PRR ≥ 2`, `χ² ≥ 4`) is retained as a screening threshold, not a causal conclusion.
- **Multiplicity:** Pearson chi-square p-values are adjusted using Benjamini–Hochberg across all observed reactions in the comparison universe.
- **Shrinkage:** IC/IC025 is an approximate Dirichlet-prior / normal-posterior measure. It is explicitly **not** a full WHO-UMC BCPNN implementation and is not EBGM/MGPS.
- **Stratification:** MH common odds ratios and CMH tests are exploratory sensitivity analyses for one recorded factor at a time: age group, sex, or report year.

The application still does not estimate incidence, absolute risk, causal effects, or patient-level probabilities. Spontaneous reports have under-reporting, stimulated reporting, duplicate cases, missing values, co-medication and indication confounding. Interpret signals as hypotheses requiring expert review.

## Arabic PDF export

Arabic PDF shaping requires the Python packages already pinned in `requirements.txt` and an owner-supplied Unicode TrueType font. Place either `fonts/Amiri-Regular.ttf` or `fonts/Tajawal-Regular.ttf` in the project. Font files are intentionally not included in this bundle; confirm the font's license and distribution terms yourself. If the font is absent, PDF output falls back to Latin-1-safe English text rather than producing a broken Arabic PDF.

## Tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

GitHub Actions runs compilation and the unit tests on pushes and pull requests.
