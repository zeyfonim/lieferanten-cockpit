"""Plotly-Diagramme in einheitlichem Stil. Hier wird nur gezeichnet, nicht gerechnet."""

import math

import plotly.graph_objects as go

from src import format_de as f
from src import kalkulation as kalk
from src.bestellmenge import Jahresplan
from src.gestaltung import LINIE as GITTER
from src.gestaltung import TEXT, TEXT_LEISE

# Werkzeugleiste von Plotly ausblenden, Hinweise beim Zeigen bleiben
EINSTELLUNGEN = {"displayModeBar": False}

# Feste Reihenfolge; auch bei Farbfehlsichtigkeit unterscheidbar.
LIEFERANTEN_FARBEN = [
    "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647",
]
WEITERE_LIEFERANTEN = "#999999"
# Mehr Linien oder Balken liest niemand. Die Tabellen daneben zeigen immer alle.
HOECHSTENS = 8

# Kostenbausteine sind keine Lieferanten, daher Abstufungen der Akzentfarbe.
BAUSTEIN_FARBEN = {
    "Ware nach Skonto": "#1f4e79",
    "Importfracht": "#84a9cd",
    "Zoll": "#cfdeec",
    "Lieferung & Abwicklung": "#707070",
}


def farben_je_lieferant(nummern: dict[str, int]) -> dict[str, str]:
    """Übersetzt die feste Farbnummer jedes Lieferanten in eine Farbe."""
    return {
        lieferant_id: LIEFERANTEN_FARBEN[n] if n < len(LIEFERANTEN_FARBEN) else WEITERE_LIEFERANTEN
        for lieferant_id, n in nummern.items()
    }


def kurz(name: str, laenge: int = 26) -> str:
    """Sehr lange Namen würden das Diagramm zusammendrücken."""
    return name if len(name) <= laenge else name[: laenge - 1].rstrip() + "…"


def _achse_lieferanten(fig: go.Figure, ids: list[str], namen: list[str]) -> None:
    """Die Achse arbeitet mit IDs, angezeigt werden die Namen (zwei gleiche wären sonst ein Balken)."""
    fig.update_yaxes(
        type="category", tickvals=ids, ticktext=[kurz(n) for n in namen],
        categoryorder="array", categoryarray=ids[::-1], showgrid=False,
    )


def _stil(fig: go.Figure, hoehe: int, legende: bool) -> go.Figure:
    fig.update_layout(
        height=hoehe,
        separators=",.",  # deutsches Zahlenformat
        font=dict(color=TEXT, size=13, family='"Source Sans", sans-serif'),
        plot_bgcolor="white",
        paper_bgcolor="white",
        margin=dict(l=10, r=20, t=44 if legende else 10, b=10),
        showlegend=legende,
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, traceorder="normal", title=None),
        hoverlabel=dict(bgcolor="white", font=dict(color=TEXT)),
        bargap=0.45,
    )
    fig.update_xaxes(gridcolor=GITTER, zeroline=False, tickfont_color=TEXT_LEISE, automargin=True)
    fig.update_yaxes(gridcolor=GITTER, zeroline=False, tickfont_color=TEXT_LEISE, automargin=True)
    return fig


def kostenaufbau(kalkulationen: list[kalk.Kalkulation]) -> go.Figure:
    """Gestapelte Balken: Woraus besteht der Einstandspreis je Lieferant?"""
    ids = [k.angebot.lieferant_id for k in kalkulationen]
    namen = [k.angebot.lieferant for k in kalkulationen]
    fig = go.Figure()
    for baustein, farbe in BAUSTEIN_FARBEN.items():
        werte = [kalk.kostenanteile_je_stueck(k)[baustein] for k in kalkulationen]
        fig.add_bar(
            y=ids, x=werte, name=baustein, orientation="h",
            marker=dict(color=farbe, line=dict(color="white", width=2)),
            customdata=[[f.euro(w), n] for w, n in zip(werte, namen)],
            hovertemplate="%{customdata[1]}<br>" + baustein + ": %{customdata[0]}<extra></extra>",
        )
    stellen = f.stellen([k.einstandspreis for k in kalkulationen])
    for k in kalkulationen:
        fig.add_annotation(
            y=k.angebot.lieferant_id, x=k.einstandspreis, text=f"<b>{f.euro(k.einstandspreis, stellen)}</b>",
            showarrow=False, xanchor="left", xshift=6,
        )
    hoechster = max(k.einstandspreis for k in kalkulationen)
    fig.update_layout(barmode="stack")
    fig.update_xaxes(range=[0, hoechster * 1.2], tickformat=",.2f", ticksuffix=" €", nticks=7,
                     title="Euro je Stück")
    _achse_lieferanten(fig, ids, namen)
    return _stil(fig, 130 + 46 * len(kalkulationen), legende=True)


def _mengen_punkte(von: float, bis: float, anzahl: int = 160) -> list[int]:
    """Gleichmäßig verteilte Mengen auf der logarithmischen Achse."""
    if von >= bis:
        return [von]
    schritt = (math.log(bis) - math.log(von)) / (anzahl - 1)
    return sorted({round(math.exp(math.log(von) + i * schritt)) for i in range(anzahl)})


def _mengen_mit_stufen(a: kalk.Angebot, start: int, ende: int) -> list[int | None]:
    """Punkte einer Linie. An einer Preisstufe springt der Preis: None unterbricht dort die Linie."""
    stufen = [ab for ab, _ in a.staffeln if start < ab <= ende]
    mengen = []
    for links, rechts in zip([start, *stufen], [*(ab - 1 for ab in stufen), ende]):
        mengen += _mengen_punkte(links, rechts) + [None]
    return mengen[:-1]


def _mengen_achse(fig: go.Figure, von: int, bis: int) -> None:
    """Logarithmische Achse mit runden Mengen."""
    marken = [m for z in range(10) for m in (10**z, 2 * 10**z, 5 * 10**z) if von <= m <= bis]
    if len(marken) > 9:  # bei sehr großen Mengen nur 1, 10, 100 ...
        marken = [m for m in marken if str(m)[0] == "1"]
    fig.update_xaxes(
        type="log", range=[math.log10(von), math.log10(bis)], title="Bestellmenge (Stück)",
        tickvals=marken, ticktext=[f.zahl(m) for m in marken],
    )


def _preislinien(fig: go.Figure, angebote: list[kalk.Angebot], preis, von: int, bis: int, farben: dict[str, str]) -> None:
    """Je Lieferant eine Linie; gepunktet = unter seiner Mindestmenge."""
    for a in angebote:
        grenze = min(max(a.mindestmenge, von), bis)
        for start, ende, strich in [(von, grenze, "dot"), (grenze, bis, "solid")]:
            if start >= ende:
                continue
            mengen = _mengen_mit_stufen(a, start, ende)
            fig.add_scatter(
                x=mengen, y=[m and preis(a, m) for m in mengen], mode="lines", name=kurz(a.lieferant),
                legendgroup=a.lieferant_id, showlegend=strich == "solid" or grenze >= bis,
                line=dict(color=farben[a.lieferant_id], width=2, dash=strich),
                customdata=[[f.zahl(m), f.euro(preis(a, m))] if m else None for m in mengen],
                hovertemplate=f"{a.lieferant}<br>%{{customdata[0]}} Stück: %{{customdata[1]}}"
                              + (" (unter Mindestmenge)" if strich == "dot" else "")
                              + "<extra></extra>",
            )


def _wechselpunkte(fig: go.Figure, wechsel: list[kalk.Mengenbereich], preis) -> None:
    """Punkte an den Mengen, ab denen ein anderer Lieferant am günstigsten ist."""
    tiefer = False
    for i, bereich in enumerate(wechsel):
        hoehe = preis(bereich.sieger[0], bereich.von)
        fig.add_scatter(
            x=[bereich.von], y=[hoehe], mode="markers", showlegend=False,
            marker=dict(color=TEXT, size=10, line=dict(color="white", width=2)),
            hovertemplate=f"Ab {f.zahl(bereich.von)} Stück: "
                          f"{' und '.join(a.lieferant for a in bereich.sieger)}<extra></extra>",
        )
        # Unter dem günstigsten Preis verläuft keine Linie, dort stört die Beschriftung nicht.
        # Liegen zwei Punkte eng beieinander, rückt die zweite Beschriftung eine Zeile tiefer.
        tiefer = i > 0 and bereich.von / wechsel[i - 1].von < 2.3 and not tiefer
        # Folgt gleich der nächste Punkt, steht die Beschriftung links davon, um keine Linie zu verdecken.
        eng = i + 1 < len(wechsel) and wechsel[i + 1].von / bereich.von < 1.6
        fig.add_annotation(
            xanchor="right" if eng else "center", xshift=8 if eng else 0,
            x=math.log10(bereich.von), y=hoehe, yshift=-36 if tiefer else -16, showarrow=False,
            text=f"ab {f.zahl(bereich.von)}", bgcolor="rgba(255,255,255,0.8)", borderpad=1,
        )


def _aktuelle_menge(fig: go.Figure, menge: int, von: int, bis: int) -> None:
    """Gestrichelte Linie mit Beschriftung, die am Rand nicht abgeschnitten wird."""
    fig.add_vline(x=menge, line=dict(color=TEXT_LEISE, width=1, dash="dash"))
    lage = math.log(menge / von) / math.log(bis / von)  # 0 = linker Rand, 1 = rechter Rand
    fig.add_annotation(
        x=math.log10(menge), y=1, yref="paper", yanchor="bottom",
        xanchor="left" if lage < 0.15 else "right" if lage > 0.85 else "center",
        text=f"aktuell: {f.zahl(menge)} Stück", showarrow=False, font_color=TEXT_LEISE,
    )


def _preisspanne(angebote: list[kalk.Angebot], preis, menge: int, von: int, bis: int) -> list[float]:
    """Sichtbarer Preisbereich. Sehr kleine Mengen haben extrem hohe Preise; sie sollen das Bild nicht stauchen."""
    unten = min(preis(a, m) for a in angebote for m in [bis, *(ab for ab, _ in a.staffeln if von <= ab <= bis)])
    oben = max(preis(a, min(max(a.mindestmenge, von), bis)) for a in angebote)
    oben = max([oben] + [preis(a, menge) for a in angebote if menge >= a.mindestmenge])
    rand = (oben - unten) * 0.08 or unten * 0.05
    return [unten - 2 * rand, oben + rand]


def preis_nach_menge(
    angebote: list[kalk.Angebot], menge: int, kurs: float, frachtfaktor: float,
    bereiche: list[kalk.Mengenbereich], farben: dict[str, str],
) -> go.Figure:
    """Einstandspreis nach Menge für höchstens HOECHSTENS Lieferanten.

    Zuerst kommen die Sieger der Bereiche, dann die günstigsten bei der aktuellen Menge.
    """
    def preis(angebot, stueck):
        return kalk.kalkuliere(angebot, stueck, kurs, frachtfaktor).einstandspreis

    if len(angebote) > HOECHSTENS:
        sieger = {b.sieger[0].lieferant_id for b in bereiche if b.sieger}
        angebote = sorted(angebote, key=lambda a: (a.lieferant_id not in sieger, menge < a.mindestmenge,
                                                   preis(a, menge)))[:max(HOECHSTENS, len(sieger))]

    # Der erste Bereich mit einem Sieger ist nur der Beginn der Lieferbarkeit, kein Wechsel.
    wechsel = [b for b in bereiche if b.sieger][1:]
    von = max(1, min([100, menge] + [b.von // 2 for b in wechsel]))
    bis = max([5000, menge * 2] + [b.von * 2 for b in wechsel])

    fig = go.Figure()
    _preislinien(fig, angebote, preis, von, bis, farben)
    _wechselpunkte(fig, wechsel, preis)
    _aktuelle_menge(fig, menge, von, bis)
    _mengen_achse(fig, von, bis)
    fig.update_yaxes(range=_preisspanne(angebote, preis, menge, von, bis), tickformat=",.2f", ticksuffix=" €",
                     title="Einstandspreis je Stück")
    _stil(fig, 440, legende=True)
    fig.update_layout(margin_t=70, legend_y=1.08)
    return fig


def jahreskosten_nach_menge(
    plaene: list[Jahresplan], kosten_bei, farben: dict[str, str], grenze: int | None = None
) -> go.Figure:
    """Jahreskosten nach Bestellmenge, Punkt = optimale Menge. kosten_bei(angebot, menge) liefert den Wert.

    grenze: größte erlaubte Bestellung, als gestrichelte Linie.

    Jeder Plan ist das Optimum eines Lieferanten, der günstigste zuerst.
    """
    bedarf = plaene[0].jahresbedarf
    von = max(1, min(max(p.kalkulation.angebot.mindestmenge, p.menge // 10) for p in plaene))
    bis = max(bedarf, von + 1)
    werte = [p.jahreskosten for p in plaene]
    fig = go.Figure()
    for p in plaene:
        a = p.kalkulation.angebot
        mengen = _mengen_mit_stufen(a, max(a.mindestmenge, von), bedarf)
        kosten = [m and kosten_bei(a, m) for m in mengen]
        fig.add_scatter(
            x=mengen, y=kosten, mode="lines", name=kurz(a.lieferant), legendgroup=a.lieferant_id,
            line=dict(color=farben[a.lieferant_id], width=2),
            customdata=[[f.zahl(m), f.euro(k)] if m else None for m, k in zip(mengen, kosten)],
            hovertemplate=f"{a.lieferant}<br>%{{customdata[0]}} Stück je Bestellung: %{{customdata[1]}} im Jahr<extra></extra>",
        )
    for p in plaene:
        a = p.kalkulation.angebot
        fig.add_scatter(
            x=[p.menge], y=[p.jahreskosten], mode="markers", showlegend=False, legendgroup=a.lieferant_id,
            marker=dict(color=farben[a.lieferant_id], size=11, line=dict(color="white", width=2)),
            hovertemplate=f"{a.lieferant}<br>Optimal: {f.zahl(p.menge)} Stück, {f.euro(p.jahreskosten)} im Jahr<extra></extra>",
        )
    if grenze:
        fig.add_vline(x=grenze, line=dict(color=TEXT_LEISE, width=1, dash="dash"))
        fig.add_annotation(
            x=math.log10(grenze), y=1, yref="paper", yanchor="bottom", xanchor="right",
            text=f"höchstens {f.zahl(grenze)} Stück", showarrow=False, font_color=TEXT_LEISE,
        )
    # Die Kurven steigen links steil an. Das soll den wichtigen Bereich nicht stauchen.
    hoehe = max(max(werte) - min(werte), 0.12 * min(werte))
    _mengen_achse(fig, von, bis)
    fig.update_yaxes(range=[min(werte) - 0.15 * hoehe, max(werte) + 0.4 * hoehe], tickformat=",.0f", ticksuffix=" €",
                     title="Kosten im Jahr")
    _stil(fig, 380, legende=True)
    if grenze:  # Platz für die Beschriftung zwischen Bild und Legende
        fig.update_layout(margin_t=70, legend_y=1.08)
    return fig


def balken_je_lieferant(
    ids: list[str], namen: list[str], werte: list[float], farben: dict[str, str],
    beschriftung, obergrenze: float | None = None,
) -> go.Figure:
    """Ein Balken je Lieferant, direkt beschriftet. beschriftung formatiert den Wert."""
    texte = [beschriftung(w) for w in werte]
    fig = go.Figure(go.Bar(
        y=ids, x=werte, orientation="h", marker_color=[farben[i] for i in ids], customdata=namen,
        text=texte, textposition="outside", textfont_color=TEXT, cliponaxis=False,
        hovertemplate="%{customdata}: %{text}<extra></extra>",
    ))
    fig.update_xaxes(range=[0, obergrenze or (max(werte) or 1) * 1.25], showticklabels=False, showgrid=False)
    _achse_lieferanten(fig, ids, namen)
    return _stil(fig, 40 + 42 * len(ids), legende=False)


def volumen_je_monat(
    monate: list[str], reihen: list[tuple[str, str, list[float]]], farben: dict[str, str]
) -> go.Figure:
    """Gestapelte Säulen je Monat ('2026-03'). reihen: (lieferant_id, Name, Werte je Monat).

    Lieferanten ohne eigene Farbe wären nicht zu unterscheiden, sie werden zusammengefasst.
    """
    ohne_farbe = [r for r in reihen if farben[r[0]] == WEITERE_LIEFERANTEN]
    if len(ohne_farbe) > 1:
        summe = [sum(werte) for werte in zip(*(r[2] for r in ohne_farbe))]
        reihen = [r for r in reihen if r not in ohne_farbe]
        reihen.append((ohne_farbe[0][0], f"{len(ohne_farbe)} weitere Lieferanten", summe))
    fig = go.Figure()
    for lieferant_id, name, werte in reihen:
        fig.add_bar(
            x=monate, y=werte, name=kurz(name),
            marker=dict(color=farben[lieferant_id], line=dict(color="white", width=2)),
            customdata=[[f.euro(w), f.monat(m)] for w, m in zip(werte, monate)],
            hovertemplate="%{customdata[1]}<br>" + name + ": %{customdata[0]}<extra></extra>",
        )
    fig.update_layout(barmode="stack")
    # Bei langen Zeiträumen nur jeden zweiten, dritten ... Monat beschriften
    gezeigt = monate[:: math.ceil(len(monate) / 12)]
    # Das Jahr steht nur dort, wo es wechselt. Reicht der Platz nicht, dreht Plotly die Beschriftung.
    texte = [f.monat(m).replace(" ", "<br>") if i == 0 or m[:4] != gezeigt[i - 1][:4] else f.monat(m).split()[0]
             for i, m in enumerate(gezeigt)]
    fig.update_xaxes(type="category", showgrid=False, autotickangles=[0, 90], tickvals=gezeigt, ticktext=texte)
    fig.update_yaxes(tickformat=",.0f", ticksuffix=" €", title="Einkaufsvolumen", nticks=6)
    return _stil(fig, 360, legende=True)
