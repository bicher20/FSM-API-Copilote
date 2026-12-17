"""Lance un script du skill en transformant les erreurs courantes d'utilisation en un message clair d'une ligne.

Un développeur qui se trompe de chemin ou passe un JSON cassé doit lire quoi corriger, pas une trace Python.
Les autres erreurs (vrais bugs) gardent leur trace complète, à joindre à un signalement.
"""
import json
import os
import runpy
import sys


def friendly(exc):
    """Message d'une ligne pour une erreur d'utilisation, ou None si c'est un vrai bug."""
    if isinstance(exc, IsADirectoryError):
        return f"[ERROR] « {exc.filename} » est un dossier : indiquer un fichier."
    if isinstance(exc, (FileExistsError, NotADirectoryError)):
        return f"[ERROR] « {exc.filename} » est un fichier : cette commande attend un DOSSIER (nouveau ou existant)."
    if isinstance(exc, FileNotFoundError):
        return f"[ERROR] fichier introuvable : {exc.filename} (vérifier le chemin, relatif au dossier courant {os.getcwd()})"
    if isinstance(exc, PermissionError):
        return f"[ERROR] accès refusé : {exc.filename}"
    if isinstance(exc, json.JSONDecodeError):
        return (f"[ERROR] JSON invalide, ligne {exc.lineno} colonne {exc.colno} : {exc.msg}. "
                "Vérifier le fichier (virgule en trop, guillemets, fichier tronqué ?).")
    if isinstance(exc, UnicodeDecodeError):
        return "[ERROR] le fichier n'est pas encodé en UTF-8 : le réenregistrer en UTF-8 (Excel : « CSV UTF-8 »)."
    return None


def run(script, args):
    sys.argv = [script, *args]
    sys.path.insert(0, os.path.dirname(script))
    try:
        runpy.run_path(script, run_name="__main__")
    except KeyboardInterrupt:
        print("\n[interrompu]")
        sys.exit(130)
    except Exception as e:  # noqa: BLE001
        msg = friendly(e)
        if msg is None:
            raise
        print(msg)
        sys.exit(1)


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2:])
