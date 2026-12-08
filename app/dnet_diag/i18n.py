"""Traduction de l'interface: le français est la langue source, l'anglais est un dictionnaire.

`tr("Texte français")` retourne l'anglais si la langue active est « en » et qu'une traduction
existe; sinon le texte français tel quel (une phrase non traduite reste donc lisible).
Phase 1: menus, barre d'outils et onglets; le reste de l'interface est encore en français.
"""
from __future__ import annotations

LANGUAGES = {"fr": "Français", "en": "English"}
_lang = "fr"

EN = {
    # --- menus
    "Fichier": "File", "Édition": "Edit", "Affichage": "View", "Connexion": "Connection",
    "Options": "Options", "Aide": "Help",
    "Nouveau site…": "New site…", "Nouveau dossier…": "New folder…",
    "Importer les réglages d'un site…": "Import site settings…",
    "Exporter les réglages de ce site…": "Export this site's settings…",
    "Exporter": "Export", "Journal des fautes (CSV)…": "Fault log (CSV)…", "Compteurs (CSV)…": "Counters (CSV)…",
    "Événements de la session (CSV)…": "Session events (CSV)…",
    "Statistiques par noeud (CSV)…": "Per-node statistics (CSV)…",
    "Historique du site (CSV)…": "Site history (CSV)…",
    "Tout exporter en CSV dans un dossier…": "Export everything as CSV to a folder…",
    "Rapport PDF…": "PDF report…", "Sauvegarder tous les sites…": "Back up all sites…",
    "Restaurer une sauvegarde…": "Restore a backup…",
    "Ouvrir le dossier des sauvegardes automatiques": "Open the automatic backups folder",
    "Quitter": "Exit",
    "Copier le résumé": "Copy summary", "Ajouter une note d'intervention…": "Add a service note…",
    "Enregistrer l'état actuel (visite)…": "Save current state (visit)…",
    "Renommer…": "Rename…", "Déplacer vers…": "Move to…", "Supprimer…": "Delete…",
    "Rechercher un site": "Search sites", "Réglages du site…": "Site settings…",
    "Panneau des sites": "Sites panel", "Thème sombre": "Dark theme", "Onglet": "Tab",
    "Vider les événements de la session": "Clear session events",
    "Connecter": "Connect", "Déconnecter": "Disconnect",
    "Remettre les compteurs à zéro…": "Reset counters…", "Réglages de connexion…": "Connection settings…",
    "Alerte sonore à chaque nouvelle faute": "Sound alert on each new fault",
    "Faire clignoter la barre des tâches à une nouvelle faute": "Flash the taskbar on a new fault",
    "Empêcher la mise en veille du PC pendant la connexion": "Keep the PC awake while connected",
    "Autoriser la remise à zéro des compteurs (ce site)": "Allow resetting counters (this site)",
    "Vérifier les mises à jour au démarrage": "Check for updates at startup",
    "Inclure les préversions": "Include pre-releases",
    "Mon entreprise (rapports PDF)…": "My company (PDF reports)…", "Langue": "Language",
    "Guide d'installation du standard automate": "PLC standard installation guide",
    "Notes de version": "Release notes", "Signaler un problème": "Report a problem",
    "Rechercher les mises à jour…": "Check for updates…",
    "Copier les infos de support": "Copy support info", "Ouvrir le dossier des journaux": "Open the logs folder",
    "À propos de": "About",
    # --- barre d'outils et onglets
    "Réglages…": "Settings…", "Remise à zéro": "Reset", "Rapport PDF": "PDF report",
    "Noeuds": "Nodes", "Réseau": "Network", "Journal": "Log", "Session": "Session",
    "Statistiques": "Statistics", "Historique": "History", "Diagnostic": "Diagnostics",
    "Scanner": "Scanner", "Codes": "Codes",
    "● Non connecté": "● Not connected",
}


def set_language(lang: str) -> str:
    global _lang
    _lang = lang if lang in LANGUAGES else "fr"
    return _lang


def language() -> str:
    return _lang


def tr(text: str) -> str:
    return EN.get(text, text) if _lang == "en" else text
