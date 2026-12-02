# Standard DNET — installation chez un client

Version du standard: **1** (`DNET_StdVersion`). L'outil DNET Diag lit cette valeur et avertit si elle est absente ou plus récente que celle qu'il supporte.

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

## 3. Configuration de l'outil

Copier `config/exemple_client.json` à côté de l'exe sous le nom `config.json` (ou le choisir avec le bouton *Config…*, ou `--config chemin.json`):

```json
{
  "client": "Nom du client",
  "site": "Ligne / local",
  "plc_ip": "192.168.1.10",
  "cpu_slot": null,
  "scanner": "Local:1",
  "program_scope": null,
  "poll_ms": 1000,
  "write_enabled": false,
  "noeuds": { "16": "VFD convoyeur 2", "3": "Station I/O A" },
  "noeuds_scan_list": [3, 16]
}
```

- `cpu_slot`: `null` = IP seule (CompactLogix); un nombre = chemin `IP/slot` (ControlLogix: slot de la CPU, ex. `0`).
- `scanner`: le même chemin que `--scanner` à l'étape 1.
- `program_scope`: `null` si les tags sont au scope contrôleur; sinon le nom du programme (ex. `"MainProgram"`), le même que `--program` avec `--tag-scope program`.
- `noeuds_scan_list`: noeuds à afficher. Absent: ceux dont le statut est ≠ 0, ou qui ont des fautes comptées ou au journal.
- `comm`: `"ethernet"` (défaut) ou `"serial"` (voir section 4b: `serial_port`, `baud`, `parity`, `stop_bits`, `df1_crc`, `df1_dst`, `df1_src`).
- `write_enabled`: doit être exactement `true` pour activer le bouton *Reset compteurs* (seule écriture de l'outil: `DNET_ResetCmd = 1`, après confirmation). Par défaut l'outil est en lecture seule.

## 4. Branchement du portable à l'automate

### a) Ethernet (recommandé)

C'est le mode par défaut (`"comm": "ethernet"`). Dépannage rapide **sans toucher au réseau du client**: un câble Ethernet direct entre le portable et le port de la CPU (ou une switch locale), une IP fixe sur le portable dans le même sous-réseau que la CPU (ex. CPU `192.168.1.10` → portable `192.168.1.200`, masque `255.255.255.0`), et l'IP de la CPU dans `plc_ip`. Si le pare-feu Windows bloque, autoriser DNET_Diag sur le réseau privé (EtherNet/IP utilise le port TCP 44818).

### b) Liaison série DF1 (RS-232, ou USB avec un adaptateur USB-série)

Pour les CPU sans port Ethernet (ex. 1769-L31 / L32C) ou quand le réseau n'est pas accessible. Le port USB de la CPU **ne fonctionne pas** (ce n'est pas un port COM, il passe par le driver USB de RSLinx): utiliser le port série RS-232 de la CPU avec un câble série (1756-CP3 ou 1747-CP3 selon le modèle) et, si le portable n'a pas de port série, un adaptateur USB-série (il apparaît comme `COMx` dans le Gestionnaire de périphériques).

1. Dans Studio 5000: Controller Properties > onglet *Serial Port* (ou *System Protocol*): mode **System / DF1 Point to Point**, baud rate (ex. 19200), data bits 8, parité (None par défaut), stop bits 1, *Error Detection*: **BCC** (ou CRC), *Control Line*: No Handshake, *Embedded Responses*: Autodetect. Ces réglages doivent être **identiques** dans la config de l'outil.
2. Config de l'outil (voir `config/exemple_serie.json`):

```json
{ "comm": "serial", "serial_port": "COM3", "baud": 19200, "parity": "N", "stop_bits": 1,
  "df1_crc": false, "df1_dst": 1, "df1_src": 0, "poll_ms": 2000 }
```

   ou en ligne de commande: `DNET_Diag.exe --config acme.json --serial COM3 --baud 19200 --connect`. Dans l'interface, le champ du haut devient « Port série » (modifiable).
3. `df1_crc`: `false` = BCC, `true` = CRC (comme dans la CPU). `df1_dst` / `df1_src`: adresses DF1 (en point à point la CPU les ignore normalement).

Particularités du mode série:

- L'outil lit les mêmes tags (CIP encapsulé dans PCCC 0Bh, lecture symbolique). Rien à changer dans le standard côté automate: la version 1 suffit.
- C'est plus lent: environ 20 requêtes par cycle. À 19200 bauds, compter 1 à 3 s par cycle (mettre `poll_ms` à 2000 ou plus). Le journal n'est relu que si quelque chose change (index, compteurs, état des noeuds) ou aux 30 s.
- L'écriture du *Reset compteurs* fonctionne comme en Ethernet (`write_enabled` requis).
- Si l'outil affiche « Pas de réponse de la CPU »: vérifier le câble (RS-232 croisé/droit selon le câble), le baud rate, la parité, BCC/CRC, et que ce canal série n'est pas utilisé par un autre logiciel (RSLinx, Studio 5000 connectés en même temps sur le même COM).
- Les réponses fragmentées de DF1 ne sont pas supportées: les tableaux sont lus par blocs de 32 éléments (réponses sous la limite de 244 octets).

## 5. Lancer l'outil

Double-clic sur `DNET_Diag.exe` (ou `DNET_Diag.exe --config C:\clients\acme.json --connect`). Entrer l'IP, *Connecter*. Pour essayer sans automate: `DNET_Diag.exe --demo`.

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
| « Tags du scanner introuvables » | `scanner` de la config ≠ nom du module dans Studio |
| « Standard DNET non installé » | Tags `DNET_*` absents, ou `program_scope` mal réglé |
| « Le tag DNET_StdVersion est absent » | Le tag de version n'a pas été créé (il n'est pas toujours importé avec le CSV): créer `DNET_StdVersion` (DINT) = 1 au même scope que les autres tags. Le reste fonctionne sans lui |
| Pas de réponse en série | Baud/parité/BCC-CRC différents de la CPU, câble, COM utilisé par un autre logiciel (section 4b) |
| Connexion refusée | IP, `cpu_slot` (null pour CompactLogix, slot pour ControlLogix), switch ou pare-feu entre le poste et l'automate |
| Heures « 1998-01-01 … (?) » et durée « heure ? » | L'horloge de l'automate n'était pas réglée quand la faute est apparue (date par défaut au démarrage). Régler l'horloge (Controller Properties > Date/Time > *Set Date and Time from Computer*). Les événements déjà inscrits gardent leur heure fausse: elle ne sera corrigée que par une nouvelle faute du même noeud |
| Toutes les heures à « — » | Horloge de l'automate non réglée, ou routine pas appelée |
| Bouton *Reset compteurs* grisé | `write_enabled` absent ou ≠ `true` dans la config |
