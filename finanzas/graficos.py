"""Gráficos Plotly pensados para pantallas de celular."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from finanzas import constantes as C

# Sin barra de herramientas ni zoom: en el celular el gráfico no debe "atrapar" el scroll.
CONFIG_PLOTLY = {"displayModeBar": False, "scrollZoom": False, "doubleClick": False, "responsive": True}
FUENTE = dict(family='system-ui, -apple-system, "Segoe UI", sans-serif', size=13, color=C.GRIS_TEXTO)


def porcentaje(fraccion: float, decimales: int = 0) -> str:
    """La RAE separa el signo % de la cifra con un espacio (no separable)."""
    return f"{fraccion * 100:.{decimales}f}\u00a0%"


def soles(valor: float, decimales: int = 2) -> str:
    # Espacio no separable: "S/" nunca queda en una línea y el número en otra.
    return f"S/\u00a0{valor:,.{decimales}f}"


def _base(fig: go.Figure, alto: int, leyenda: bool = False) -> go.Figure:
    fig.update_layout(
        height=alto,
        margin=dict(l=4, r=8, t=8 if not leyenda else 36, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=FUENTE,
        dragmode=False,
        showlegend=leyenda,
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0,
                    title=None, traceorder="normal", font=dict(color=C.GRIS_SECUNDARIO)),
        hoverlabel=dict(bgcolor="white", font=dict(color=C.GRIS_TEXTO, family=FUENTE["family"])),
        bargap=0.35,
    )
    fig.update_xaxes(fixedrange=True, showgrid=False, zeroline=False, tickfont=dict(color=C.GRIS_SECUNDARIO))
    fig.update_yaxes(fixedrange=True, zeroline=False, tickfont=dict(color=C.GRIS_SECUNDARIO))
    return fig


def leyenda(items: list[tuple[str, str]]) -> str:
    """Leyenda HTML (nombre, color) para poner sobre el gráfico.

    En pantallas angostas la leyenda de Plotly se apila y le roba ancho al gráfico;
    esta ocupa una sola línea que se acomoda sola.
    """
    import html

    return '<div class="fp-leyenda">' + "".join(
        f'<span><i style="background:{color}"></i>{html.escape(nombre)}</span>' for nombre, color in items
    ) + "</div>"


def ranking(rk: pd.DataFrame) -> go.Figure:
    """Barras horizontales de mayor a menor, con monto y % al lado de cada barra."""
    etiquetas = [f"{soles(m, 0)} · {porcentaje(p)}" for m, p in zip(rk["monto"], rk["pct"], strict=True)]
    fig = go.Figure(
        go.Bar(
            x=rk["monto"],
            y=rk["categoria"],
            orientation="h",
            marker=dict(color=C.AZUL, cornerradius=4),
            text=etiquetas,
            textposition="outside",
            textfont=dict(color=C.GRIS_TEXTO, size=12),
            cliponaxis=False,
            customdata=[porcentaje(p, 1) for p in rk["pct"]],
            hovertemplate="<b>%{y}</b><br>S/ %{x:,.2f} · %{customdata} del gasto<extra></extra>",
        )
    )
    _base(fig, alto=40 + 36 * len(rk))
    fig.update_yaxes(autorange="reversed", ticksuffix="  ", showgrid=False)
    # Espacio a la derecha para que la etiqueta "S/ 1,234 · 38%" nunca se corte.
    fig.update_xaxes(visible=False, range=[0, float(rk["monto"].max()) * 1.85])
    return fig


def dona_tipos(tipos: pd.DataFrame) -> go.Figure:
    total = float(tipos["monto"].sum())
    textos = [porcentaje(m / total) if total else "" for m in tipos["monto"]]
    fig = go.Figure(
        go.Pie(
            labels=tipos["tipo"],
            values=tipos["monto"],
            hole=0.62,
            sort=False,
            direction="clockwise",
            marker=dict(colors=[C.COLOR_TIPO[t] for t in tipos["tipo"]], line=dict(color="white", width=2)),
            text=textos,
            textinfo="text",
            textposition="outside",
            textfont=dict(color=C.GRIS_TEXTO, size=13),
            customdata=textos,
            hovertemplate="<b>%{label}</b><br>S/ %{value:,.2f} · %{customdata}<extra></extra>",
        )
    )
    fig.add_annotation(
        text=f"<span style='font-size:12px;color:{C.GRIS_SECUNDARIO}'>Total</span><br><b>{soles(total, 0)}</b>",
        showarrow=False, font=dict(size=17, color=C.GRIS_TEXTO), x=0.5, y=0.5,
    )
    _base(fig, alto=320, leyenda=True)
    fig.update_layout(
        margin=dict(l=24, r=24, t=24, b=8),
        legend=dict(x=0.5, xanchor="center", xref="paper", yanchor="top", y=-0.04),
    )
    return fig


def evolucion(serie: pd.DataFrame, anual: bool) -> go.Figure:
    """Barras por día (o por semana) con los fines de semana resaltados y el promedio."""
    fig = go.Figure()
    if anual:
        fig.add_bar(
            x=serie["fecha"], y=serie["monto"], name="Semana", marker=dict(color=C.AZUL, cornerradius=3),
            hovertemplate="Semana del %{x|%d/%m}<br><b>S/ %{y:,.2f}</b><extra></extra>",
        )
    else:
        for es_finde, nombre, color in [(False, "Lunes a viernes", C.AZUL), (True, "Fin de semana", C.NARANJA)]:
            parte = serie[serie["fin_de_semana"] == es_finde]
            fig.add_bar(
                x=parte["fecha"], y=parte["monto"], name=nombre, marker=dict(color=color, cornerradius=3),
                hovertemplate="%{x|%d/%m}<br><b>S/ %{y:,.2f}</b><extra>" + nombre + "</extra>",
            )
    promedio = float(serie["monto"].mean()) if len(serie) else 0.0
    if promedio > 0:
        fig.add_hline(
            y=promedio, line=dict(color=C.GRIS_SECUNDARIO, width=1.5, dash="dash"),
            annotation_text=f"Promedio {soles(promedio, 0)}", annotation_position="top right",
            annotation_font=dict(color=C.GRIS_SECUNDARIO, size=12), annotation_bgcolor="rgba(255,255,255,.85)",
        )
    _base(fig, alto=260)  # la leyenda va en HTML encima del gráfico (ver leyenda())
    fig.update_layout(barmode="overlay", bargap=0.25)
    fig.update_yaxes(showgrid=True, gridcolor=C.GRIS_GRILLA, tickprefix="S/ ", tickformat=",.0f", nticks=5)
    fig.update_xaxes(tickformat="%d/%m" if not anual else "%b", showline=True, linecolor="#c2c2c2")
    return fig


def aporte_apilado(tabla: pd.DataFrame, nombres: dict[str, str]) -> go.Figure:
    """Barras horizontales apiladas: quién pagó cada categoría de gasto compartido."""
    categorias = list(tabla["categoria"].cat.categories) if hasattr(tabla["categoria"], "cat") else []
    categorias = [c for c in categorias if c in set(tabla["categoria"].astype(str))]
    fig = go.Figure()
    for pagador in C.PAGADORES:
        parte = tabla[tabla["pagado_por"] == pagador].set_index("categoria")["monto"]
        valores = [float(parte.get(c, 0.0)) for c in categorias]
        if not any(valores):
            continue
        fig.add_bar(
            y=categorias, x=valores, orientation="h", name=nombres[pagador],
            marker=dict(color=C.COLOR_PAGADOR[pagador], line=dict(color="white", width=2)),
            hovertemplate="<b>%{y}</b><br>" + nombres[pagador] + ": S/ %{x:,.2f}<extra></extra>",
        )
    _base(fig, alto=50 + 36 * max(len(categorias), 1))  # leyenda en HTML (ver leyenda())
    fig.update_layout(barmode="stack")
    fig.update_yaxes(autorange="reversed", ticksuffix="  ", showgrid=False)
    fig.update_xaxes(showgrid=True, gridcolor=C.GRIS_GRILLA, tickprefix="S/ ", tickformat=",.0f", nticks=4)
    return fig
