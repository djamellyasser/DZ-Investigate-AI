# Regulatory source catalog

The [source registry](../configs/regulatory_sources.yaml) records official links, signature and publication evidence, selected gazette page ranges, and pinned hashes where downloads succeeded. The [acquisition reports](../data/regulatory/reports/) list current availability. Whole gazettes are preserved byte for byte. Extraction selects only the target act's reviewed page range.

| Authority | Sources registered | Treatment |
| --- | --- | --- |
| JORADP | Laws 05-01 and 23-09, Regulations 24-03, 25-03 and 25-14, French and Arabic | Official editions. Date and extraction quality determine authoritative eligibility. |
| Banque d’Algérie and CTRF | Instructions 03-2024, 04-2024, 04-2026 and CTRF 02-2023 | Official links registered. Where PDF acquisition or legal dates remain unverified, the source contributes no authoritative historical evidence. |
| MENAFATF/FATF | Algeria Mutual Evaluation Report 2023 | International peer review. Legal status is contextual. |

The remaining priority corpus includes amendments to Law 05-01, implementing decrees, other internal control regulations, guidelines, FATF recommendations and the enhanced follow-up report. Inclusion requires reviewed editions and applicability metadata. Source acquisition uses HTTPS trust validation and an explicit host allowlist. An operator can place the official PDF at its registered filename, with the pinned hash required wherever available.

Official verification references include the [Bank of Algeria regulatory index](https://www.bank-of-algeria.dz/prevention-et-lutte-reglement/), the [instructions index](https://www.bank-of-algeria.dz/controle-interne-et-lutte-anti-blanchiment/), the [CTRF registry](https://ctrf.mf.gov.dz/index.php/fr/textes-legislatifs-et-reglementaires), and the [FATF Algeria evaluation](https://www.fatf-gafi.org/en/publications/Mutualevaluations/mutual-evaluation-of-algeria.html).
