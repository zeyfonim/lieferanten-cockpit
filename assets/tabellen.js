// 1. Meldet dem Stylesheet, welche Tabelle breiter ist als ihr Rahmen (Klasse lc-breit).
// 2. Sortiert Tabellen per Klick auf den Spaltenkopf: aufsteigend, absteigend, ursprüngliche Reihenfolge.
// Streamlit zeichnet Tabellen nach jeder Eingabe neu. Deshalb merkt sich dieses Skript die Sortierung
// je Tabelle und stellt sie wieder her. Tabellen mit mehreren Seiten sortiert Python.
(() => {
  if (window.lcSortieren) return;
  window.lcSortieren = true;
  const gemerkt = {}; // Seite und Spaltennamen -> [Spaltennummer, "ascending" oder "descending"]
  const TABELLEN = "[data-testid=stHtml] table.lc-tabelle";

  // Zahlen im Titel wie "Preis (50 %)" ändern sich, gehören aber nicht zum Namen der Tabelle.
  const name = (tabelle) =>
    location.pathname + [...tabelle.querySelectorAll("th")].map((k) => k.textContent.replace(/\d+/g, "")).join("|");

  function wert(zelle, istZahl) {
    const text = zelle.textContent.trim();
    if (!istZahl) {
      const datum = text.match(/^(\d{2})\.(\d{2})\.(\d{4})$/);
      return datum ? datum[3] + datum[2] + datum[1] : text;
    }
    const zahl = text.match(/^[+-]?\d[\d.]*(,\d+)?/); // 1.234,56 €
    return zahl ? parseFloat(zahl[0].replace(/\./g, "").replace(",", ".")) : null;
  }

  function anwenden(tabelle) {
    const koerper = tabelle.tBodies[0];
    const zeilen = [...koerper.rows];
    zeilen.forEach((z, i) => { z.dataset.platz ??= i; });
    const [spalte, richtung] = gemerkt[name(tabelle)] || [0, "none"];
    [...tabelle.querySelectorAll("th")].forEach((k, i) => k.setAttribute("aria-sort", i === spalte ? richtung : "none"));
    const istZahl = tabelle.querySelectorAll("th")[spalte].classList.contains("zahl");
    const faktor = richtung === "descending" ? -1 : 1;
    zeilen.sort((a, b) => {
      const ursprung = a.dataset.platz - b.dataset.platz;
      if (richtung === "none") return ursprung;
      const [x, y] = [wert(a.cells[spalte], istZahl), wert(b.cells[spalte], istZahl)];
      if (x === null || y === null) return (x === null) - (y === null) || ursprung; // ohne Wert immer unten
      const vergleich = istZahl ? x - y : x.localeCompare(y, "de", { numeric: true });
      return faktor * vergleich || ursprung;
    });
    koerper.append(...zeilen);
  }

  function klick(ereignis) {
    const kopf = ereignis.target.closest?.("th.sortierbar");
    const tabelle = kopf?.closest(TABELLEN);
    if (!tabelle || (ereignis.type === "keydown" && ereignis.key !== "Enter")) return;
    const folge = { none: "ascending", ascending: "descending", descending: "none" };
    gemerkt[name(tabelle)] = [kopf.cellIndex, folge[kopf.getAttribute("aria-sort")]];
    anwenden(tabelle);
  }
  document.addEventListener("click", klick);
  document.addEventListener("keydown", klick);

  // Meldet sich auch, wenn ein Bereich aufgeklappt oder das Fenster schmaler wird.
  const breite = new ResizeObserver((eintraege) => {
    for (const { target } of eintraege) {
      const rahmen = target.closest(".lc-rahmen");
      rahmen?.classList.toggle("lc-breit", rahmen.querySelector("table").offsetWidth > rahmen.clientWidth + 1);
    }
  });

  // Neu gezeichnete Tabellen haben noch keine nummerierten Zeilen und werden noch nicht beobachtet.
  new MutationObserver(() => {
    document.querySelectorAll(".lc-rahmen:not([data-beobachtet])").forEach((rahmen) => {
      rahmen.dataset.beobachtet = "";
      breite.observe(rahmen);
      breite.observe(rahmen.querySelector("table"));
    });
    document.querySelectorAll(TABELLEN).forEach((tabelle) => {
      const zeile = tabelle.tBodies[0]?.rows[0];
      if (zeile && zeile.dataset.platz === undefined && gemerkt[name(tabelle)]) anwenden(tabelle);
    });
  }).observe(document.body, { childList: true, subtree: true });
})();
