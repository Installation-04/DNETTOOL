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

<p align="center"><a href="README.md" lang="en">English</a> · <strong>Français</strong></p>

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
4. Place le [`config.json`](config/exemple_client.json) du client à côté de l’exécutable, entre l’adresse de l’automate et clique sur **Connecter**.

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
DNET_Diag.exe --config acme.json --connect            # config du client, connexion au démarrage
DNET_Diag.exe --ip 192.168.1.10                       # remplace l'adresse de l'automate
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
| **Chercher un code** | Dictionnaire consultable des codes d’état DeviceNet 65 à 99 avec cause et action; un code inconnu renvoie au manuel 1769-UM009. |
| **Rédiger le rapport** | CSV du journal et des compteurs, rapport PDF et un bouton **Copier résumé** qui met un texte court dans le presse-papiers pour ton rapport d’intervention. |
| **Travailler en sécurité** | En **lecture seule** par défaut. La seule écriture est la remise à zéro des compteurs, désactivée tant que `"write_enabled": true` n’est pas dans la config, et confirmée à l’écran. |
| **Travailler partout** | EtherNet/IP (CompactLogix : IP seule; ControlLogix : IP et slot) ou DF1 série par RS-232 ou adaptateur USB-série. La lecture se fait dans un thread séparé, avec reconnexion automatique et indicateur de latence. |

Si le standard n’est pas installé dans l’automate, l’outil le dit clairement et affiche quand même l’état du scanner au lieu de planter. Si le standard installé est plus récent que ce que l’outil supporte, il avertit.

## Captures d’écran

### Ton réseau d’un coup d’œil

Le bandeau et la grille des noeuds. Ici, le noeud 16 est absent (code 78) depuis 17 minutes. Mode démo, thème sombre.

![Grille des noeuds avec une faute active sur le noeud 16, thème sombre](docs/images/noeuds-dark.png)

### Cause probable et quoi faire

Un clic sur un noeud affiche la cause et les actions recommandées, depuis combien de temps la faute est active et combien de fois elle est survenue depuis le dernier reset.

![Détail d'un noeud avec cause probable et action recommandée](docs/images/detail-noeud-dark.png)

### Le journal des 20 dernières fautes

De la plus récente à la plus ancienne, avec les heures d’apparition et de disparition et la durée de chaque faute. La faute active est en rouge.

![Journal des fautes, thème sombre](docs/images/journal-dark.png)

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
| **EtherNet/IP** | Par défaut. Entre l’adresse IP de l’automate. Pour un dépannage rapide, un câble Ethernet direct et une IP fixe sur le portable suffisent. |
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

- **Installer et configurer :** [guide du standard automate](docs/STANDARD.md), [config d’exemple (EtherNet/IP)](config/exemple_client.json), [config d’exemple (série)](config/exemple_serie.json).
- **Développer et contribuer :** [guide de contribution](CONTRIBUTING.md); lance les tests avec `python -m pytest -q` (sous Linux sans écran : `xvfb-run -a python -m pytest -q`).
- **Suivre le projet :** [journal des changements](CHANGELOG.md), [releases](https://github.com/Installation-04/DNETTOOL/releases), [suivi des issues](https://github.com/Installation-04/DNETTOOL/issues) et [politique de sécurité](SECURITY.md).

Les retours du terrain sont la contribution la plus utile en ce moment : une capture d’écran ou le message exact d’un vrai automate aide plus que tout.

## Licence

DNET Diag est publié sous [licence MIT](LICENSE). C’est une aide au diagnostic : il ne remplace ni la documentation de l’automate ni les procédures de sécurité de l’usine.
