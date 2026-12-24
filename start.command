#!/bin/bash
# Startet das Lieferanten-Cockpit per Doppelklick. Beim ersten Start werden die Pakete installiert.
cd "$(dirname "$0")" || exit 1

ende() {
  echo
  echo "$1"
  read -r -p "Zum Schließen die Eingabetaste drücken." _
  exit 1
}

# Homebrew und python.org liegen beim Doppelklick nicht immer im Suchpfad.
export PATH="/opt/homebrew/bin:/usr/local/bin:/Library/Frameworks/Python.framework/Versions/Current/bin:$PATH"

if [ ! -x .venv/bin/python ] || ! .venv/bin/python -c "" 2>/dev/null; then
  PYTHON=""
  for kandidat in python3.14 python3.13 python3.12 python3; do
    if command -v "$kandidat" >/dev/null && "$kandidat" -c "import sys; sys.exit(sys.version_info < (3, 12))" 2>/dev/null; then
      PYTHON="$kandidat"
      break
    fi
  done
  [ -n "$PYTHON" ] || ende "Python 3.12 oder neuer fehlt. Bitte von https://www.python.org/downloads/ installieren."
  echo "Erster Start: Die Umgebung wird angelegt."
  "$PYTHON" -m venv --clear .venv || ende "Die Umgebung konnte nicht angelegt werden."
fi

# Nur installieren, wenn sich requirements.txt seit dem letzten Mal geändert hat.
# Die Pakete zum Testen (requirements-dev.txt) braucht die App nicht.
if ! cmp -s requirements.txt .venv/installiert.txt; then
  echo "Pakete werden installiert. Das dauert ein bis zwei Minuten und braucht Internet."
  .venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt \
    || ende "Die Installation ist fehlgeschlagen. Bitte die Internetverbindung prüfen und neu starten."
  cp requirements.txt .venv/installiert.txt
fi

# localhost: Die App hat keine Anmeldung und soll nicht im Netzwerk sichtbar sein.
echo "Das Lieferanten-Cockpit öffnet sich im Browser. Zum Beenden dieses Fenster schließen."
.venv/bin/python -m streamlit run app.py --server.address=localhost || ende "Die App wurde beendet. Bei einem Fehler steht der Grund oben."
