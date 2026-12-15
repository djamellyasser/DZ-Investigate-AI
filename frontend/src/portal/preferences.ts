import { createContext, useContext } from 'react'

const french: Record<string, string> = {
  'Overview': 'Vue d’ensemble', 'Dashboard': 'Tableau de bord', 'Alerts': 'Alertes', 'Investigations': 'Enquêtes',
  'Customers': 'Clients', 'Transactions': 'Transactions', 'Financial Graph': 'Graphe financier',
  'Regulatory Intelligence': 'Veille réglementaire', 'Evidence Center': 'Centre de preuves',
  'Document Center': 'Centre documentaire', 'Reports': 'Rapports', 'Audit Trail': 'Journal d’audit',
  'Analytics': 'Indicateurs', 'Settings': 'Paramètres', 'About Us': 'À propos', 'System': 'Système',
  'Operations': 'Opérations', 'Intelligence': 'Renseignement', 'Search workspace': 'Rechercher dans l’espace',
  'Notifications': 'Notifications', 'Sign out': 'Déconnexion', 'Sign in': 'Se connecter', 'Search': 'Rechercher',
  'Status': 'Statut', 'Priority': 'Priorité', 'Category': 'Catégorie', 'Previous': 'Précédent', 'Next': 'Suivant',
  'No records found': 'Aucun résultat', 'Clear filters': 'Réinitialiser les filtres', 'Start investigation': 'Lancer l’enquête',
  'Review report': 'Examiner le rapport', 'Export PDF': 'Exporter le PDF', 'Human review': 'Validation humaine',
  'Customer': 'Client', 'Evidence': 'Preuves', 'Timeline': 'Chronologie', 'Assistant': 'Assistant',
  'Regulations': 'Réglementation', 'Profile': 'Profil', 'Appearance': 'Apparence', 'Language': 'Langue',
  'Light': 'Clair', 'Dark': 'Sombre', 'Close': 'Fermer', 'Retry': 'Réessayer', 'Loading': 'Chargement',
  'Monitoring operations': 'Suivi des opérations', 'Total alerts': 'Total des alertes', 'Open investigations': 'Enquêtes ouvertes',
  'Reviewed investigations': 'Enquêtes validées', 'Completed volume': 'Volume exécuté', 'Recent alerts': 'Alertes récentes',
  'Recent investigations': 'Enquêtes récentes', 'Payment channels': 'Canaux de paiement', 'Transaction activity': 'Activité des transactions',
  'Alert categories': 'Catégories d’alertes', 'Alert priorities': 'Priorités des alertes', 'Investigation activity': 'Activité des enquêtes',
  'Assigned analyst': 'Analyste responsable', 'Created': 'Création', 'Open workspace': 'Ouvrir l’espace',
  'Resume investigation': 'Reprendre l’enquête', 'Verified evidence': 'Preuves vérifiées', 'Missing information': 'Informations manquantes',
  'Alternative hypotheses': 'Hypothèses alternatives', 'Limitations': 'Limites', 'Documents': 'Documents',
  'Accounts': 'Comptes', 'Complaints': 'Réclamations', 'Save draft': 'Enregistrer le brouillon', 'Analyst observations': 'Observations de l’analyste',
  'Review notes': 'Notes de validation', 'Approve report': 'Valider le rapport', 'Request changes': 'Demander des modifications',
  'Investigation Workspace': 'Espace d’enquête', 'Alert details': 'Détails de l’alerte',
  'Document details': 'Détails du document', 'Customer profile': 'Profil du client', 'Customer intelligence': 'Renseignement client',
  'Financial relationships': 'Relations financières', 'Transaction analysis': 'Analyse des transactions',
  'Supporting transactions': 'Transactions justificatives', 'Investigation timeline': 'Chronologie de l’enquête',
  'KYC history': 'Historique KYC', 'KYC documents': 'Documents KYC', 'Financial profiles': 'Profils financiers',
  'Case assistant': 'Assistant d’enquête', 'Agent execution': 'Exécution des agents', 'Tool activity': 'Activité des outils',
  'Execution usage': 'Consommation de l’exécution', 'Report revisions': 'Versions du rapport',
  'Uncertainties and contradictions': 'Incertitudes et contradictions', 'Alert': 'Alerte',
  'Name': 'Nom', 'Occupation': 'Profession', 'Declared income': 'Revenu déclaré',
  'Amount': 'Montant', 'Sender': 'Émetteur', 'Receiver': 'Destinataire', 'Channel': 'Canal',
  'Expiration': 'Expiration', 'Database and regulatory corpus': 'Base de données et corpus réglementaire',
  'Investigation execution limits': 'Limites d’exécution des enquêtes', 'Human-reviewed reports': 'Rapports validés',
  'Demonstration alerts': 'Alertes de démonstration',
  'Platform': 'Plateforme', 'Workflow': 'Processus', 'See how it works': 'Découvrir le processus',
  'Human validation': 'Validation humaine', 'Evidence traceability': 'Traçabilité des preuves',
  'Follow the evidence across every surface.': 'Suivez les preuves tout au long de l’enquête.',
  'Evidence-first AI': 'IA fondée sur les preuves', 'Algerian regulatory intelligence': 'Veille réglementaire algérienne',
  'Human control': 'Contrôle humain', 'From monitoring signal to a reviewable draft.': 'Du signal de surveillance au projet de rapport.',
  'Back to platform': 'Retour à la plateforme', 'Username': 'Identifiant', 'Password': 'Mot de passe',
  'Use your assigned demo credentials to open the investigation desk.': 'Utilisez les identifiants de démonstration fournis pour accéder à l’espace d’enquête.',
  'Every investigation has a source.': 'Chaque enquête a une source.',
  'Connect the alert, the evidence and the analyst’s review in one secure workspace.': 'Retrouvez l’alerte, les preuves et la validation de l’analyste dans un espace sécurisé.',
  'Investigate banking activity with a traceable record of transactions, customer context and Algerian regulations. Every draft stays with an analyst for the final review.': 'Analysez les opérations bancaires à partir de transactions traçables, du contexte client et de la réglementation algérienne. Chaque projet est soumis à la validation d’un analyste.',
  'Inspect source transactions, deterministic calculations and uncertainty alongside each verified observation.': 'Consultez les transactions sources, les calculs déterministes et les incertitudes de chaque observation vérifiée.',
  'Search official French and Arabic sources with original passages, article numbers and historical eligibility.': 'Recherchez dans les sources officielles françaises et arabes, avec les passages originaux, les articles et leur applicabilité historique.',
  'Review a draft at a persisted checkpoint, record analyst observations and export the reviewed version.': 'Reprenez un projet enregistré, ajoutez les observations de l’analyste et exportez la version validée.',
  'From': 'Du', 'Through': 'Au', 'Apply': 'Appliquer', 'Search regulations': 'Rechercher dans la réglementation',
  'Official source': 'Source officielle', 'View PDF': 'Afficher le PDF', 'Verify again': 'Vérifier à nouveau',
  'From financial alerts to explainable investigations.': 'Des alertes financières aux enquêtes explicables.',
}
export type Locale = 'en' | 'fr'
export const Preferences = createContext({
  locale: 'en' as Locale, dark: false, setLocale: (_mode: Locale): void => void _mode, setDark: (_mode: boolean): void => void _mode,
})
export function usePreferences() {
  const preferences = useContext(Preferences)
  const locale = preferences.locale === 'fr' ? 'fr-DZ' : 'en-DZ'
  return {
    ...preferences, t: (key: string) => preferences.locale === 'fr' ? french[key] || key : key,
    money: (value: number) => new Intl.NumberFormat(locale, { style: 'currency', currency: 'DZD', maximumFractionDigits: 2 }).format(value / 100),
    number: (value: number) => new Intl.NumberFormat(locale).format(value),
    date: (value: string, time = false) => value ? new Intl.DateTimeFormat(locale, {
      dateStyle: 'medium', ...(time ? { timeStyle: 'short' } : {}), timeZone: 'Africa/Algiers',
    }).format(new Date(value)) : '—',
  }
}
