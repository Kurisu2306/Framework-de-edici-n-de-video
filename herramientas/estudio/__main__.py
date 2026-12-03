"""Punto de entrada: python -m estudio <comando>."""
import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
