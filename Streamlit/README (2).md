# FAERS AI Medication Safety Advisor

An interactive Streamlit application for exploring and analyzing drug-safety reports from the **FDA Adverse Event Reporting System (FAERS)**. The project brings pharmacovigilance data, statistical signal-detection methods, visual analytics, and AI-assisted exploration together in one interface.

The application is intended to support learning, research, and exploratory safety analysis. It is not a substitute for clinical judgment, regulatory review, or professional medical advice.

## Overview

FAERS contains reports of adverse events and medication-related problems submitted to the FDA by consumers, healthcare professionals, and other sources. These reports can help identify potential safety signals, but they do not establish that a medicine caused an event.

This application provides an accessible way to explore report patterns, compare medicines, examine event trends, and review supporting information. Its interactive interface is designed to make complex pharmacovigilance concepts easier to investigate.

## Main Features

- **Safety dashboard:** Summary indicators and visual overviews of the available report data.
- **Drug exploration and comparison:** Explore medicines and compare their reported adverse-event patterns.
- **Clinical analysis tools:** Review report characteristics and statistical measures used in pharmacovigilance signal detection, including PRR, ROR, and chi-square where applicable.
- **Safety trends:** Examine how report volumes change across available reporting periods.
- **Adverse-event exploration:** Investigate reported reactions, outcomes, and other report attributes.
- **Interactive visualizations:** Use charts, filters, and other visual tools to explore the dataset.
- **AI-assisted research:** Ask natural-language questions and generate summaries to support exploratory analysis, when an AI provider is configured.
- **Evidence and drug information:** Review available supporting drug information and evidence within the application.
- **Bilingual interface:** English and Arabic language support, including right-to-left presentation for Arabic.
- **Data export:** Export supported analytical results for further review.

*The availability of individual views and tools may depend on the current application configuration and the data loaded.*

## Technology Stack

The project is built around the following technologies:

- **Python** for data processing and application logic.
- **Streamlit** for the interactive web application.
- **Pandas and NumPy** for data manipulation and numerical operations.
- **Plotly** for interactive data visualizations.
- **Pharmacovigilance statistics** for exploratory signal-detection analysis.
- **AI provider APIs** for optional natural-language assistance and summarization.

## Data Source

The application is designed to work with FDA FAERS data. FAERS is a spontaneous-reporting system, and its records have important limitations:

- A report describes a suspected adverse event; it does not prove that a medicine caused the event.
- Reports may be incomplete, duplicated, or updated over time.
- A single report may mention multiple medicines and multiple reactions.
- Reporting volume can be influenced by factors unrelated to the underlying risk, such as media attention, market exposure, and reporting practices.
- Report counts should not be interpreted as incidence rates or as a direct measure of medication risk.

Always consult the original FDA documentation and relevant clinical or regulatory sources when interpreting findings.

## Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/<your-username>/<your-repository>.git
cd <your-repository>
```

Replace the placeholders with the repository's actual GitHub username and repository name.

### 2. Create and activate a virtual environment

**Windows (PowerShell):**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

If the repository includes a `requirements.txt` file:

```bash
pip install -r requirements.txt
```

### 4. Add the required data

Place the FAERS dataset in the location and filename expected by the application. Check the repository's data-loading configuration and documentation before renaming or moving data files.

Do not commit sensitive, confidential, or otherwise restricted data to a public repository.

### 5. Configure optional AI services

AI-assisted features may require an API key from a supported provider. Configure credentials through Streamlit secrets or environment variables, according to the application's configuration.

For Streamlit Community Cloud, add secrets through the app's **Settings → Secrets** page. Keep API keys private:

- Never hard-code API keys in Python files.
- Never commit secrets or `.env` files to GitHub.
- Use the minimum permissions and spending limits available from the provider.
- Restrict access to the deployed application when it exposes paid API-backed features.

### 6. Run the application

```bash
streamlit run app.py
```

Streamlit will display a local URL in the terminal. Open that URL in your browser to use the application.

## Deployment

The application can be deployed using **Streamlit Community Cloud**:

1. Push the project to a GitHub repository.
2. Sign in to Streamlit Community Cloud and connect your GitHub account.
3. Create a new app and select the repository and branch.
4. Set `app.py` as the application entry point.
5. Configure required secrets in the app settings.
6. Deploy the application and review the deployment logs if any issue occurs.

Make sure the required data files and dependencies are available in the deployed environment. Large datasets may require an appropriate storage or hosting strategy.

## Repository Structure

The exact structure may evolve as the project develops. A typical layout includes:

```text
project/
├── app.py                 # Streamlit application entry point
├── faers_features.py      # Application features and analytical components
├── faers_i18n.py          # Language and translation resources
├── faers_llm.py           # Optional AI integration
├── faers_data.py          # Data loading and preparation (if present)
├── faers_stats.py         # Statistical analysis (if present)
├── requirements.txt       # Python dependencies
├── .streamlit/
│   └── config.toml        # Streamlit configuration (if present)
├── faers_final.csv        # FAERS dataset (if included locally)
└── README.md
```

This is an illustrative overview, not a guarantee that every listed file is present in every version. Refer to the repository itself for the current file structure.

## Responsible Interpretation

This application is intended for **exploratory pharmacovigilance and educational use**.

- Statistical disproportionality measures identify reporting patterns, not confirmed causal relationships.
- A higher number of reports does not necessarily mean a medicine is less safe.
- Comparisons should account for data quality, report completeness, exposure, confounding, and other limitations.
- AI-generated summaries may be incomplete or inaccurate and should be independently verified.
- Do not use the application as the sole basis for diagnosis, treatment, prescribing, or other clinical decisions.

## Contributing

Contributions, suggestions, and issue reports are welcome. When proposing changes:

1. Describe the problem or enhancement clearly.
2. Keep changes focused and maintainable.
3. Test the application locally before submitting a pull request.
4. Do not include API keys, private credentials, or restricted data in commits.

## License

Add the license that applies to this repository and its code. The FAERS data source may have separate terms, notices, and usage conditions; review those independently before redistributing data.

## Acknowledgments

- The **U.S. Food and Drug Administration (FDA)** for making FAERS resources available.
- The open-source Python and Streamlit communities.
- The developers and contributors who support pharmacovigilance research and data-driven medication-safety exploration.
