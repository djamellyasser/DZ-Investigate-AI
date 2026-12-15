from datetime import timedelta

from faker import Faker
from faker.providers import BaseProvider

from app.data_pipeline.domain import WILAYAS


class AlgerianNames(BaseProvider):
    names = {
        "ar": (
            ("آمال", "ياسين", "سمية", "رياض", "إيمان", "أمين", "نوال", "إلياس", "مريم", "ليلى", "بلال", "منال", "حسام", "نسرين", "أنيس", "ريم"),
            ("بن يحيى", "بوزيد", "عيساوي", "حمادي", "بوقرة", "تلمساني", "شريف", "مقراني", "بن سالم", "عمراني", "بوخاري", "نشاشبي", "سعدي", "قدور", "زروقي", "بن يوسف"),
        ),
        "fr": (
            ("Amel", "Yacine", "Soumia", "Riad", "Imane", "Amine", "Nawal", "Ilyes", "Meriem", "Leïla", "Bilal", "Manel", "Houssam", "Nesrine", "Anis", "Rym"),
            ("Benyahia", "Bouzid", "Aïssaoui", "Hammadi", "Bouguera", "Tlemçani", "Cherif", "Mokrani", "Bensalem", "Amrani", "Boukhari", "Nachechbi", "Saâdi", "Kaddour", "Zerrouki", "Benyoussef"),
        ),
    }

    def algerian_name(self, script):
        first, last = self.names[script]
        return self.random_element(first), self.random_element(last)


def customers(config, rng):
    fake = Faker("fr_FR")
    fake.seed_instance(config.random_seed)
    fake.add_provider(AlgerianNames)
    segments = list(config.segments)
    weights = [config.segments[name].weight for name in segments]
    places = rng.permutation(list(WILAYAS))
    rows = []
    for index in range(config.customers):
        wilaya = places[index] if index < len(places) else rng.choice(places)
        segment_name = rng.choice(segments, p=[w / sum(weights) for w in weights])
        segment = config.segments[segment_name]
        first, last = fake.algerian_name("ar" if rng.random() < config.arabic_name_probability else "fr")
        rows.append(dict(
            customer_id=f"DZ-CUS-{index + 1:06d}", first_name=first, last_name=last,
            age=int(rng.integers(segment.ages[0], segment.ages[1] + 1)), wilaya=str(wilaya),
            municipality=str(rng.choice(WILAYAS[wilaya])), occupation=segment.occupation,
            employment_status=segment.employment_status, customer_type=str(segment_name),
            monthly_income_dzd=int(rng.integers(segment.income_dzd[0], segment.income_dzd[1] + 1)) * 100,
            income_source=segment.income_source,
            registration_date=config.history_start - timedelta(days=int(rng.integers(75, 1800))),
        ))
    return rows
