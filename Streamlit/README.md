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

## Acknowledgments

- The **U.S. Food and Drug Administration (FDA)** for making FAERS resources available.
- The open-source Python and Streamlit communities.
- The developers and contributors who support pharmacovigilance research and data-driven medication-safety exploration.
