# Do Anomalies Follow the Analysts?
### MiFID II, Information Frictions, and Where Multi-Factor Returns Survive on Euronext, 2010-2025

Pre-registered empirical study by Gaspard van Pée (secondary-school student, Belgium).

**Status: frozen.** This repository holds the pre-registration as frozen on 13 December 2026 (tag `gel-2026-12-13`): protocol V5.15 and variable dictionary V1.0, with the version journal. It is registered on OSF Registries under DOI [10.17605/OSF.IO/GQZKT](https://doi.org/10.17605/OSF.IO/GQZKT). The frozen state is commit `c4c060d` of the public repository, tagged `gel-2026-12-13`; the commits that follow it record the DOI (entry 38 of the version journal) and correct one line of the extraction script before its first run (entry 39). No data had been extracted or analysed at the time of the freeze. The protocol was reviewed by Professor Mikael Petitjean (UCLouvain) in three rounds (3 September, 24 November and 7 December 2026); the responses to his reviews are set out in the two correspondence tables and, for the last round, in entry 36 of the version journal.

The documents are written in French; a two-page summary is provided in English.

## Contents

```
1_Protocole/
  Protocole_detaille.md / .pdf        full protocol, V5.15 (28 pages)
  Protocole_resume_EN.md / .pdf       two-page summary in English
  Protocole_resume_FR.md / .pdf       two-page summary in French
2_Methodologie/
  Dictionnaire_variables.md / .pdf    variable dictionary, V1.0 (25 pages, 45 rules first set there)
  Journal_des_versions.md             every change of rule, with its reason and date
  Correspondance_audit_V5_12.md / .pdf          response to the review of 3 September 2026
  Correspondance_retour_2026-11-24.md / .pdf    response to the review of 24 November 2026
outils/
  build_pdf.py                        rebuilds the PDFs from the Markdown sources
  wrds/                               script that extracts analyst coverage from I/B/E/S through WRDS (counts only)
```

The Markdown files are the reference; the PDFs are generated from them. The working repository, with its full history since 25 August 2026, is private and available on request.

## Research question

A pre-specified, non-optimised multi-factor score (quality, value, momentum, investment, in percentile ranks) is used as a standardised instrument, not as the contribution. Three hypotheses:

- **H1 (size).** Is the net-of-costs Q1−Q5 spread larger among small caps than among large caps, within the same Euronext universe? This contrast is the single primary estimand.
- **H2 (analyst coverage).** Does the signal strengthen as residual analyst coverage falls, at comparable size (Hong, Lim and Stein, 2000)? Correlational, but the best-powered mechanism test.
- **H3 (natural experiment).** Do the signal's returns move when regulation removes analysts (MiFID II unbundling, 2018) and allows them back (the 2022 "Quick Fix")? The first stage, whether coverage actually changed, is reported before any return regression, with decision rules written in advance.

A power section gives the minimum detectable effect of each test before any result is opened, and a pre-declared attrition table shows how much of the spread survives survivorship correction, publication lags, tradability filters, costs, factor controls and a one-shot historical holdout (2020-2025).

## Data and reproducibility

Prices, fundamentals and analyst estimates come from LSEG Workspace, Bloomberg and I/B/E/S. These are licensed data and are not redistributed; the code, the variable dictionary, the universe-construction rules, the list of ISINs and aggregate results will be. A negative or non-significant result will be published as such.

To rebuild a PDF: `python3 outils/build_pdf.py <file>.md <file>.pdf` (add `--compact` for the two-page summaries). Requires `markdown` and `weasyprint`.

## Contact

gaspard.van.pee@hotmail.com
