from datetime import timedelta
from random import Random

from faker import Faker
import numpy as np

from app.data_pipeline.behavior_engine import window
from app.data_pipeline.enrichment import (
    account_profiles, complaint_generator, document_generator, financial_profiles, kyc_generator, scenario_enrichment,
)
from app.data_pipeline.enrichment.provenance import Inputs


def generate(inputs: Inputs, config, phase1_config):
    first, exclusive_end = window(phase1_config)
    start, end = first.date(), exclusive_end.date() - timedelta(days=1)
    if config.as_of_date < end:
        raise ValueError("Enrichment as-of date must cover the entire preserved ledger")
    rng = np.random.default_rng(config.random_seed)

    def stream():
        return Random(int(rng.integers(2**63)))

    faker = Faker("fr_FR")
    faker.seed_instance(config.random_seed)
    kyc = kyc_generator.generate(inputs, config, stream(), faker, start)
    documents = document_generator.generate(inputs, config, stream(), kyc, start)
    operational = {
        "kyc_profiles": kyc,
        "financial_profiles": financial_profiles.generate(inputs, config, kyc, start, end),
        "account_profiles": account_profiles.generate(inputs, config.as_of_date),
        "documents": documents,
        "customer_complaints": complaint_generator.generate(inputs, config, stream(), start),
    }
    return operational, stream()


def cases(original, inputs, operational, config):
    if not config.evaluation.enrich_existing_cases:
        return []
    return scenario_enrichment.generate(original, inputs, operational, config)
