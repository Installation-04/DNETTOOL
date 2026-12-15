"""Traduction de l'interface: le français est la langue source, l'anglais est un dictionnaire.

`tr("Texte français")` retourne l'anglais si la langue active est « en » et qu'une traduction
existe; sinon le texte français tel quel (une phrase non traduite reste donc lisible).
Phases 1-2: menus, barre d'outils, onglets, réglages, dialogues et libellés fixes; les tableaux et messages calculés restent en français.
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

EN.update({
    'Général': 'General',
    'Client :': 'Customer:',
    'Site / ligne :': 'Site / line:',
    'Notes du site :': 'Site notes:',
    'Local, contacts, particularités du réseau… Ces notes sont imprimées dans le rapport PDF.': 'Room, contacts, network specifics… These notes are printed in the PDF report.',
    'Type :': 'Type:',
    'Ethernet (EtherNet/IP)': 'Ethernet (EtherNet/IP)',
    'Série (RS-232, DF1)': 'Serial (RS-232, DF1)',
    'Ethernet': 'Ethernet',
    'Adresse IP :': 'IP address:',
    'Slot de la CPU :': 'CPU slot:',
    'vide = CompactLogix (adresse seule); un nombre = ControlLogix (ex. 0)': 'empty = CompactLogix (address only); a number = ControlLogix (e.g. 0)',
    'Série': 'Serial',
    'Port :': 'Port:',
    'Actualiser': 'Refresh',
    'Baud rate / parité :': 'Baud rate / parity:',
    'Automate': 'PLC',
    'Scanner :': 'Scanner:',
    "Local:1 ou le nom d'un module distant (ex. SDN_Remote)": 'Local:1 or the name of a remote module (e.g. SDN_Remote)',
    'Programme :': 'Program:',
    'vide = tags de contrôleur; sinon ex. MainProgram': 'empty = controller tags; otherwise e.g. MainProgram',
    'Intervalle (ms) :': 'Interval (ms):',
    'Noeuds à afficher :': 'Nodes to display:',
    'Remplir depuis le réseau': 'Fill from the network',
    'ex. 3, 16, 20-24 (vide = automatique: tous les noeuds que le scanner voit)': 'e.g. 3, 16, 20-24 (empty = automatic: every node the scanner sees)',
    'Noms et descriptions (un noeud par ligne) :': 'Names and descriptions (one node per line):',
    'Format :  16 = VFD convoyeur 2 | PowerFlex 525, moteur 5 HP, local B': 'Format:  16 = Conveyor 2 VFD | PowerFlex 525, 5 HP motor, room B',
    'Importer un fichier EDS…': 'Import an EDS file…',
    "Autoriser la remise à zéro des compteurs (écriture dans l'automate)": 'Allow resetting counters (writes to the PLC)',
    "Disponible par défaut; la remise à zéro demande toujours une confirmation. Décocher pour garder l'outil en lecture seule chez ce client.": "Enabled by default; resetting always asks for confirmation. Uncheck to keep the tool read-only at this customer's.",
    "Pour laisser le portable branché la nuit et attraper une faute intermittente (Windows; l'écran peut s'éteindre).": 'To leave the laptop connected overnight and catch an intermittent fault (Windows; the screen may turn off).',
    'Appliquer': 'Apply',
    'Annuler': 'Cancel',
    'OK': 'OK',
    'Importer un fichier EDS': 'Import an EDS file',
    'Importer un EDS': 'Import an EDS',
    'Adresse invalide: entrer un nombre de 0 à 63.': 'Invalid address: enter a number from 0 to 63.',
    'Réglages appliqués et mémorisés pour ce site.': 'Settings applied and saved for this site.',
    'EDS: {e}': 'EDS: {e}',
    '{name}\nPour quelle adresse (0 à 63) ?': '{name}\nFor which address (0 to 63)?',
    'Adresse {mac} hors de 0 à 63.': 'Address {mac} is outside 0 to 63.',
    "Noeud {mac}: « {name} » importé depuis l'EDS. Vérifier puis OK.": 'Node {mac}: “{name}” imported from the EDS. Check, then OK.',
    '{n} port détecté. Tu peux aussi taper le nom du port.': '{n} port detected. You can also type the port name.',
    '{n} ports détectés. Tu peux aussi taper le nom du port.': '{n} ports detected. You can also type the port name.',
    "Aucun port série détecté: brancher l'adaptateur USB-série puis « Actualiser ».": 'No serial port detected: plug in the USB-serial adapter, then click “Refresh”.',
    'Ces informations apparaissent en haut et en bas des rapports PDF.': 'This information appears at the top and bottom of the PDF reports.',
    "Nom de l'entreprise": 'Company name',
    'Coordonnées (adresse, téléphone, courriel)': 'Contact details (address, phone, email)',
    'Logo': 'Logo',
    'Retirer': 'Remove',
    'Choisir…': 'Choose…',
    'Choisir le logo': 'Choose the logo',
    'Vérification en cours…': 'Checking…',
    'Fermer': 'Close',
    'Voir sur GitHub': 'View on GitHub',
    'Réessayer': 'Retry',
    'Télécharger': 'Download',
    'Installer maintenant': 'Install now',
    'Ouvrir le dossier': 'Open folder',
    'Annuler le téléchargement': 'Cancel download',
    'Nouveautés de cette version :': "What's new in this version:",
    'Téléchargement annulé.': 'Download cancelled.',
    '{app} — version installée : {v}': '{app} — installed version: {v}',
    'Impossible de vérifier les mises à jour.\n{err}': 'Unable to check for updates.\n{err}',
    ' (dernière version publiée : {tag})': ' (latest published version: {tag})',
    'Vous utilisez la dernière version de {app}.{last}': 'You are running the latest version of {app}.{last}',
    ' — publiée le {d}': ' — published {d}',
    ' (préversion)': ' (pre-release)',
    'Une nouvelle version est disponible : {tag}{kind}{date}{size}.': 'A new version is available: {tag}{kind}{date}{size}.',
    'Téléchargement de {name}…': 'Downloading {name}…',
    'Téléchargement… {done} sur {total}': 'Downloading… {done} of {total}',
    'Téléchargé et vérifié (somme SHA-256 correcte) :\n{path}': 'Downloaded and verified (SHA-256 checksum correct):\n{path}',
    'Échec : {err}': 'Failed: {err}',
    "Impossible de lancer l'installateur : {e}": 'Unable to start the installer: {e}',
    'À propos de {app}': 'About {app}',
    'Version {v}': 'Version {v}',
    'Diagnostic DeviceNet pour automates Logix\n(scanner 1769-SDN/B), par EtherNet/IP ou série DF1.': 'DeviceNet diagnostics for Logix PLCs\n(1769-SDN/B scanner), over EtherNet/IP or DF1 serial.',
    'Licence MIT — © Les contributeurs de DNET Tool': 'MIT License — © The DNET Tool contributors',
    'Copier les informations': 'Copy information',
    'Dossier des données': 'Data folder',
    'Aucune faute sur cette période.': 'No faults in this period.',
    'NON CONNECTÉ': 'NOT CONNECTED',
    'Scanner : —': 'Scanner: —',
    'Scanner : {s}': 'Scanner: {s}',
    'Scanner : {s} (dernier état connu)': 'Scanner: {s} (last known state)',
    'Nouvel essai en cours…': 'Retrying…',
    'Données périmées — reconnexion en cours…': 'Stale data — reconnecting…',
    '● Connecté  ·  {ms} ms  ·  {ver}': '● Connected  ·  {ms} ms  ·  {ver}',
    'Seulement les noeuds en défaut': 'Faulted nodes only',
    'Cliquer sur un noeud pour voir la cause probable et les actions recommandées.': 'Click a node to see the probable cause and recommended actions.',
    'Filtrer par noeud :': 'Filter by node:',
    'Vider': 'Clear',
    'Tendance:': 'Trend:',
    "Enregistrer l'état actuel (visite)": 'Save current state (visit)',
    'Ajouter une note': 'Add a note',
    'Joindre un fichier…': 'Attach a file…',
    'Pièces jointes ▾': 'Attachments ▾',
    'Supprimer': 'Delete',
    "Pistes à vérifier sur place, déduites de l'état du réseau. Ce ne sont pas des conclusions.": 'Leads to check on site, inferred from the network state. These are not conclusions.',
    'Rechercher :': 'Search:',
    'code ou mot-clé (ex. 78, bus-off, alimentation)': 'code or keyword (e.g. 78, bus-off, power supply)',
    'Sites': 'Sites',
    'Chercher :': 'Search:',
    'Nouveau dossier': 'New folder',
    'Nouveau site': 'New site',
    'Choisir le dossier de destination :': 'Choose the destination folder:',
    '(racine)': '(root)',
    'Déplacer ici': 'Move here',
    'Sauvegarder tous les sites': 'Back up all sites',
    'Restaurer une sauvegarde': 'Restore a backup',
    "Importer les réglages d'un site (fichier .json)": "Import a site's settings (.json file)",
    'Exporter les réglages de ce site': "Export this site's settings",
    'Automate :': 'PLC:',
    'Automate (IP) :': 'PLC (IP):',
    'Port série ({baud} bauds) :': 'Serial port ({baud} baud):',
    '● Connexion en cours…': '● Connecting…',
    '● Connexion perdue — reconnexion automatique…': '● Connection lost — reconnecting automatically…',
    '● Connexion impossible — nouvel essai automatique…': '● Connection failed — retrying automatically…',
    "Connecter l'automate pour voir le réseau": 'Connect to the PLC to see the network',
    'Disponible pour un site enregistré (choisir ou créer un site dans le panneau des sites).': 'Available for a saved site (choose or create a site in the sites panel).',
    'Joindre à la note': 'Attach to the note',
    'Nom du noeud :': 'Node name:',
    'Enregistrer': 'Save',
    'Description / équipement :': 'Description / equipment:',
    'Dossier où créer les fichiers CSV': 'Folder where the CSV files are created',
    'Noeud {mac}{nm}': 'Node {mac}{nm}',
    'Ouvrir {name} ({size})': 'Open {name} ({size})',
    'Retirer {name}…': 'Remove {name}…',
    '● Mise à jour disponible : {tag}…': '● Update available: {tag}…',
    'Chaque case est une adresse DeviceNet (MAC ID 0 à 63). Rouge: en défaut · Orange: avertissement · Vert: OK · Gris: absent · Bleu: scanner. Cliquer une case pour le détail.': 'Each square is a DeviceNet address (MAC ID 0 to 63). Red: faulted · Orange: warning · Green: OK · Gray: absent · Blue: scanner. Click a square for details.',
    "Ce qui change pendant la connexion, gardé d'une fois à l'autre pour chaque site: laisse le portable branché pour attraper une faute intermittente. Les heures « PC » viennent du portable.": 'What changes while connected, kept from one visit to the next for each site: leave the laptop plugged in to catch an intermittent fault. “PC” times come from the laptop.',
    'Fautes comptées depuis le dernier reset; durées calculées sur les fautes terminées du journal (heures non fiables exclues).': 'Faults counted since the last reset; durations computed from the completed faults in the log (unreliable timestamps excluded).',
    "Notes d'intervention et visites de ce site. Une « visite » garde une photo de l'état et des compteurs: l'onglet Statistiques montre ensuite l'écart.": 'Service notes and visits for this site. A “visit” keeps a snapshot of the state and counters; the Statistics tab then shows the difference.',
    # --- phase 3: en-têtes de tableaux et libellés d'état
    '#': '#',
    'Apparition': 'Appeared',
    'Au journal': 'In log',
    'Catégorie': 'Category',
    'Code': 'Code',
    'Contenu': 'Content',
    'Date': 'Date',
    'Depuis la visite': 'Since visit',
    'Dernière faute': 'Last fault',
    'Description': 'Description',
    'Description du code': 'Code description',
    'Disparition': 'Cleared',
    'Durée': 'Duration',
    'Durée faute active': 'Active fault duration',
    'Durée moyenne': 'Average duration',
    'Durée totale': 'Total duration',
    'Explication': 'Explanation',
    'Fautes': 'Faults',
    'Gravité': 'Severity',
    'Heure': 'Time',
    'MAC ID': 'MAC ID',
    'Noeud': 'Node',
    'Nom': 'Name',
    'Répartition': 'Distribution',
    'Source': 'Source',
    'Titre': 'Title',
    'Type': 'Type',
    'Valeur': 'Value',
    'Élément': 'Item',
    'Équipement': 'Equipment',
    'État': 'State',
    'Événement': 'Event',
    'Info': 'Info',
    'Avertissement': 'Warning',
    'EN DÉFAUT': 'FAULTED',
    'Inconnu': 'Unknown',
    'Normal': 'Normal',
    'Information': 'Information',
    'Faute': 'Fault',
})


EN.update({
    "Standard DNET non installé dans l'automate (tags absents: {tags}). "
    "Seul l'état du scanner est affiché. Voir le guide PDF "
    "(Aide ▸ Guide d'installation du standard automate).":
        "DNET standard not installed in the PLC (missing tags: {tags}). Only the scanner "
        "state is shown. See the PDF guide (Help ▸ PLC standard installation guide).",
    "Le tag DNET_StdVersion est absent de l'automate; les autres tags du standard sont "
    "lus normalement. Créer DNET_StdVersion (DINT) = 1 au même endroit que les autres "
    "tags (guide PDF d'installation, étape 3).":
        "The DNET_StdVersion tag is missing from the PLC; the other standard tags are read "
        "normally. Create DNET_StdVersion (DINT) = 1 in the same place as the other tags "
        "(PDF installation guide, step 3).",
    "DNET_StdVersion illisible.": "DNET_StdVersion unreadable.",
    "DNET_StdVersion = 0: valeur non initialisée dans "
    "l'automate (mettre 1).":
        "DNET_StdVersion = 0: value not initialized in the PLC (set it to 1).",
    "Le standard installé est en version {v}, plus récente que celle supportée par "
    "l'outil ({max}). Mettre l'outil à jour.":
        "The installed standard is version {v}, newer than the one this tool supports "
        "({max}). Update the tool.",
    "Tags du scanner introuvables: {tags}. Vérifier le champ \"scanner\" de la config "
    "(actuel: {scanner}).":
        "Scanner tags not found: {tags}. Check the \"scanner\" field of the config "
        "(current: {scanner}).",
})


def set_language(lang: str) -> str:
    global _lang
    _lang = lang if lang in LANGUAGES else "fr"
    return _lang


def language() -> str:
    return _lang


def tr(text: str) -> str:
    return EN.get(text, text) if _lang == "en" else text
