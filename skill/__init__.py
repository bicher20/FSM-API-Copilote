"""nomadia_copilote — le skill FSM-API-Copilote installé comme paquet Python.

Commandes installées : `nomadia` (= scripts/nomadia.py) et `nomadia-mcp` (= scripts/mcp_server.py).
Les scripts restent des fichiers autonomes : ce module ne fait que les lancer.
"""
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "scripts")


def _run(script):
    if SCRIPTS not in sys.path:
        sys.path.insert(0, SCRIPTS)
    sys.argv[0] = os.path.join(SCRIPTS, script)
    runpy.run_path(sys.argv[0], run_name="__main__")


def cli():
    """`nomadia …` : demo, init, convert, doctor, run, snippet, mcp, map, scan, adapter…"""
    _run("nomadia.py")


def mcp():
    """`nomadia-mcp` : serveur MCP (stdio) pour Claude, Cursor, VS Code…"""
    _run("mcp_server.py")
