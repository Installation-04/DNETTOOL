# Standard DNET — installation chez un client

Version du standard: **1** (`DNET_StdVersion`). L'application DNET Tool lit cette valeur et avertit si elle est absente ou plus récente que celle qu'il supporte.

Le standard ajoute à l'automate (CompactLogix / ControlLogix) une routine ST qui suit les fautes d'un scanner DeviceNet 1769-SDN/B (ou 1756-DNB): compteurs par noeud, journal circulaire des 20 dernières fautes avec heure d'apparition et de disparition. L'outil Windows lit ces tags par EtherNet/IP.

## Ce dont on a besoin

- Studio 5000 / RSLogix 5000 connecté au projet du client (hors ligne ou en ligne; une modification en ligne de la logique demande l'accord du client).
- Le nom exact du scanner dans l'arborescence d'E/S: `Local:1` (slot 1 d'un CompactLogix) ou un module distant (ex. `SDN_Remote`).
- L'horloge de l'automate à l'heure (les heures du journal viennent de `GSV WallClockTime`): Controller Properties > Date/Time.
- Python 3.8+ sur un poste quelconque pour générer les fichiers (une seule fois), ou les fichiers déjà générés dans `out/`.

## 1. Générer les fichiers

Depuis la racine du dépôt:

```bash
python plc/make_l5x.py --scanner "Local:1" --program MainProgram --routine DNET_STATUS --controller-name PCL_200 --out-dir out/PCL_200
```

| Option | Rôle |
|---|---|
| `--scanner` | Chemin du scanner, ex. `Local:1`, `Local:4` ou `SDN_Remote` |
| `--program` | Programme qui reçoit la routine (et les tags en scope programme) |
| `--routine` | Nom de la routine (défaut `DNET_STATUS`) |
| `--controller-name` | Nom du contrôleur (informatif dans les L5X) |
| `--tag-scope` | `program` (défaut) ou `controller`: où créer les tags |
| `--sw-revision` | Révision Logix du fichier (défaut `20.00`). Un fichier plus ancien s'importe dans un Studio plus récent, pas l'inverse |

Fichiers produits:

| Fichier | Usage |
|---|---|
| `DNET_Event_UDT.L5X` | Type de données `DNET_Event` |
| `DNET_tags.csv` | Les 14 tags avec descriptions (format Tag Import/Export) |
| `DNET_STATUS.st` | Texte de la routine, `{SCANNER}` déjà remplacé |
| `DNET_programme_complet.L5X` | **Expérimental**: UDT + tags + routine dans un programme. Voir plus bas |

## 2. Procédure d'installation (voie standard)

1. **Importer l'UDT.** Dans l'arborescence: Data Types > User-Defined > clic droit > *Import Data Type…* > `DNET_Event_UDT.L5X`. Vérifier que `DNET_Event` a 5 membres (Node, Code, Active, TimeOn[7], TimeOff[7]).
2. **Importer les tags.** *Tools > Import Tags…* (selon la version, aussi dans le clic droit de Program Tags / Controller Tags) > `DNET_tags.csv`. Si le scope programme ne correspond pas à un programme existant, l'import le refusera: ajuster `--program`.
3. **Initialiser** `DNET_StdVersion = 1` (Monitor Tags). Le format CSV ne porte pas de valeur initiale.
4. **Créer la routine.** Clic droit sur le programme > Add > Routine > type *Structured Text*, nom `DNET_STATUS`. Coller le contenu de `DNET_STATUS.st`.
5. **Appeler la routine.** Dans la `MainRoutine` du programme, ajouter un `JSR` vers `DNET_STATUS`, après la logique existante (une fois par scan).
6. **Vérifier** (Verify Controller): zéro erreur. Si une erreur apparaît, voir *Contraintes Logix* plus bas.
7. **Télécharger / appliquer** les changements selon la procédure du client.
8. **Contrôler en ligne:** `DNET_Now` change chaque scan, `DNET_AnyFault` suit le scanner. Provoquer un défaut (débrancher un device en accord avec le client) et regarder `DNET_Count[n]` et `DNET_Log`.

### Voie alternative: L5X complet (expérimentale)

`DNET_programme_complet.L5X` crée un programme (nom = `--program`) contenant les tags et la routine, avec l'UDT. Il n'a **pas été validé dans Studio 5000** (le format L5X est strict et non documenté publiquement dans le détail). L'essayer sur une copie du projet: *Logic > Import Program…* (ou clic droit sur le Task). Si l'import échoue, revenir à la voie standard ci-dessus: elle ne dépend que de l'UDT L5X, du CSV et du copier-coller.

## 3. Réglages du site dans l'application

Aucun fichier à créer ni à copier. Dans DNET Tool, ouvre **Fichier ▸ Nouveau site…** (ou **Édition ▸ Réglages du site…**, `Alt+Entrée`). La fenêtre a quatre onglets:

- **Général**: **Client**, **Site / ligne** (affichés dans le titre, les rapports et le résumé) et **Notes du site** (local, contacts…, imprimées dans le rapport PDF).
- **Connexion**: *Ethernet* (adresse IP; **slot de la CPU** vide pour un CompactLogix, un nombre pour un ControlLogix, ex. `0`) ou *Série* (voir la section 4b); **Scanner** (le même chemin que `--scanner` à l'étape 1: `Local:1`, `SDN_Remote`…); **Programme** (vide si les tags sont au scope contrôleur; sinon le nom du programme, ex. `MainProgram`, le même que `--program` avec `--tag-scope program`); intervalle de lecture.
- **Noeuds**: **Noeuds à afficher** (ex. `3, 16, 20-24`; vide = automatique: statut ≠ 0, fautes comptées ou au journal; le bouton *Remplir depuis le réseau* reprend ce que le scanner voit) et **noms et descriptions** (un noeud par ligne: `16 = VFD convoyeur 2 | PowerFlex 525, moteur 5 HP`). Un noeud se renomme aussi depuis son détail (clic sur le noeud).
- **Options**: *Autoriser la remise à zéro des compteurs* (coché par défaut; le reset, seule écriture de l'outil, `DNET_ResetCmd = 1`, demande toujours une confirmation; décocher pour garder l'outil strictement en lecture seule chez ce client) et *Empêcher la mise en veille du PC pendant la connexion* (coché par défaut, Windows: pour laisser le portable brancher la nuit; le *Diagnostic* signale alors un noeud qui tombe 3 fois en moins d'une heure et l'onglet *Session* garde ce qui change, par site, même après la fermeture).

**Appliquer** ou **OK** enregistre tout: l'application **mémorise chaque site automatiquement** (dossier de données de ton profil Windows, `%APPDATA%\DNET Tool`). Le panneau **Sites** à gauche (**Affichage ▸ Panneau des sites**, `Ctrl+B`) range les sites dans des **dossiers et sous-dossiers** (nouveau dossier / site, renommer `F2`, déplacer, supprimer, chercher `Ctrl+F`; clic droit pour le menu). À l'ouverture, le dernier site revient tout seul.

L'onglet **Historique** garde des notes d'intervention datées (avec **photos et fichiers joints**) et des **visites** (photo du réseau et des compteurs); l'onglet *Statistiques* montre l'écart depuis la dernière visite.

**Sauvegardes**: une copie de tout est faite automatiquement chaque jour (14 jours gardés, dans `sauvegardes\` à côté des données; **Fichier ▸ Ouvrir le dossier des sauvegardes automatiques**). **Fichier ▸ Sauvegarder tous les sites…** crée un fichier `.zip` à emporter (base + photos et fichiers joints aux notes; le choix « .json » ne garde que la base), **Restaurer une sauvegarde…** le relit dans un nouveau dossier « Restauré le … » sans rien écraser. Les sauvegardes automatiques quotidiennes ne contiennent que la base: les pièces jointes sont dans `pieces_jointes\` à côté des données.

Pour transférer les réglages d'un seul site sur un autre poste: **Fichier ▸ Exporter les réglages de ce site…** puis **Importer les réglages d'un site…** (fichier `.json`, voir `config/exemple_client.json` et `config/exemple_serie.json`). En ligne de commande, `--config fichier.json` démarre à partir d'un tel fichier (usage avancé).

## 4. Branchement du portable à l'automate

### a) Ethernet (recommandé)

C'est le mode par défaut (`"comm": "ethernet"`). Dépannage rapide **sans toucher au réseau du client**: un câble Ethernet direct entre le portable et le port de la CPU (ou une switch locale), une IP fixe sur le portable dans le même sous-réseau que la CPU (ex. CPU `192.168.1.10` → portable `192.168.1.200`, masque `255.255.255.0`), et l'IP de la CPU dans la barre d'outils ou dans **Réglages du site…**. Si le pare-feu Windows bloque, autoriser DNET_Diag sur le réseau privé (EtherNet/IP utilise le port TCP 44818).

### b) Liaison série DF1 (RS-232, ou USB avec un adaptateur USB-série)

Pour les CPU sans port Ethernet (ex. 1769-L31 / L32C) ou quand le réseau n'est pas accessible. Le port USB de la CPU **ne fonctionne pas** (ce n'est pas un port COM, il passe par le driver USB de RSLinx): utiliser le port série RS-232 de la CPU avec un câble série (1756-CP3 ou 1747-CP3 selon le modèle) et, si le portable n'a pas de port série, un adaptateur USB-série (il apparaît comme `COMx` dans le Gestionnaire de périphériques).

1. Dans Studio 5000: Controller Properties > onglet *Serial Port* (ou *System Protocol*): mode **System / DF1 Point to Point**, baud rate (ex. 19200), data bits 8, parité (None par défaut), stop bits 1, *Error Detection*: **BCC** (ou CRC), *Control Line*: No Handshake, *Embedded Responses*: Autodetect. Ces réglages doivent être **identiques** dans la config de l'outil.
2. Dans **Réglages du site…** (onglet *Connexion*), choisis *Série*, choisis le **port** dans la liste des ports détectés (`COM3 — USB Serial Port`; **Actualiser** après avoir branché l'adaptateur USB-série, ou tape le nom à la main), le **baud rate**, la **parité** et **BCC ou CRC** (comme dans la CPU). Ou en ligne de commande: `DNET_Tool.exe --serial COM3 --baud 19200 --connect`. Dans la barre d'outils, le champ devient « Port série » (modifiable). Un intervalle de 2000 ms ou plus est conseillé.
3. Les adresses DF1 (`df1_dst` = 1, `df1_src` = 0 par défaut; la CPU les ignore normalement en point à point) ne se changent que dans un fichier de réglages exporté.

Particularités du mode série:

- L'outil lit les mêmes tags (CIP encapsulé dans PCCC 0Bh, lecture symbolique). Rien à changer dans le standard côté automate: la version 1 suffit.
- C'est plus lent: environ 20 requêtes par cycle. À 19200 bauds, compter 1 à 3 s par cycle (mettre l'intervalle de lecture à 2000 ms ou plus). Le journal n'est relu que si quelque chose change (index, compteurs, état des noeuds) ou aux 30 s.
- L'écriture du *Reset compteurs* fonctionne comme en Ethernet.
- Si l'outil affiche « Pas de réponse de la CPU »: vérifier le câble (RS-232 croisé/droit selon le câble), le baud rate, la parité, BCC/CRC, et que ce canal série n'est pas utilisé par un autre logiciel (RSLinx, Studio 5000 connectés en même temps sur le même COM).
- Les réponses fragmentées de DF1 ne sont pas supportées: les tableaux sont lus par blocs de 32 éléments (réponses sous la limite de 244 octets).

## 5. Installer et lancer l'application

**Installation (recommandée)**: lance `DNET_Tool_Setup_v….exe` (release GitHub). L'assistant, en français, propose d'installer pour toi seulement (sans droits administrateur) ou pour tous les utilisateurs. L'application est installée de façon permanente, avec des raccourcis dans le menu Démarrer (dont une version de démonstration sans automate), une entrée dans *Applications et fonctionnalités*, ainsi que le dossier `Standard automate` (fichiers pour Studio 5000) et la documentation. Les programmes ne sont pas signés: SmartScreen peut demander *Informations complémentaires → Exécuter quand même*.

**Sans installation**: décompresse `DNET_Tool_Portable_v….zip` où tu veux (clé USB comprise) et lance `DNET_Tool.exe`.

**Mises à jour**: **Aide ▸ Rechercher les mises à jour…** lit la dernière version publiée sur GitHub, affiche les nouveautés, télécharge l'installateur, vérifie sa somme SHA-256, puis (version installée) ferme l'application, installe et la relance; tes sites, réglages et historiques sont conservés. Une vérification se fait aussi au démarrage, une fois par jour (**Options ▸ Vérifier les mises à jour au démarrage**, **Inclure les préversions**). Il faut un accès à `github.com`; derrière un proxy d'entreprise, le proxy système de Windows est utilisé.

**Désinstallation**: *Applications et fonctionnalités → DNET Tool*. L'assistant demande s'il faut aussi supprimer les sites et historiques (gardés par défaut).

Pour utiliser l'application: choisis le site dans le panneau de gauche (ou **Fichier ▸ Nouveau site…**), puis **Connexion ▸ Connecter** (`F5`). Pour essayer sans automate: `DNET_Tool.exe --demo`.

Si le standard n'est pas installé, l'outil le dit clairement et affiche quand même l'état du scanner (bits de StatusRegister, codes de statut).

## 6. Contraintes Logix respectées par la routine

Ces points ont déjà causé des erreurs de vérification; la routine de référence et `make_l5x.py` les respectent (et `make_l5x.py` refuse de générer une routine qui les viole):

- Pas d'élément de tableau comme index d'un autre tableau: d'où la variable `p` (`p := DNET_LogPos[i]; DNET_Log[p]…`).
- L'index de bit `.[b]` doit être un tag simple, pas une expression: d'où `n`, `b` calculés avant.
- Les tags de travail `i`, `n`, `b`, `p` doivent exister dans le même scope que la routine.
- Les tags du standard sont accédés sans préfixe: la routine et les tags doivent être visibles depuis le même programme (tags en scope programme dans ce programme, ou en scope contrôleur).

## 7. Limites connues

- Le journal garde 20 fautes. Si 20 nouvelles fautes surviennent pendant qu'une faute est encore active, sa position (`DNET_LogPos`) pointe sur une entrée écrasée et son `TimeOff` sera écrit au mauvais endroit. Cas rare (réseau instable pendant longtemps): remettre les compteurs à zéro et surveiller.
- Les heures sont celles de l'horloge locale de l'automate. Un changement d'heure ou un recalage de l'horloge peut donner une durée négative: l'outil l'affiche comme « — ».
- `DNET_Count` et le journal sont en mémoire: ils sont conservés ou remis à zéro selon le comportement du projet au démarrage et au téléchargement. Rien n'est sauvegardé hors de l'automate.
- La détection se fait au scan: une faute plus courte qu'un scan n'est pas vue.
- `DnetPowerDetect` s'affiche tel que lu, avec la mention « à valider »: la polarité n'a pas été confirmée.
- L'outil lit `DeviceStatus[0..63]`, `StatusRegister.*` et les tags `Status.*` du scanner par leur nom de module (`Local:1:I...`). Le nom du scanner dans la config doit correspondre exactement à celui de l'arborescence d'E/S.

## 8. Dépannage rapide

| Symptôme | Cause probable |
|---|---|
| « Tags du scanner introuvables » | Le champ *Scanner* des réglages du site ≠ nom du module dans Studio |
| « Standard DNET non installé » | Tags `DNET_*` absents, ou `program_scope` mal réglé |
| « Le tag DNET_StdVersion est absent » | Le tag de version n'a pas été créé (il n'est pas toujours importé avec le CSV): créer `DNET_StdVersion` (DINT) = 1 au même scope que les autres tags. Le reste fonctionne sans lui |
| Pas de réponse en série | Baud/parité/BCC-CRC différents de la CPU, câble, COM utilisé par un autre logiciel (section 4b) |
| Connexion refusée | IP, `cpu_slot` (null pour CompactLogix, slot pour ControlLogix), switch ou pare-feu entre le poste et l'automate |
| Heures « 1998-01-01 … (?) » et durée « heure ? » | L'horloge de l'automate n'était pas réglée quand la faute est apparue (date par défaut au démarrage). Régler l'horloge (Controller Properties > Date/Time > *Set Date and Time from Computer*). Les événements déjà inscrits gardent leur heure fausse: elle ne sera corrigée que par une nouvelle faute du même noeud |
| Toutes les heures à « — » | Horloge de l'automate non réglée, ou routine pas appelée |
| Bouton *Remise à zéro* grisé | Pas connecté, ou « Autoriser la remise à zéro des compteurs » décochée pour ce site (menu **Options** ou **Réglages du site…**) |
