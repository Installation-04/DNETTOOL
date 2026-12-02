# DNET Diag

Outil de diagnostic DeviceNet (scanner 1769-SDN/B) pour CompactLogix / ControlLogix, plus le « standard DNET » à installer dans l'automate.

- `app/` — l'outil Windows (Python, pycomm3, CustomTkinter), lecture EtherNet/IP. UI en français.
- `plc/` — le standard côté automate: UDT, tags, routine ST et `make_l5x.py` qui génère les fichiers pour Studio 5000.
- `config/` — exemple de config client.
- `docs/STANDARD.md` — procédure d'installation chez un client.

## Essayer sans automate

```bash
cd app
pip install -r requirements.txt
python run_dnet_diag.py --demo            # ajouter --theme light pour le mode clair
```

Le mode démo simule: noeud 16 en code 78 (actif depuis ~17 min), des fautes passées avec heure d'apparition et de disparition, des compteurs variés.

## Utilisation réelle

```bash
python run_dnet_diag.py --config ../config/exemple_client.json --connect
```

L'outil est en lecture seule. Le bouton *Reset compteurs* (seule écriture: `DNET_ResetCmd`) n'est actif que si la config contient `"write_enabled": true`, et demande une confirmation.

### Liaison série (RS-232 / adaptateur USB-série)

```bash
python run_dnet_diag.py --config ../config/exemple_serie.json --connect      # ou: --serial COM3 --baud 19200
```

DF1 point à point, lecture par CIP encapsulé (commande PCCC 0Bh). Voir `docs/STANDARD.md` section 4.

## Générer les fichiers pour Studio 5000

```bash
python plc/make_l5x.py --scanner "Local:1" --program MainProgram --routine DNET_STATUS --controller-name PCL_200
```

Voir `docs/STANDARD.md`.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q                       # sous Linux sans écran: xvfb-run -a python -m pytest -q
```

Les tests d'UI se sautent d'eux-mêmes s'il n'y a pas d'affichage.

## Construire l'exe (Windows)

`build.bat` → `dist\DNET_Diag.exe`. Copier `config\exemple_client.json` à côté sous le nom `config.json`.
