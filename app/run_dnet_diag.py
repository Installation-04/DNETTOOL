"""Lanceur (point d'entrée PyInstaller): python run_dnet_diag.py --demo"""
import sys

from dnet_diag.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
