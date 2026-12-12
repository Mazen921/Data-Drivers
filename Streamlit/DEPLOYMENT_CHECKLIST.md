# Deployment checklist

## Before replacing files

1. Create a backup branch or download a copy of the currently deployed repository.
2. Keep the existing `faers_final.csv` (or your existing normalized dataset) unchanged. The upgrade archive does not include your data file.
3. Keep your existing `.streamlit/secrets.toml` out of Git. Do not overwrite it with `secrets.example.toml`.
4. Revoke any Gemini/API key that has appeared in a screenshot, chat, commit, or public log, then create a replacement.

## Files to add or replace

Replace/add these application files from the archive:

- `app.py`
- `faers_data.py`
- `faers_features.py`
- `faers_i18n.py`
- `faers_llm.py`
- `faers_stats.py`
- `requirements.txt`
- `requirements-dev.txt`
- `runtime.txt`
- `.streamlit/config.toml`
- `.streamlit/secrets.example.toml` (template only; not the live Secrets file)
- `.github/workflows/tests.yml`
- `tests/`
- `README.md`

Keep local `.streamlit/secrets.toml`, real API keys, OAuth credentials, datasets, downloaded quarterly files, and private exports out of Git.

## Community Cloud

1. Push the source changes to the branch configured in Streamlit Community Cloud.
2. Confirm the app's main file is `app.py` and the runtime is Python 3.12.
3. In **Manage app → Settings → Secrets**, preserve the actual working credentials and update only the keys/settings you intend to change.
4. For server-side API keys, enable a real access gate (OIDC with an email allowlist, or the documented private shared-password mode). `ALLOWED_EMAILS` by itself does not enable authentication.
5. Set provider-side spending limits. Per-session request limits in the app are not global billing controls.
6. Restart/redeploy the app and check the deployment logs for dependency or runtime errors.

## Post-deployment smoke test

- [ ] Dashboard totals match report-level counts from the loaded dataset.
- [ ] Sidebar navigation opens all 20 sections.
- [ ] Existing Clinical Advisor and two-drug Comparison pages still work.
- [ ] Gemini test connection succeeds, then Ask the Data answers a dataset question.
- [ ] Advanced Signal Explorer shows counts, PRR/ROR, confidence intervals, BH q-values, and IC025.
- [ ] Heatmap, Timeline, Patient Profiles, Multi-Drug Comparison, Network, and Data Quality pages render.
- [ ] FDA label lookup returns sections for a known product and clearly labels phrase matching as a limited cross-reference.
- [ ] Research report downloads and includes data source, period, cohort counts, limitations, and the optional AI interpretation.
- [ ] English and Arabic navigation are checked; add an owner-supplied licensed TTF font to test Arabic PDF export.
- [ ] Test on a phone-sized browser viewport.

## Current feature boundaries

- The watchlist stores state in the current Streamlit session and compares manually captured baselines when a user opens the page. It does not run in the background, persist across sessions, or send email notifications.
- FDA label matching is literal phrase matching, not clinical synonym/MedDRA semantic equivalence. AI summaries are limited to retrieved label text.
- The advanced IC/IC025 estimate is an approximate Dirichlet/normal method. It is not a validated full implementation of WHO-UMC BCPNN or MGPS/EBGM.
- Trends describe submitted reports. They are not incidence trends or changes in underlying patient risk.
- The app was compile- and unit-tested in the build environment. The owner's Streamlit Cloud deployment, API credentials, full dataset, and production browser experience still require the smoke test above.
