# Algerian payment statistics

The [source registry](../data/raw/reference_statistics/source_registry.yaml) records the reporting periods, definitions, values, and model uses. The generator makes no network calls. Rounded calibration anchors are explicit in the [dataset configuration](../configs/dataset_config.yaml).

| Source and period | Verified aggregate | Simulation use |
| --- | --- | --- |
| [GIE Monétique TPE activity](https://giemonetique.dz/uploads/2024/ACTIVIT%C3%89_PAIEMENT_SUR_TPE.pdf#page=1), calendar 2024 | 5,579,708 payments totaling 44,563,958,073.88 DZD in the TPE series | Approximate mean sets the 8,000 DZD TPE anchor |
| [GIE Monétique internet activity](https://giemonetique.dz/uploads/2024/ACTIVIT%C3%89_PAIEMENT_SUR_INTERNET.pdf#page=1), calendar 2024 | 19,594,482 payments totaling 51,945,560,351.45 DZD in the internet series. Published mean 2,651.03 DZD | Sets the 2,651 DZD internet anchor and motivates an internet route weight above TPE |
| [Banque d’Algérie annual report, table V.16](https://www.bank-of-algeria.dz/stoodroa/2025/09/Rapport-2024-fr.pdf#page=82), calendar 2024 | 51.821 million ATM withdrawals totaling 694.287 billion DZD. Withdrawals were 82.76% of operations in the report’s card series, including Algérie Poste for withdrawals | Implies an approximate 13,400 DZD ATM anchor and motivates the largest discretionary route weight |
| [UNCTAD e-commerce readiness assessment, Figure 13](https://unctad.org/system/files/official-document/dtlecde2025d3_en.pdf#page=53), calendar 2024 | Approximately 58.5 million mobile operations and 43.6 billion DZD, attributed to [GIE Monétique’s mobile series](https://giemonetique.dz/activite-paiement-par-mobile/) | Sets the approximate 750 DZD mobile anchor. The secondary source uses rounded aggregates |

The source series cover different populations, definitions, and payment rails. Their denominators are kept separate. The simulation uses the official aggregates as anchors and directional context. It does not reproduce national market shares, transaction quantiles, or rates of illicit activity.

Customer mix, income, balances, transfer and bill sizes, acceptance profiles, QR behavior, discretionary route weights, seasonality, and failure and rejection probabilities are configurable assumptions. No verified QR-only distribution was used. The [GIE Monétique statistics portal](https://www.giemonetique.dz/qui-sommes-nous/chiffres) and the [Banque d’Algérie annual reports](https://www.bank-of-algeria.dz/rapports-annuels/) provide additional context.
