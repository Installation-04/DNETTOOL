# Politique de sécurité

## Signaler une vulnérabilité
**Ne crée pas d'issue publique.** Utilise le signalement privé de GitHub (onglet *Security* → *Report a vulnerability*) ou écris à l'adresse indiquée dans le profil du mainteneur.

Inclus : description, étapes de reproduction, version, impact. Nous accusons réception sous 7 jours et visons un correctif rapide, avec divulgation coordonnée.

## Versions supportées
Pendant la préversion, seule la branche `main` reçoit des correctifs.

## Portée
Sont visées : exécution de code ou lecture de fichiers via un fichier de config ou un nom de tag malveillant, écriture non voulue dans l'automate, fuite de données dans les exports (CSV, PDF, presse-papiers). Ne sont pas visées : attaques nécessitant un accès administrateur au poste, accès physique à l'automate, réseau industriel non segmenté.

## Bonnes pratiques pour les exploitants
- La seule écriture possible dans l'automate est la remise à zéro des compteurs (`DNET_ResetCmd`). Elle est disponible par défaut, toujours confirmée à l'écran, et peut être désactivée par site (« Autoriser le reset des compteurs » dans les réglages du client) pour garder l'outil en lecture seule.
- Ne branche pas un portable sur un réseau de production sans l'accord du client; EtherNet/IP et DF1 n'ont pas d'authentification.
- Les mises à jour sont téléchargées depuis les releases GitHub de ce dépôt et vérifiées avec leur somme SHA-256 avant d'être lancées. Les programmes ne sont pas encore signés (SmartScreen peut avertir).
- Les réglages des clients (adresses IP, noms de noeuds) sont gardés dans le dossier de données de ton profil et peuvent être exportés en fichier : ne publie pas ces fichiers.
