"""Punto de entrada. Uso: python run.py [--auto]"""
import sys

from orquestador import main

if __name__ == "__main__":
    m = main(auto="--auto" in sys.argv)
    sys.exit(0 if m and m["pipeline_exitoso"] else 1)
