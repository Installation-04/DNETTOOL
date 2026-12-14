# Standard DNET — installation chez un client

Version du standard: **1** (`DNET_StdVersion`). L'application DNET Tool lit cette valeur et avertit si elle est absente ou plus récente que celle qu'il supporte.

Le standard ajoute à l'automate (CompactLogix / ControlLogix) une routine, **en texte structuré (ST) ou en ladder au choix**, qui suit les fautes d'un scanner DeviceNet 1769-SDN/B (ou 1756-DNB): compteurs par noeud, journal circulaire des 20 dernières fautes avec heure d'apparition et de disparition. L'outil Windows lit ces tags par EtherNet/IP.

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
| `--import-program` | Nom du **programme à importer** (défaut `DNET_Diag`); avec `--tag-scope program`, c'est la valeur du champ *Programme* des réglages du site dans DNET Tool |
| `--program` | Programme **existant** qui reçoit la routine (méthode alternative) et dont le nom sert au scope du CSV de tags |
| `--routine` | Nom de la routine (défaut `DNET_STATUS`) |
| `--controller-name` | Nom du contrôleur (informatif dans les L5X) |
| `--tag-scope` | `program` (défaut) ou `controller`: où créer les tags |
| `--sw-revision` | Révision Logix du fichier (défaut `20.00`). Un fichier plus ancien s'importe dans un Studio plus récent, pas l'inverse |
| `--language` | `st`, `ladder` ou `both` (défaut): quelle version de la routine générer |
| `--profile` | Disposition des tags du scanner: `sdn_sint` (défaut) ou `sdn_int`, voir *Compatibilité entre versions* |
| `--no-guide` | Ne pas générer le guide PDF |

Fichiers produits:

| Fichier | Usage |
|---|---|
| `DNET_Event_UDT.L5X` | Type de données `DNET_Event` |
| `DNET_tags.csv` | Les 14 tags avec descriptions (format Tag Import/Export) |
| `DNET_STATUS.st` | Routine **ST**, chemins du scanner déjà remplacés (copier-coller) |
| `DNET_STATUS_ladder.txt` | Routine **ladder** en texte neutre, une échelle par ligne (259 échelles: une série par noeud, sans boucle) |
| `DNET_STATUS_ladder.L5X` | **Expérimental**: la routine ladder à importer (*Add > Import Routine…*) |
| `DNET_Programme_ST.L5X` | **Programme à importer** (méthode recommandée): tags + routine principale ST. **Expérimental** (non testé dans Studio 5000) |
| `DNET_Programme_Ladder.L5X` | La même chose avec la routine **ladder**. Même nom de programme: en importer un seul |
| `Instructions_installation_automate.pdf` | **Guide PDF** d'installation, avec le scanner, le programme et le profil réellement utilisés (demande `reportlab`) |

Les deux routines (ST et ladder) utilisent les **mêmes tags**, ont le même comportement et ne doivent pas être installées ensemble: choisir celle que le client préfère lire. Le texte ladder est du *Neutral Text* de Studio 5000: créer une routine **Ladder Diagram**, double-cliquer une échelle vide, passer en édition de texte (*Neutral Text*) et coller. Les tags doivent exister avant de coller. Chaque échelle utilise des adresses constantes (aucune indirection sauf `DNET_Log[DNET_LogIdx]` et `DNET_Log[p]`).

> **Validation.** Le comportement du ladder est vérifié par un simulateur dans les tests (même résultat que la routine ST sur 400 scans aléatoires, mutations détectées). En revanche, ni le collage en texte neutre ni les fichiers L5X de routine/programme n'ont été essayés dans Studio 5000: valider sur une copie du projet. Le collage en texte neutre est décrit par la [documentation Rockwell sur le copier-coller dans l'éditeur ladder](https://www.rockwellautomation.com/en-nz/docs/studio-5000-logix-designer/37-00/contents-ditamap/studio-5000-logix-designer/ladder-editor/enter-logic/cut--copy--and-paste-in-the-ladder-editor.html) (collage de texte ASCII ou neutre dans une échelle). L'instruction `FLL` utilisée pour la remise à zéro est décrite dans la [documentation Rockwell de File Fill](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/array-file-misc-instructions/file-fill-fll.html).

## 2. Procédure d'installation

### Méthode recommandée: importer le programme

Le fichier `DNET_Programme_ST.L5X` (ou `DNET_Programme_Ladder.L5X`) est un **programme complet** (`DNET_Diag`) avec ses tags et sa routine. Il se planifie dans une tâche et s'exécute seul: **on ne touche pas à la logique existante du client** (pas de JSR à ajouter).

1. **Importer l'UDT** (`DNET_Event_UDT.L5X`: Data Types > User-Defined > clic droit > *Import Data Type…*). À faire d'abord: le programme utilise ce type.
2. **Choisir la tâche** qui exécutera le programme (tâche continue ou périodique du projet, à confirmer avec le client: la détection se fait au scan).
3. **Clic droit sur la tâche > *Import Program…*** et choisir le fichier ST ou ladder. Dans la fenêtre *Import Configuration*, garder le nom final `DNET_Diag` (le changer seulement s'il est déjà pris). Selon la [documentation Rockwell PlantPAx](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/proces-rm007_-en-p.pdf), l'import d'un programme se fait par clic droit sur la tâche > *Import Program*, puis la fenêtre *Import Configuration*; le menu exact peut différer selon la version.
4. **Vérifier** (*Verify Controller*), télécharger, puis contrôler en ligne (`DNET_StdVersion` = 1, `DNET_Now` change à chaque scan).
5. Dans **DNET Tool** (Réglages du site > Connexion): champ **Programme** = `DNET_Diag` (ou le nom donné à l'import).

Ne pas importer les deux fichiers de programme (ST et ladder): ils portent le même nom. Ces fichiers n'ont **pas été validés dans Studio 5000**: essayer sur une copie du projet; si l'import est refusé, utiliser la méthode alternative.

### Méthode alternative: ajouter une routine à un programme existant (voie sûre)

1. **Importer l'UDT.** Dans l'arborescence: Data Types > User-Defined > clic droit > *Import Data Type…* > `DNET_Event_UDT.L5X`. Vérifier que `DNET_Event` a 5 membres (Node, Code, Active, TimeOn[7], TimeOff[7]).
2. **Importer les tags.** *Tools > Import Tags…* (selon la version, aussi dans le clic droit de Program Tags / Controller Tags) > `DNET_tags.csv`. Si le scope programme ne correspond pas à un programme existant, l'import le refusera: ajuster `--program`.
3. **Initialiser** `DNET_StdVersion = 1` (Monitor Tags). Le format CSV ne porte pas de valeur initiale.
4. **Créer la routine.** Clic droit sur le programme > Add > Routine. Version **ST**: type *Structured Text*, nom `DNET_STATUS`, coller `DNET_STATUS.st`. Version **ladder**: type *Ladder Diagram*, nom `DNET_STATUS`, coller `DNET_STATUS_ladder.txt` en mode *Neutral Text* (ou *Import Routine…* avec `DNET_STATUS_ladder.L5X`, expérimental).
5. **Appeler la routine.** Dans la `MainRoutine` du programme, ajouter un `JSR` vers `DNET_STATUS`, après la logique existante (une fois par scan).
6. **Vérifier** (Verify Controller): zéro erreur. Si une erreur apparaît, voir *Contraintes Logix* plus bas.
7. **Télécharger / appliquer** les changements selon la procédure du client.
8. **Contrôler en ligne:** `DNET_Now` change chaque scan, `DNET_AnyFault` suit le scanner. Provoquer un défaut (débrancher un device en accord avec le client) et regarder `DNET_Count[n]` et `DNET_Log`.

### Voie alternative: L5X de programme (expérimentale)

Les fichiers `DNET_Programme_*.L5X` n'ont **pas été validés dans Studio 5000** (le format L5X est strict et non documenté publiquement dans le détail). Si l'import échoue, revenir à la voie standard ci-dessus: elle ne dépend que de l'UDT L5X, du CSV et du copier-coller.

## 2b. Compatibilité entre versions et modules

Les noms et la disposition des tags du scanner peuvent varier selon le module, la version de Logix et le profil de module. Avant d'installer, ouvrir le Tag Editor du client (scope contrôleur) et développer `Local:1:I`; comparer avec ce que la routine lit:

| Tag lu | À vérifier |
|---|---|
| `Local:1:I.Fault` | existe |
| `Local:1:I.StatusRegister.Fault / DeviceFailure / CommFailure / DupNodeFail` | 4 bits existent |
| `Local:1:I.Status.DeviceStatus[0..63]` | 64 éléments |
| `Local:1:I.Status.DeviceFailureRegister` | type des éléments: **SINT** (8 bits) ou **INT** (16 bits) |

- **Côté automate (génération)**: `plc/scanner_profiles.json` décrit les dispositions connues. `sdn_sint` (défaut) lit le registre par octets (`DeviceFailureRegister[n].b`, n = noeud / 8). `sdn_int` le lit par mots de 16 bits (n = noeud / 16). Le profil `sdn_int` repose sur une [source tierce](https://industrialmonitordirect.com/blogs/knowledgebase/1769-sdn-devicenet-device-failure-register-monitoring) qui décrit des mots de 0 à 3 avec des bits de 0 à 15; **je n'ai pas trouvé de confirmation Rockwell**, à valider sur le projet. Si les noms diffèrent autrement, ajouter un profil dans ce fichier (chemins, `failure_bits`) et utiliser `--profile`. Le paquet publié contient les deux jeux (`genere-Local1` et `genere-Local1-registre-INT`).
- **Côté DNET Tool (lecture)**: l'outil lit `I.Status.DeviceStatus`, `I.Status.ScannerAddress`, `I.Status.ScannerStatus`, `I.Status.ScrollingDeviceAddress`, `I.Status.ScrollingDeviceStatus` et `I.StatusRegister.*`. Si le projet du client les nomme autrement, ajouter la clé **`scanner_tags`** au fichier de réglages du site (Fichier ▸ Exporter les réglages de ce site…, puis Importer): par exemple `"scanner_tags": {"dev_status": "I.DeviceStatus", "status_register": "I.SR"}`. Clés permises: `dev_status`, `scanner_address`, `scanner_status`, `scrolling_address`, `scrolling_status`, `status_register`; les valeurs sont des chemins relatifs au module (sans `Local:1:`), les valeurs invalides sont ignorées. Le *Diagnostic* de l'outil nomme les tags introuvables.
- **Version de Logix**: `--sw-revision` règle la révision du fichier L5X (un fichier plus ancien s'importe dans un Studio plus récent, pas l'inverse). Pour un projet plus ancien que `20.00`, regénérer avec sa révision.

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
