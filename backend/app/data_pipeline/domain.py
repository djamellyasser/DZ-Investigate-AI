from dataclasses import dataclass

WILAYAS = {
    "Alger": ("Alger Centre", "Kouba"), "Oran": ("Oran", "Bir El Djir"),
    "Constantine": ("Constantine", "El Khroub"), "Saida": ("Saïda", "Aïn El Hadjar"),
    "Sidi Bel Abbès": ("Sidi Bel Abbès", "Tessala"), "Tlemcen": ("Tlemcen", "Mansourah"),
    "Blida": ("Blida", "Boufarik"), "Sétif": ("Sétif", "El Eulma"),
    "Annaba": ("Annaba", "El Bouni"), "Béjaïa": ("Béjaïa", "Akbou"),
    "Batna": ("Batna", "Barika"), "Ouargla": ("Ouargla", "Rouissat"),
    "Tizi Ouzou": ("Tizi Ouzou", "Draâ Ben Khedda"),
    "Mostaganem": ("Mostaganem", "Mazagran"), "Mascara": ("Mascara", "Tighennif"),
}
CATEGORIES = (
    "Supermarkets", "Restaurants", "Pharmacies", "Electronics", "Transportation",
    "Telecommunications", "Clothing", "Construction", "Online commerce", "Utility services",
)
UTILITY_CATEGORIES = {"Utility services", "Telecommunications"}
INSTITUTION_TYPES = ("Commercial bank", "Public-style bank", "Private-style bank", "Postal financial institution")
ACCOUNT_TYPES = ("Current account", "Savings account", "Business account", "Postal current account")
SOURCE = "synthetic:dz-banksim"
LOCAL_ZONE = "Africa/Algiers"
STATUSES = {"completed", "failed", "rejected"}


@dataclass(frozen=True)
class Route:
    purpose: str
    channel: str
    topology: str
    instrument: str
    french: str
    arabic: str


ROUTES = {
    "salary": Route("Salary payment", "Bank transfer", "incoming", "Account transfer", "Versement du salaire", "تحويل الراتب"),
    "income": Route("Income payment", "Bank transfer", "incoming", "Account transfer", "Revenu mensuel", "دخل شهري"),
    "business_revenue": Route("Business revenue", "Bank transfer", "incoming", "Account transfer", "Recette professionnelle", "إيراد مهني"),
    "operating": Route("Business operating expense", "Bank transfer", "outgoing", "Account transfer", "Règlement fournisseur", "تسوية مورد"),
    "transfer": Route("Bank transfer", "Bank transfer", "internal", "Account transfer", "Virement personnel", "تحويل شخصي"),
    "mobile": Route("Mobile payment", "Mobile", "internal", "Mobile wallet", "Paiement mobile", "دفع عبر الهاتف"),
    "tpe": Route("Card payment", "TPE", "merchant", "Issuer card", "Achat en magasin", "شراء من متجر"),
    "internet": Route("Merchant payment", "Internet", "merchant", "Issuer card", "Achat en ligne", "شراء عبر الإنترنت"),
    "qr": Route("Merchant payment", "QR", "merchant", "Mobile wallet", "Paiement par QR", "دفع بالرمز"),
    "atm": Route("ATM withdrawal", "ATM", "outgoing", "Issuer card", "Retrait d’espèces", "سحب نقدي"),
    "cash": Route("Cash deposit", "Branch", "incoming", "Cash", "Dépôt d’espèces", "إيداع نقدي"),
    "bill": Route("Bill payment", "Internet", "bill", "Issuer card", "Règlement de facture", "دفع فاتورة"),
}
OPTIONAL_ROUTES = ("transfer", "mobile", "tpe", "internet", "qr", "atm", "cash", "bill")
ROUTE_BY_FIELDS = {(r.purpose, r.channel): r for r in ROUTES.values()}


def instrument_for(route: Route, institution_type: str) -> str:
    if route.instrument == "Issuer card":
        return "Edahabia" if institution_type == "Postal financial institution" else "CIB"
    return route.instrument


def supports_account(account_type: str, channel: str) -> bool:
    return account_type != "Savings account" or channel in {"Bank transfer", "Branch"}
