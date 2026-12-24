"""Online-Demo: Jeder Besucher arbeitet mit einer eigenen Datenbank, die nur vorübergehend besteht.

Eingeschaltet wird das mit DEMO_MODUS=1, als Umgebungsvariable oder in den Secrets von Streamlit.
Ohne DEMO_MODUS gibt es eine Datenbank in daten/cockpit.db.
"""

import os
import secrets
import tempfile
import time
from pathlib import Path

import streamlit as st

HINWEIS = ("Alles hier ist erfunden. Ihre Änderungen sehen nur Sie. Beim Neuladen der Seite beginnt die Demo "
           "von vorn. Bitte keine echten Firmendaten eingeben.")
ORDNER = Path(tempfile.gettempdir()) / "lieferanten-cockpit-demo"
AUFBEWAHREN = 24 * 60 * 60  # Sekunden ohne Nutzung, danach wird gelöscht


def aktiv() -> bool:
    """Die Umgebungsvariable hat Vorrang. Eine fehlende secrets.toml ist kein Fehler."""
    wert = os.environ.get("DEMO_MODUS")
    if wert is None and st.secrets.load_if_toml_exists():
        wert = st.secrets.get("DEMO_MODUS")
    return str(wert).strip().lower() in ("1", "ja", "true")


def _aufraeumen() -> None:
    for datei in ORDNER.glob("*.db"):
        try:
            if time.time() - datei.stat().st_mtime > AUFBEWAHREN:
                datei.unlink()
        except FileNotFoundError:
            pass  # Eine andere Sitzung hat gerade dasselbe gelöscht.


def pfad() -> Path:
    """Die Datenbank dieses Besuchers. Den zufälligen Namen kennt nur seine Sitzung auf dem Server."""
    if "demo_datei" not in st.session_state:
        ORDNER.mkdir(mode=0o700, parents=True, exist_ok=True)
        _aufraeumen()
        st.session_state["demo_datei"] = f"{secrets.token_hex(16)}.db"
    datei = ORDNER / st.session_state["demo_datei"]
    if datei.exists():
        os.utime(datei)  # Wer noch arbeitet, dessen Daten bleiben.
    return datei
