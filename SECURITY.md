# Politique de sécurité

## Signaler une vulnérabilité
**Ne crée pas d'issue publique.** Utilise le signalement privé de GitHub (onglet *Security* → *Report a vulnerability*) ou écris à l'adresse indiquée dans le profil du mainteneur.

Inclus : description, étapes de reproduction, version, impact. Nous accusons réception sous 7 jours et visons un correctif rapide, avec divulgation coordonnée.

## Versions supportées
Pendant la préversion, seule la branche `main` reçoit des correctifs.

## Portée
Sont visées : exécution de code ou lecture de fichiers via un fichier de config ou un nom de tag malveillant, écriture non voulue dans l'automate, fuite de données dans les exports (CSV, PDF, presse-papiers). Ne sont pas visées : attaques nécessitant un accès administrateur au poste, accès physique à l'automate, réseau industriel non segmenté.

## Bonnes pratiques pour les exploitants
- L'outil est en **lecture seule** par défaut. La seule écriture possible est la remise à zéro des compteurs (`DNET_ResetCmd`), désactivée tant que « Autoriser le reset des compteurs » n'est pas coché dans les réglages du client, et confirmée à l'écran.
- Ne branche pas un portable sur un réseau de production sans l'accord du client; EtherNet/IP et DF1 n'ont pas d'authentification.
- Les réglages des clients (adresses IP, noms de noeuds) sont gardés dans le dossier de données de ton profil et peuvent être exportés en fichier : ne publie pas ces fichiers.
