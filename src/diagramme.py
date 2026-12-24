"""Plotly-Diagramme in einheitlichem Stil. Hier wird nur gezeichnet, nicht gerechnet."""

import math

import plotly.graph_objects as go

from src import format_de as f
from src import kalkulation as kalk

AKZENT = "#1f4e79"
TEXT = "#191919"
TEXT_LEISE = "#666666"
GITTER = "#e6e6e6"

# Feste Reihenfolge; auch bei Farbfehlsichtigkeit unterscheidbar.
LIEFERANTEN_FARBEN = [
    "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647",
]
WEITERE_LIEFERANTEN = "#999999"

# Kostenbausteine sind keine Lieferanten, daher Abstufungen der Akzentfarbe.
BAUSTEIN_FARBEN = {
    "Ware nach Skonto": "#1f4e79",
    "Importfracht": "#84a9cd",
    "Zoll": "#cfdeec",
    "Lieferung & Abwicklung": "#707070",
}


def farben_je_lieferant(lieferant_ids: list[str]) -> dict[str, str]:
    """Jeder Lieferant bekommt nach seiner Position in der Stammdatenliste eine feste Farbe."""
    return {
        lieferant_id: LIEFERANTEN_FARBEN[i] if i < len(LIEFERANTEN_FARBEN) else WEITERE_LIEFERANTEN
        for i, lieferant_id in enumerate(lieferant_ids)
    }


def _stil(fig: go.Figure, hoehe: int, legende: bool) -> go.Figure:
    fig.update_layout(
        height=hoehe,
        separators=",.",  # deutsches Zahlenformat
        font=dict(color=TEXT, size=13),
        plot_bgcolor="white",
        paper_bgcolor="white",
        margin=dict(l=10, r=20, t=40 if legende else 10, b=10),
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
    namen = [k.angebot.lieferant for k in kalkulationen]
    fig = go.Figure()
    for baustein, farbe in BAUSTEIN_FARBEN.items():
        werte = [kalk.kostenanteile_je_stueck(k)[baustein] for k in kalkulationen]
        fig.add_bar(
            y=namen, x=werte, name=baustein, orientation="h",
            marker=dict(color=farbe, line=dict(color="white", width=2)),
            customdata=[f.euro(w, 4) for w in werte],
            hovertemplate="%{y}<br>" + baustein + ": %{customdata}<extra></extra>",
        )
    for k in kalkulationen:
        fig.add_annotation(
            y=k.angebot.lieferant, x=k.einstandspreis, text=f"<b>{f.euro(k.einstandspreis)}</b>",
            showarrow=False, xanchor="left", xshift=6,
        )
    hoechster = max(k.einstandspreis for k in kalkulationen)
    fig.update_layout(barmode="stack")
    fig.update_xaxes(range=[0, hoechster * 1.12], tickformat=",.2f", ticksuffix=" €")
    fig.update_yaxes(autorange="reversed", showgrid=False)
    return _stil(fig, 130 + 60 * len(kalkulationen), legende=True)


def _mengen_punkte(von: float, bis: float, anzahl: int = 160) -> list[int]:
    """Gleichmäßig verteilte Mengen auf der logarithmischen Achse."""
    schritt = (math.log(bis) - math.log(von)) / (anzahl - 1)
    return sorted({round(math.exp(math.log(von) + i * schritt)) for i in range(anzahl)})


def preis_nach_menge(
    angebote: list[kalk.Angebot], menge: int, kurs: float, frachtfaktor: float,
    schnittpunkte: list[tuple[kalk.Angebot, kalk.Angebot, int]], farben: dict[str, str],
) -> go.Figure:
    """Einstandspreis nach Menge; gepunktet = unter der Mindestmenge des Lieferanten."""
    def preis(angebot, stueck):
        return kalk.kalkuliere(angebot, stueck, kurs, frachtfaktor).einstandspreis

    kritische_mengen = [m for _, _, m in schnittpunkte]
    von = max(1, min([100, menge] + [m // 2 for m in kritische_mengen]))
    bis = max([5000, menge * 2] + [m * 2 for m in kritische_mengen])

    fig = go.Figure()
    for a in angebote:
        grenze = min(max(a.mindestmenge, von), bis)
        for start, ende, strich in [(von, grenze, "dot"), (grenze, bis, "solid")]:
            if start >= ende:
                continue
            mengen = _mengen_punkte(start, ende)
            fig.add_scatter(
                x=mengen, y=[preis(a, m) for m in mengen], mode="lines", name=a.lieferant,
                legendgroup=a.lieferant_id, showlegend=strich == "solid",
                line=dict(color=farben[a.lieferant_id], width=2, dash=strich),
                customdata=[[f.zahl(m), f.euro(preis(a, m), 4)] for m in mengen],
                hovertemplate=f"{a.lieferant}<br>%{{customdata[0]}} Stück: %{{customdata[1]}}"
                              + (" (unter Mindestmenge)" if strich == "dot" else "")
                              + "<extra></extra>",
            )
    for a, vergleich, stueck in schnittpunkte:
        fig.add_scatter(
            x=[stueck], y=[preis(vergleich, stueck)], mode="markers+text", showlegend=False,
            text=[f"{f.zahl(stueck)} Stück"], textposition="top right", textfont=dict(color=TEXT),
            marker=dict(color=TEXT, size=10, line=dict(color="white", width=2)),
            hovertemplate=f"Break-even {a.lieferant} / {vergleich.lieferant}: "
                          f"{f.zahl(stueck)} Stück<extra></extra>",
        )
    fig.add_vline(x=menge, line=dict(color=TEXT_LEISE, width=1, dash="dash"))
    fig.add_annotation(
        x=math.log10(menge), y=1, yref="paper", yanchor="top", xanchor="left", xshift=4,
        text=f"aktuell: {f.zahl(menge)} Stück", showarrow=False, font_color=TEXT_LEISE,
    )

    # Sehr kleine Mengen haben extrem hohe Preise; sie sollen das Bild nicht stauchen.
    unten = min(preis(a, bis) for a in angebote)
    oben = max(preis(a, min(max(a.mindestmenge, von), bis)) for a in angebote)
    oben = max([oben] + [preis(a, menge) for a in angebote if menge >= a.mindestmenge])
    rand = (oben - unten) * 0.08 or unten * 0.05
    marken = [m for z in range(8) for m in (10**z, 2 * 10**z, 5 * 10**z) if von <= m <= bis]
    fig.update_xaxes(
        type="log", range=[math.log10(von), math.log10(bis)], title="Bestellmenge (Stück)",
        tickvals=marken, ticktext=[f.zahl(m) for m in marken],
    )
    fig.update_yaxes(range=[unten - rand, oben + rand], tickformat=",.2f", ticksuffix=" €",
                     title="Einstandspreis je Stück")
    return _stil(fig, 440, legende=True)


def balken_je_lieferant(
    ids: list[str], namen: list[str], werte: list[float], farben: dict[str, str],
    beschriftung, obergrenze: float | None = None,
) -> go.Figure:
    """Ein Balken je Lieferant, direkt beschriftet. beschriftung formatiert den Wert."""
    texte = [beschriftung(w) for w in werte]
    fig = go.Figure(go.Bar(
        y=namen, x=werte, orientation="h", marker_color=[farben[i] for i in ids],
        text=texte, textposition="outside", textfont_color=TEXT, cliponaxis=False,
        hovertemplate="%{y}: %{text}<extra></extra>",
    ))
    fig.update_xaxes(range=[0, obergrenze or (max(werte) or 1) * 1.2], showticklabels=False, showgrid=False)
    fig.update_yaxes(autorange="reversed", showgrid=False)
    return _stil(fig, 50 + 50 * len(ids), legende=False)


def volumen_je_monat(
    monate: list[str], reihen: list[tuple[str, str, list[float]]], farben: dict[str, str]
) -> go.Figure:
    """Gestapelte Säulen je Monat. reihen: (lieferant_id, Name, Werte je Monat)."""
    fig = go.Figure()
    for lieferant_id, name, werte in reihen:
        fig.add_bar(
            x=monate, y=werte, name=name,
            marker=dict(color=farben[lieferant_id], line=dict(color="white", width=2)),
            customdata=[f.euro(w) for w in werte],
            hovertemplate="%{x}<br>" + name + ": %{customdata}<extra></extra>",
        )
    fig.update_layout(barmode="stack")
    fig.update_xaxes(type="category", showgrid=False)
    fig.update_yaxes(tickformat=",.0f", ticksuffix=" €")
    return _stil(fig, 360, legende=True)
