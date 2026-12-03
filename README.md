<p align="center">
  <img src="docs/images/dnet-diag-banner-fr.png" alt="DNET Diag — Diagnostic DeviceNet, directement de l’automate" width="1200">
</p>

<h1 align="center">DNET Diag</h1>

<p align="center">
  <strong>Diagnostic DeviceNet pour les automates Allen-Bradley Logix.</strong><br>
  Compteurs de fautes, journal de 20 événements avec heures et pistes de solution en français, lus directement dans l’automate.
</p>

<p align="center">
  <a href="https://github.com/Installation-04/DNETTOOL/actions/workflows/ci.yml"><img src="https://github.com/Installation-04/DNETTOOL/actions/workflows/ci.yml/badge.svg?branch=main" alt="État de la CI"></a>
  <a href="https://github.com/Installation-04/DNETTOOL/releases"><img src="https://img.shields.io/github/v/release/Installation-04/DNETTOOL?include_prereleases&amp;label=version&amp;color=0f5d8c" alt="Dernière version, préversions incluses"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-MIT-0f5d8c" alt="Licence MIT"></a>
  <img src="https://img.shields.io/badge/Windows-x64-0f5d8c" alt="Windows x64">
  <img src="https://img.shields.io/badge/EtherNet%2FIP%20%7C%20DF1%20s%C3%A9rie-0f5d8c" alt="EtherNet/IP et DF1 série">
</p>

<p align="center"><a href="README.en.md" lang="en">English</a> · <strong>Français</strong></p>

<p align="center">
  <a href="#installer-dnet-diag"><strong>Installer DNET Diag</strong></a> ·
  <a href="#captures-décran">Explorer l’application</a> ·
  <a href="docs/STANDARD.md">Guide du standard automate</a> ·
  <a href="https://github.com/Installation-04/DNETTOOL/releases">Téléchargements</a>
</p>

Quand un noeud DeviceNet décroche, l’afficheur du scanner ne montre qu’un numéro. DNET Diag lit le scanner d’un **1769-SDN/B** (CompactLogix, ControlLogix ou module distant) et en fait un portrait clair : quel noeud, quel code d’erreur, depuis quand, combien de fois, et quoi vérifier en premier.

L’outil a deux parties : un petit **standard automate** (un type défini par l’utilisateur, quelques tags et une routine en Structured Text qui journalise les fautes) et un **outil Windows** qui lit ces tags par EtherNet/IP ou par câble série. Le standard est généré à partir d’un seul fichier source : la même logique s’installe chez n’importe quel client en quelques minutes. Rien n’est codé en dur pour un site, un slot ou un nom de scanner.

> [!NOTE]
> **Logiciel en bêta.** Les décodeurs, la logique du journal, les exports, l’interface et les deux protocoles sont couverts par des tests automatisés, mais la lecture des tags de module réels, de la structure `DNET_Log`, la liaison série DF1 et les imports dans Studio 5000 **n’ont pas encore été validés sur un vrai automate**. Essaie-le sur un banc d’essai ou avec l’accord du client avant de t’y fier. Voir les [limites connues](docs/STANDARD.md#7-limites-connues).

## Installer DNET Diag

**Windows (recommandé)**

1. Télécharge `DNET_Diag-…-windows-x64.exe` depuis les [Releases](https://github.com/Installation-04/DNETTOOL/releases) et vérifie-le avec `SHA256SUMS.txt`.
2. L’exécutable n’est **pas signé** : si SmartScreen affiche un avertissement, choisis *Informations complémentaires → Exécuter quand même*.
3. Essaie-le sans automate : `DNET_Diag.exe --demo`.
4. Clique sur **Réglages du client…**, entre le nom du client, l’adresse de l’automate et les noms des noeuds, puis clique sur **Connecter**. L’application **mémorise chaque client automatiquement** : aucun fichier à modifier, à copier ni à garder à côté de l’exécutable.

**Depuis les sources** (Python 3.11+, avec `tkinter`)

```sh
git clone https://github.com/Installation-04/DNETTOOL.git
cd DNETTOOL/app
pip install -r requirements.txt
python run_dnet_diag.py --demo
```

Pour installer le **standard automate** dans le projet d’un client, télécharge `DNET-Standard-automate.zip` depuis la release (ou lance `python plc/make_l5x.py`) et suis le [guide pas à pas](docs/STANDARD.md).

<details>
<summary>Options de la ligne de commande</summary>

<br>

```sh
DNET_Diag.exe --demo                                  # données simulées, sans automate
DNET_Diag.exe --connect                               # connexion au démarrage, au dernier client utilisé
DNET_Diag.exe --ip 192.168.1.10                       # remplace l'adresse de l'automate
DNET_Diag.exe --config acme.json                      # avancé : partir d'un fichier de réglages exporté
DNET_Diag.exe --serial COM3 --baud 19200              # DF1 série au lieu d'EtherNet/IP
DNET_Diag.exe --theme light                           # thème clair (sombre par défaut)
```

</details>

## Ce que tu peux faire

| Pour ton appel de service | Dans DNET Diag |
| --- | --- |
| **Voir l’état d’un coup d’œil** | Un grand bandeau : vert *DeviceNet OK*, rouge *DÉFAUT DEVICENET*, avec l’état du scanner (Run, Idle, Faulted, Disabled) et le nombre de noeuds en défaut. |
| **Trouver le noeud fautif** | Grille des noeuds avec nom, MAC ID, couleur d’état, code d’erreur en français, compteur de fautes et durée de la faute active. Un clic sur un noeud donne la cause probable et les actions recommandées. |
| **Savoir quand c’est arrivé** | Journal des 20 dernières fautes, de la plus récente à la plus ancienne, avec heure d’apparition, heure de disparition et durée, calculées sur l’**horloge de l’automate** (pas celle du portable). Filtre par noeud. |
| **Comprendre le scanner** | Chaque bit de `StatusRegister` expliqué, adresse et statut du scanner, device scrolling. Rien n’est inventé : `DnetPowerDetect` s’affiche tel que lu, avec la mention *à valider*. |
| **Se fier aux heures** | Si l’horloge de l’automate n’a jamais été réglée (heures comme 1998-01-01), l’outil le dit au lieu d’afficher une faute de 29 ans, et avertit quand l’horloge de l’automate diffère de celle du portable. |
| **Chercher un code** | Dictionnaire consultable des codes d’état DeviceNet 65 à 99 avec cause et action; un code inconnu renvoie au manuel 1769-UM009. |
| **Obtenir des pistes** | Un onglet **Diagnostic** avec des pistes à vérifier sur place : beaucoup de noeuds en défaut en même temps pointent vers l’alimentation 24 V, le câble principal ou les terminaisons plutôt que vers autant d’appareils en panne; le code 72 ou 78 distingue une coupure récente d’un noeud qui n’a jamais communiqué; des fautes répétées suggèrent un connecteur intermittent. Ce sont des pistes, pas des conclusions. |
| **Voir tout le réseau** | Une **carte** 8×8 des 64 adresses colorées selon l’état (défaut, avertissement, OK, absent, scanner); un clic sur une case donne le détail. |
| **Attraper ce que le journal rate** | Un onglet **Session** qui note tout changement pendant ta connexion (noeud qui tombe, qui revient, code qui change, mode du scanner, lien perdu), avec une **alerte sonore** facultative. Utile quand l’horloge de l’automate est fausse. |
| **Surveiller toute la nuit** | Laisse le portable branché : le journal de **Session** est gardé par site et survit à la fermeture de l’application, un noeud qui **tombe trois fois en une heure** est signalé comme intermittent dans l’onglet Diagnostic, et Windows ne se met pas en veille (désactivable). |
| **Repérer les fautifs** | Un onglet **Statistiques** qui classe les noeuds par nombre de fautes, avec durée moyenne et totale. |
| **Organiser clients et sites** | Un panneau **Clients et sites** avec **dossiers et sous-dossiers**, une recherche, et déplacer / renommer / supprimer. Chaque site garde ses réglages de connexion, les **noms et descriptions des noeuds** (équipement, notes), des **notes sur le site** et son propre historique. Rien à enregistrer à la main : tout est mémorisé automatiquement. |
| **Garder un historique** | Un onglet **Historique** avec des notes d’intervention datées et des **visites** enregistrées (une photo du réseau et des compteurs). L’onglet Statistiques montre ensuite l’écart depuis ta dernière visite. |
| **Sauvegarder et restaurer** | Une copie de tout est faite **automatiquement chaque jour** (les 14 dernières sont gardées); **Sauvegarder tout…** et **Restaurer…** déplacent tout sur un autre poste. Une restauration n’écrase jamais rien : elle va dans un nouveau dossier. |
| **Rédiger le rapport** | CSV du journal et des compteurs, rapport PDF et un bouton **Copier résumé** qui met un texte court dans le presse-papiers pour ton rapport d’intervention. |
| **Remettre les compteurs à zéro** | **Reset compteurs** est disponible par défaut et demande toujours une confirmation à l’écran. C’est la seule écriture de l’outil (`DNET_ResetCmd`); on peut la désactiver par site dans les réglages du client pour garder l’outil strictement en lecture seule. |
| **Travailler partout** | EtherNet/IP (CompactLogix : IP seule; ControlLogix : IP et slot) ou DF1 série par RS-232 ou adaptateur USB-série. La lecture se fait dans un thread séparé, avec reconnexion automatique et indicateur de latence. |

Si le standard n’est pas installé dans l’automate, l’outil le dit clairement et affiche quand même l’état du scanner au lieu de planter. Si le standard installé est plus récent que ce que l’outil supporte, il avertit.

## Captures d’écran

### Ton réseau d’un coup d’œil

Le bandeau et la grille des noeuds. Ici, le noeud 16 est absent (code 78) depuis 17 minutes. Mode démo, thème sombre.

![Grille des noeuds avec une faute active sur le noeud 16, thème sombre](docs/images/noeuds-dark.png)

### Cause probable et quoi faire

Un clic sur un noeud affiche la cause et les actions recommandées, depuis combien de temps la faute est active et combien de fois elle est survenue depuis le dernier reset.

![Détail d'un noeud avec cause probable et action recommandée](docs/images/detail-noeud-dark.png)

### Tout le réseau d’un coup d’œil

Les 64 adresses DeviceNet. Ici, une panne de réseau fait tomber les noeuds 12 à 19 en même temps (données simulées).

![Carte du réseau avec les noeuds 12 à 19 en défaut](docs/images/reseau-dark.png)

### Pistes de diagnostic

Quand plusieurs noeuds tombent ensemble, l’outil pointe une cause commune et liste quoi vérifier, dans l’ordre.

![Onglet Diagnostic avec des pistes](docs/images/diagnostic-dark.png)

### Le journal des 20 dernières fautes

De la plus récente à la plus ancienne, avec les heures d’apparition et de disparition et la durée de chaque faute. La faute active est en rouge.

![Journal des fautes, thème sombre](docs/images/journal-dark.png)

### Ce qui a changé pendant ta connexion

![Onglet Session avec les événements en direct](docs/images/session-dark.png)

### Dossiers, sites et descriptions de noeuds

Les clients et les sites en dossiers et sous-dossiers à gauche, avec une colonne « Équipement » tirée des descriptions de noeuds. Tout est mémorisé automatiquement.

![Panneau Clients et sites avec dossiers, et colonne Équipement](docs/images/noeuds-dark.png)

### Historique du site

Des notes datées et des visites enregistrées pour chaque site.

![Onglet Historique avec des notes et une visite enregistrée](docs/images/historique-dark.png)

### Réglages par site, mémorisés automatiquement

![Fenêtre des réglages du client](docs/images/reglages-dark.png)

### Statut du scanner et dictionnaire des codes

Chaque bit d’état avec son explication, et un dictionnaire consultable des codes DeviceNet.

![Onglet Scanner avec les bits du registre d'état](docs/images/scanner-dark.png)
![Dictionnaire des codes avec recherche](docs/images/codes-dark.png)

### Thème clair, pour une usine bien éclairée

![Grille des noeuds en thème clair](docs/images/noeuds-light.png)

## Comment ça marche

```
Scanner 1769-SDN/B ──► routine DNET_STATUS ──► tags DNET_Count / DNET_Log / …
                                                     │
                       EtherNet/IP  (pycomm3)  ◄─────┤
                       DF1 série    (RS-232)   ◄─────┘
                                 │
                                 ▼
                       DNET Diag (Windows)  ──►  écran · CSV · PDF · presse-papiers
```

La routine détecte le front montant et descendant du bit de défaut de chaque noeud, compte les fautes et les écrit dans un journal circulaire de 20 événements. L’outil ne fait que lire ces tags et les tags de module du scanner (`Local:1:I.Status…`).

## Choisir le mode de connexion

| Accès | Comment l’utiliser |
| --- | --- |
| **EtherNet/IP** | Par défaut. Entre l’adresse IP de l’automate dans **Réglages du client…**. Pour un dépannage rapide, un câble Ethernet direct et une IP fixe sur le portable suffisent. |
| **DF1 série** | Pour les automates sans Ethernet. Port RS-232 de la CPU, au besoin avec un adaptateur USB-série (`--serial COM3`). Mêmes tags, cycle plus lent. [Guide série](docs/STANDARD.md#4-branchement-du-portable-à-lautomate). |
| **Port USB de la CPU** | Non supporté : ce n’est pas un port COM, il passe par le driver USB de Rockwell. |
| **Démo** | `--demo` : données simulées avec un noeud en défaut, des événements passés et des compteurs variés. |

## Installer le standard automate

La version du standard est stockée dans `DNET_StdVersion` (actuellement **1**) : l’outil la lit et avertit si elle est absente ou plus récente que celle qu’il supporte. Génère les fichiers d’un client :

```sh
python plc/make_l5x.py --scanner "Local:1" --program MainProgram --routine DNET_STATUS --controller-name PCL_200
```

`--scanner` accepte aussi le nom d’un module distant (par exemple `SDN_Remote`), et les tags peuvent être au scope programme ou contrôleur. Le générateur refuse une routine qui viole les contraintes Logix connues (élément de tableau comme index, index de bit non simple).

La voie sûre est **l’UDT en L5X + le CSV de tags + la routine copiée-collée**. Un programme L5X complet est aussi généré, mais il est **expérimental**. La procédure complète, les contraintes Logix et le tableau de dépannage sont dans le [guide du standard automate](docs/STANDARD.md).

## Documentation et contribution

- **Installer et configurer :** [guide du standard automate](docs/STANDARD.md). Fichiers de réglages facultatifs à importer ou exporter : [exemple EtherNet/IP](config/exemple_client.json), [exemple série](config/exemple_serie.json).
- **Développer et contribuer :** [guide de contribution](CONTRIBUTING.md); lance les tests avec `python -m pytest -q` (sous Linux sans écran : `xvfb-run -a python -m pytest -q`).
- **Suivre le projet :** [journal des changements](CHANGELOG.md), [releases](https://github.com/Installation-04/DNETTOOL/releases), [suivi des issues](https://github.com/Installation-04/DNETTOOL/issues) et [politique de sécurité](SECURITY.md).

Les retours du terrain sont la contribution la plus utile en ce moment : une capture d’écran ou le message exact d’un vrai automate aide plus que tout.

## Licence

DNET Diag est publié sous [licence MIT](LICENSE). C’est une aide au diagnostic : il ne remplace ni la documentation de l’automate ni les procédures de sécurité de l’usine.
