# Contribuer à DNET Tool

Merci de ton intérêt ! Toute contribution est bienvenue : code, documentation, tests, retours de terrain (surtout des essais sur de vrais automates).

## Avant de commencer
- Lis le [README](README.md) et la [procédure du standard](docs/STANDARD.md).
- Pour un gros changement, ouvre d'abord une discussion ou une issue.

## Environnement de développement
```bash
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cd app && python run_dnet_diag.py --demo            # essayer sans automate (nom interne du paquet: dnet_diag)
cd .. && python -m pytest -q                        # Linux sans écran: xvfb-run -a python -m pytest -q
```
Sous Linux, `tkinter` vient du paquet système (`python3-tk`).

## Processus
1. Fork, puis une branche par sujet (`feat/...`, `fix/...`, `docs/...`).
2. Commits en [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
3. Avant la PR : tests verts, docs et `CHANGELOG.md` à jour.
4. Ouvre la PR en décrivant le *pourquoi*. Petites PR, un sujet à la fois.

## Versions
Chaque PR ajoute une ligne sous **[Non publié]** dans `CHANGELOG.md`. Une version (SemVer) se publie en mettant à jour `app/dnet_diag/__init__.py` et le `CHANGELOG.md`, puis soit en poussant le tag `vX.Y.Z`, soit depuis GitHub (*Actions → Release → Run workflow*, version sans le `v`, qui crée le tag) : le workflow *Release* construit l'application Windows, l'**installateur** (Inno Setup), l'archive portable et les sommes de contrôle, puis publie la release. L'application de chaque utilisateur la propose ensuite dans *Aide ▸ Rechercher les mises à jour…*.

La CI construit aussi l'installateur à chaque PR et fait une installation / désinstallation silencieuse (`scripts/test_installer.ps1`). Pour le construire à la main sous Windows : `build.bat` (PyInstaller + Inno Setup 6).

## Exigences
- **Écritures minimales.** Le reset des compteurs est la seule écriture. Toute nouvelle écriture dans l'automate doit passer par l'autorisation `write_enabled` des réglages du site, demander une confirmation à l'écran et être testée.
- Rien de spécifique à un client, à un slot ou à un nom de scanner codé en dur.
- Interface en français québécois, aspect Windows classique (tkinter/ttk standard: menus, boutons et boîtes de dialogue natifs) : « HMI » (pas « IHM »), « la switch » ou « l'interrupteur » (pas « le switch »), « du Gateway ».
- Les décodeurs et les protocoles doivent être testés (voir `app/tests/`, y compris le simulateur DF1).

## Licence
En contribuant, tu acceptes que ton travail soit publié sous licence MIT.

## Code de conduite
Sois respectueux et constructif. Le harcèlement n'est pas toléré.
