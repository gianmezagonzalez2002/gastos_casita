"""🏡 Finanzas de casita: registro rápido de gastos para dos personas en Lima (S/).

Ejecutar:  uv run streamlit run streamlit_app.py
"""

from __future__ import annotations

import html
import io
import math
import uuid
from datetime import datetime

import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Finanzas de casita",
    page_icon="🏡",
    layout="centered",
    initial_sidebar_state="collapsed",
)

import importlib  # noqa: E402
import os  # noqa: E402


def _modulos_al_dia() -> None:
    """Recarga los módulos de finanzas/ cuyo archivo cambió desde que se importaron.

    Streamlit Cloud aplica cada «git push» sin reiniciar el proceso y a veces conserva en
    memoria los módulos viejos, con lo que la app nueva falla (AttributeError). Van en orden
    de dependencia: constantes primero. Tras la primera carga solo cuesta leer siete fechas.
    """
    for nombre in ("constantes", "categorias", "logica", "almacenamiento", "graficos", "estilos", "acceso"):
        modulo = importlib.import_module(f"finanzas.{nombre}")
        mtime = os.path.getmtime(modulo.__file__)
        if getattr(modulo, "_mtime", None) != mtime:
            modulo = importlib.reload(modulo)
            modulo._mtime = mtime


_modulos_al_dia()

from finanzas import acceso  # noqa: E402
from finanzas import constantes as C  # noqa: E402
from finanzas import graficos as G  # noqa: E402
from finanzas import logica as L  # noqa: E402
from finanzas.almacenamiento import (  # noqa: E402
    Almacenamiento,
    AlmacenamientoGoogleSheets,
    AlmacenamientoSQLite,
    leer_ajustes_gsheets,
    ruta_local,
)
from finanzas.categorias import inferir_categoria, inferir_tipo  # noqa: E402
from finanzas.estilos import CSS  # noqa: E402

soles = G.soles
st.markdown(CSS, unsafe_allow_html=True)


# =============================================================================================
# Datos
# =============================================================================================
def _secrets() -> dict:
    try:
        return st.secrets.to_dict()
    except Exception:  # sin .streamlit/secrets.toml
        return {}


@st.cache_resource(show_spinner="Conectando con Google Sheets…")
def _conectar_gsheets(credenciales: dict, hoja: str) -> AlmacenamientoGoogleSheets:
    return AlmacenamientoGoogleSheets(credenciales, hoja)


@st.cache_resource
def _conectar_local() -> AlmacenamientoSQLite:
    return AlmacenamientoSQLite(ruta_local())


def obtener_almacenamiento() -> tuple[Almacenamiento, str | None]:
    """Google Sheets si hay credenciales; si no (o si fallan), SQLite local."""
    ajustes = leer_ajustes_gsheets(_secrets())
    if ajustes:
        try:
            return _conectar_gsheets(*ajustes), None
        except Exception as exc:  # credenciales inválidas, hoja no compartida, sin red...
            return _conectar_local(), f"{type(exc).__name__}: {exc}"
    return _conectar_local(), None


ALM, ERROR_NUBE = obtener_almacenamiento()


@st.cache_data(ttl=30, show_spinner=False)
def _gastos_cache(_alm: Almacenamiento, clave: str) -> pd.DataFrame:
    return L.limpiar_gastos(_alm.leer_gastos())


@st.cache_data(ttl=120, show_spinner=False)
def _config_cache(_alm: Almacenamiento, clave: str) -> dict:
    return _alm.leer_config()


def cargar_gastos() -> pd.DataFrame:
    return _gastos_cache(ALM, ALM.nombre)


def cargar_config() -> dict:
    config = dict(C.CONFIG_DEFAULT)
    config.update(_config_cache(ALM, ALM.nombre))
    for clave in ("categorias_activas", "categorias_personales"):
        config[clave] = list(dict.fromkeys(C.categoria_vigente(c) for c in config[clave]))
    return config


def invalidar_cache() -> None:
    _gastos_cache.clear()
    _config_cache.clear()


def avisar(mensaje: str, icono: str = "✅") -> None:
    """Muestra un toast después del st.rerun() que sigue a cada escritura."""
    st.session_state["flash"] = (mensaje, icono)


def nuevo_id() -> str:
    return f"g{uuid.uuid4().hex[:11]}"


# =============================================================================================
# Acceso opcional con PIN (secrets: [app] pin = "1234")
# =============================================================================================
def _pin() -> str:
    return str(_secrets().get("app", {}).get("pin", "")).strip()


def token_acceso() -> str | None:
    """Clave de los enlaces personales (?k=...): [app] clave_enlaces, larga y al azar.

    No se deriva del PIN: el código es público y bastaría con probar todos los PIN posibles.
    Sin ella, los enlaces siguen marcando «¿Quién pagó?», pero piden el PIN.
    """
    return acceso.clave_valida(str(_secrets().get("app", {}).get("clave_enlaces", ""))) if _pin() else None


def url_publica() -> str:
    """Dirección de la app sin parámetros (en Streamlit Cloud la app corre dentro de /~/+/)."""
    return (st.context.url or "").split("/~/+")[0].rstrip("/") + "/"


def puerta_pin() -> None:
    pin, token = _pin(), token_acceso()
    if not pin:
        return
    recibido = st.query_params.get("k", "")
    if st.session_state.get("pin_ok") or (token and acceso.iguales(recibido, token)):
        st.session_state["pin_ok"] = True
        return
    st.markdown(f"### 🏡 {C.NOMBRE_APP}")
    if recibido:
        st.info("Este enlace ya no abre la app por sí solo. Entra con el PIN"
                + (" y, en *⚙️ Configuración y datos*, instala tu enlace nuevo." if token else "."))
    with st.form("pin"):
        intento = st.text_input("PIN de la pareja", type="password", max_chars=12)
        if st.form_submit_button("Entrar", type="primary", width="stretch"):
            if acceso.INTENTOS.probar(intento, pin):
                st.session_state["pin_ok"] = True
                if token:
                    st.query_params["k"] = token  # en local el enlace recuerda el PIN
                elif recibido:
                    del st.query_params["k"]
                st.rerun()
            if not acceso.INTENTOS.espera():
                st.error("PIN incorrecto.")
    if espera := acceso.INTENTOS.espera():
        minutos = math.ceil(espera / 60)
        plazo = f"{minutos} min" if minutos < 60 else f"{math.ceil(minutos / 60)} h"
        st.error(f"Hubo demasiados intentos fallidos. El PIN volverá a funcionar en {plazo}."
                 + (" Los enlaces personales siguen abriendo la app." if token else ""))
    st.stop()


# =============================================================================================
# Componentes
# =============================================================================================
def emoji_y_nombre(categoria: str) -> tuple[str, str]:
    partes = categoria.split(" ", 1)
    if len(partes) == 2 and not partes[0].isalnum():
        return partes[0], partes[1]
    return "🏷️", categoria


def selector_periodo(df: pd.DataFrame, clave: str) -> L.Periodo:
    hoy = C.hoy()
    anios = sorted(set(df["fecha"].dt.year.dropna().astype(int)) | {hoy.year}, reverse=True)
    with st.container(horizontal=True, key=f"periodo_{clave}"):
        mes = st.selectbox("Mes", ["Todo el año"] + C.MESES, index=hoy.month, key=f"{clave}_mes")
        anio = st.selectbox("Año", anios, index=anios.index(hoy.year), key=f"{clave}_anio")
    if mes == "Todo el año":
        return L.periodo_anio(anio)
    return L.periodo_mes(anio, C.MESES.index(mes) + 1)


@st.dialog("¿Borrar este gasto?")
def confirmar_borrado(gasto: dict, nombres: dict[str, str]) -> None:
    st.markdown(
        f"**{soles(gasto['monto'])}** · {gasto['categoria']}"
        + (f" · {gasto['detalle']}" if gasto["detalle"] else "")
        + f"  \nPagó: {nombres.get(gasto['pagado_por'], gasto['pagado_por'])} · {gasto['fecha']:%d/%m/%Y}"
    )
    with st.container(horizontal=True, key="confirmar_borrado"):
        if st.button("Cancelar", width="stretch", key="borrar_no"):
            st.rerun()
        confirmado = st.button("Sí, borrarlo", type="primary", width="stretch", key="borrar_si")
    if confirmado:
        try:
            ALM.eliminar_gastos([gasto["id"]])
        except Exception as exc:
            st.error(f"No se pudo borrar el gasto: {exc}")
        else:
            invalidar_cache()
            avisar(f"Gasto eliminado: {soles(gasto['monto'])} en {gasto['categoria']}.", "🗑️")
            st.rerun()


def lista_movimientos(df: pd.DataFrame, nombres: dict[str, str]) -> None:
    """Lista de gastos; cada fila lleva su botón para borrarla (previa confirmación)."""
    lista = st.container(key="movimientos", gap=None)
    for g in df.to_dict("records"):
        icono, nombre_cat = emoji_y_nombre(g["categoria"])
        titulo = nombre_cat + (f" · {g['detalle']}" if g["detalle"] else "")
        sub = f"{g['fecha']:%d/%m} · {nombres.get(g['pagado_por'], g['pagado_por'])} · {g['tipo']}"
        with lista.container(horizontal=True, vertical_alignment="center", gap=None):
            st.markdown(
                f'<div class="fp-mov"><div class="i">{html.escape(icono)}</div>'
                f'<div class="x"><div class="n">{html.escape(titulo)}</div><div class="s">{html.escape(sub)}</div></div>'
                f'<div class="m">{soles(g["monto"])}</div></div>',
                unsafe_allow_html=True,
            )
            # La clave usa el id: si el otro celular agrega un gasto, no se borra la fila equivocada.
            # El texto queda oculto con CSS (solo se ve el tacho), pero lo leen los lectores de pantalla.
            if st.button(f"Borrar {titulo}", icon=":material/delete:", type="tertiary", key=f"borrar_{g['id']}"):
                confirmar_borrado(g, nombres)


def placeholder_detalle() -> str:
    hora = datetime.now(C.LIMA_TZ).hour
    if hora < 11:
        return "Opcional: pan, café, Tambo, Uber…"
    if hora < 16:
        return "Opcional: menú, Rappi, Plaza Vea, Inkafarma…"
    if hora < 20:
        return "Opcional: Tottus, Luz del Sur, Uber, veterinaria…"
    return "Opcional: Rappi, Cineplanet, Netflix, Cabify…"


def grafico(fig) -> None:
    st.plotly_chart(fig, config=G.CONFIG_PLOTLY, width="stretch")


# =============================================================================================
# Pestaña 1: Registrar gasto
# =============================================================================================
def pestana_registrar(cfg: dict, nombres: dict[str, str]) -> None:
    v = st.session_state.setdefault("form_v", 0)
    pagador_defecto = {"1": C.P1, "2": C.P2}.get(st.query_params.get("yo", ""))
    categorias = [c for c in cfg["categorias_activas"] if c] or C.CATEGORIAS

    # Las claves llevan una versión: tras guardar se incrementa y el formulario queda limpio.
    # (Así un error de validación no borra lo que ya se escribió.)
    with st.form("form_gasto", border=False, enter_to_submit=False), st.container(key="registro"):
        monto = st.number_input(
            "Monto (S/)", min_value=0.0, value=None, step=1.0, format="%.2f",
            placeholder="0.00", key=f"monto_{v}",
        )
        with st.container(key="categorias"):
            # El espacio invisible tras "/" permite partir "Restaurantes/delivery" en dos líneas.
            categoria = st.pills("Categoría", categorias, key=f"cat_{v}",
                                 format_func=lambda c: c.replace("/", "/\u200b"))
        pagador = st.segmented_control(
            "¿Quién pagó?", C.PAGADORES, format_func=nombres.get, default=pagador_defecto,
            key=f"pagador_{v}", width="stretch",
        )
        tipo = st.segmented_control(
            "Tipo de gasto", C.TIPOS, key=f"tipo_{v}", width="stretch",
            help="Si lo dejas vacío, lo deducimos: luz o Netflix → fijo; gaseosa o café → hormiga.",
        )
        detalle = st.text_input("Detalle breve", placeholder=placeholder_detalle(), max_chars=80, key=f"det_{v}")
        fecha = st.date_input("Fecha", value=C.hoy(), format="DD/MM/YYYY", key=f"fecha_{v}")
        enviado = st.form_submit_button("Guardar gasto", type="primary", icon="💾", width="stretch")

    if enviado:
        detalle = (detalle or "").strip()
        cat_final = categoria or inferir_categoria(detalle)
        errores = []
        if not monto or monto <= 0:
            errores.append("Ingresa un **monto** mayor que S/ 0.")
        if not cat_final:
            errores.append("Elige una **categoría** (o escribe un detalle conocido, como *Tottus* o *Uber*).")
        if not pagador:
            errores.append("Indica **quién pagó**.")
        if errores:
            st.error("  \n".join(errores))
        else:
            tipo_final = tipo or inferir_tipo(cat_final, detalle, monto, L.a_numero(cfg["umbral_hormiga"]))
            fila = {
                "id": nuevo_id(), "fecha": fecha.isoformat(), "monto": round(monto, 2),
                "categoria": cat_final, "pagado_por": pagador, "tipo": tipo_final,
                "detalle": detalle, "creado_en": C.ahora_iso(),
            }
            try:
                ALM.agregar_gastos([fila])
            except Exception as exc:
                st.error(f"No se pudo guardar el gasto: {exc}")
            else:
                invalidar_cache()
                st.session_state["form_v"] = v + 1
                detectada = "" if categoria else " (detectada por el detalle)"
                avisar(f"Gasto guardado: {soles(monto)} en {cat_final}{detectada}, tipo {tipo_final.lower()}.")
                st.rerun()

    if not pagador_defecto:
        st.caption("💡 Instala la app con tu enlace personal (está en **⚙️ Configuración y datos**) "
                   "y «¿Quién pagó?» vendrá marcado.")

    df = cargar_gastos()
    st.markdown("#### Últimos movimientos")
    if df.empty:
        st.info("Aún no hay gastos. ¡Registra el primero!")
        return
    recientes = df.sort_values(["creado_en", "fecha"], ascending=False).head(5)
    lista_movimientos(recientes, nombres)

    if not ALM.es_nube:
        st.caption(
            "💾 Guardando en modo local (`gastos.db`). Conecta Google Sheets para compartir los datos "
            "entre ambos celulares y no perderlos (ver README)."
        )


# =============================================================================================
# Pestaña 2: Diagnóstico y ranking
# =============================================================================================
def pestana_diagnostico(cfg: dict) -> None:
    df = cargar_gastos()
    periodo = selector_periodo(df, "diag")
    hoy = C.hoy()
    del_periodo = L.filtrar(df, periodo)
    consumo = L.solo_consumo(del_periodo)

    if consumo.empty:
        st.info(f"No hay gastos registrados en **{periodo.etiqueta}**.")
        return

    total = float(consumo["monto"].sum())
    dias = periodo.dias_transcurridos(hoy)
    comparable = L.periodo_comparable(periodo, hoy)
    total_previo = float(L.solo_consumo(L.filtrar(df, comparable))["monto"].sum())
    rk = L.ranking_categorias(consumo)
    top = rk.iloc[0]

    diferencia = total - total_previo
    en_curso = periodo.inicio <= hoy <= periodo.fin
    with st.container(horizontal=True, key="kpis"):
        st.metric(
            "Gasto total",
            soles(total, 0),
            delta=f"{'+' if diferencia >= 0 else '-'}{soles(abs(diferencia), 0)}" if total_previo else None,
            delta_description=f"frente a {comparable.corta}" if total_previo else None,
            delta_color="inverse",
            help=f"Sin contar ahorro e inversión. Se compara con {comparable.etiqueta}"
            + (" hasta el mismo día." if en_curso else "."),
        )
        st.metric("Promedio diario", soles(total / dias), help=f"Calculado sobre {dias} días transcurridos del periodo.")
    st.metric("Categoría n.º 1", top["categoria"],
              delta=f"{G.porcentaje(top['pct'])} del total · {soles(top['monto'], 0)}",
              delta_color="off", delta_arrow="off")

    ingresos, _, tasa = L.tasa_ahorro(del_periodo, cfg, periodo.meses(hoy))
    ahorro = float(del_periodo.loc[del_periodo["categoria"] == C.CAT_AHORRO, "monto"].sum())
    st.caption(
        f"💰 Ingresos de la pareja en el periodo: **{soles(ingresos, 0)}** · tasa de ahorro estimada: "
        f"**{G.porcentaje(tasa)}**" + (f" · apartado para ahorro e inversión: **{soles(ahorro, 0)}**" if ahorro else "")
    )

    # --- Fugas de dinero --------------------------------------------------------------------
    f = L.fugas_de_dinero(consumo, dias)
    ingreso_anual = ingresos / max(periodo.meses(hoy), 1) * 12
    pct_ingreso = f" (≈ {G.porcentaje(f.proyeccion_anual / ingreso_anual, 1)} de sus ingresos)" if ingreso_anual else ""
    st.markdown(
        f"""<div class="fp-card fp-fuga">
          <div class="t">💸 Detector de fugas de dinero</div>
          <div class="v">{soles(f.total)} <small>en {html.escape(periodo.etiqueta)}</small></div>
          <div class="d">🐜 Hormiga: {soles(f.hormiga)} &nbsp;·&nbsp; {C.CAT_RESTAURANTES}: {soles(f.restaurantes)}</div>
          <div class="d" style="margin-top:.45rem">A este ritmo se van <b>{soles(f.proyeccion_anual, 0)} al año</b>{pct_ingreso}.
          Si recortan estos gastos a la mitad, ahorrarían <b>{soles(f.proyeccion_anual / 2, 0)}</b> al año.</div>
        </div>""",
        unsafe_allow_html=True,
    )

    # --- Gráficos -----------------------------------------------------------------------------
    st.markdown("#### 🏆 ¿En qué gastamos más?")
    grafico(G.ranking(rk))
    with st.expander("Ver como tabla"):
        st.dataframe(
            rk.assign(pct=rk["pct"].map(lambda x: G.porcentaje(x, 1))).rename(
                columns={"categoria": "Categoría", "monto": "Monto", "pct": "Del total"}
            ),
            hide_index=True, width="stretch",
            column_config={"Monto": st.column_config.NumberColumn(format="S/ %.2f")},
        )

    st.markdown("#### 🍩 Gastos fijos, variables y hormiga")
    grafico(G.dona_tipos(L.por_tipo(consumo)))

    st.markdown("#### 📈 Evolución " + ("semanal" if periodo.es_anual else "diaria"))
    serie = L.serie_diaria(consumo, periodo, hoy)
    if not periodo.es_anual:
        st.markdown(G.leyenda([("Lunes a viernes", C.AZUL), ("Fin de semana", C.NARANJA)]), unsafe_allow_html=True)
    grafico(G.evolucion(serie, periodo.es_anual))
    if not periodo.es_anual:
        finde = serie.loc[serie["fin_de_semana"], "monto"].mean()
        semana = serie.loc[~serie["fin_de_semana"], "monto"].mean()
        if pd.notna(finde) and pd.notna(semana) and semana > 0:
            st.caption(f"En promedio gastan **{soles(finde, 0)}** por día los fines de semana, "
                       f"frente a **{soles(semana, 0)}** entre semana.")


# =============================================================================================
# Pestaña 3: Balance de pareja
# =============================================================================================
def pestana_balance(cfg: dict, nombres: dict[str, str]) -> None:
    df = cargar_gastos()
    periodo = selector_periodo(df, "bal")
    del_periodo = L.filtrar(df, periodo)
    b = L.calcular_balance(del_periodo, cfg)
    hoy = C.hoy()

    if b.total_compartido == 0:
        st.info(f"No hay gastos compartidos en **{periodo.etiqueta}**.")
        return

    cuando = f"En {periodo.etiqueta}" if periodo.es_anual else f"A fin de {periodo.corta}"
    if b.deudor:
        texto = (
            f"{cuando}, <b>{html.escape(nombres[b.deudor])}</b> debe transferir "
            f"<b>{soles(b.monto)}</b> a <b>{html.escape(nombres[b.acreedor])}</b> para quedar a mano."
        )
        clase, titulo = "fp-deuda", "⚖️ Resultado"
    else:
        texto, clase, titulo = "¡Están a mano! 🎉 Nadie le debe nada a nadie.", "fp-ok", "⚖️ Resultado"
    en_curso = periodo.inicio <= hoy <= periodo.fin
    st.markdown(
        f'<div class="fp-card {clase}"><div class="t">{titulo}</div><div class="fp-balance">{texto}</div>'
        + ('<div class="d" style="margin-top:.4rem">Calculado con lo registrado hasta hoy; '
           'se actualiza con cada gasto.</div>'
           if en_curso else "")
        + "</div>",
        unsafe_allow_html=True,
    )

    with st.container(horizontal=True, key="balance_kpis"):
        for p in (C.P1, C.P2):
            diff = b.aporte[p] - b.corresponde[p]
            st.metric(
                f"{nombres[p]} aportó",
                soles(b.aporte[p], 0),
                delta=f"{'+' if diff >= 0 else '-'}{soles(abs(diff), 0)}",
                delta_description="frente a su parte",
                delta_color="normal" if abs(diff) >= 0.5 else "off",
                help=f"Le correspondía {soles(b.corresponde[p])} ({G.porcentaje(b.proporcion[p])} de los gastos "
                f"compartidos). Pagó {soles(b.pagado[p])} de su bolsillo y "
                f"{soles(b.desde_cuenta_comun * b.proporcion[p])} desde la cuenta compartida.",
            )

    personales = ", ".join(cfg["categorias_personales"]) or "ninguna"
    reparto = (
        "50/50" if cfg["modo_reparto"] == C.MODO_50_50
        else f"proporcional al sueldo ({nombres[C.P1]}: {G.porcentaje(b.proporcion[C.P1])}; "
        f"{nombres[C.P2]}: {G.porcentaje(b.proporcion[C.P2])})"
    )
    st.caption(
        f"Gastos compartidos: **{soles(b.total_compartido)}** · reparto **{reparto}** · "
        f"pagado con la cuenta compartida: {soles(b.desde_cuenta_comun)} (cuenta como aporte de ambos). "
        f"No se reparten: {personales}."
    )

    st.markdown("#### 🧩 ¿Quién pagó cada categoría?")
    tabla = L.aporte_por_categoria(del_periodo, cfg)
    presentes = [p for p in C.PAGADORES if p in set(tabla["pagado_por"])]
    st.markdown(G.leyenda([(nombres[p], C.COLOR_PAGADOR[p]) for p in presentes]), unsafe_allow_html=True)
    grafico(G.aporte_apilado(tabla, nombres))


# =============================================================================================
# Pestaña 4: Configuración y datos
# =============================================================================================
def a_excel(df: pd.DataFrame) -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Gastos")
        hoja = writer.sheets["Gastos"]
        for col, ancho in zip("ABCDEF", [12, 12, 26, 18, 10, 40]):
            hoja.column_dimensions[col].width = ancho
    return buffer.getvalue()


def pestana_config(cfg: dict, nombres: dict[str, str]) -> None:
    hoy = C.hoy()

    # --- Pareja e ingresos ------------------------------------------------------------------
    st.markdown("#### 👥 Pareja e ingresos")
    with st.form("form_pareja"):
        c1, c2 = st.columns(2)
        n1 = c1.text_input("Nombre de la persona 1", cfg["p1_nombre"], max_chars=20)
        i1 = c1.number_input("Ingreso neto mensual (S/)", min_value=0.0, value=L.a_numero(cfg["p1_ingreso"]),
                             step=100.0, format="%.0f", key="i1")
        n2 = c2.text_input("Nombre de la persona 2", cfg["p2_nombre"], max_chars=20)
        i2 = c2.number_input("Ingreso neto mensual (S/)", min_value=0.0, value=L.a_numero(cfg["p2_ingreso"]),
                             step=100.0, format="%.0f", key="i2")
        modo = st.segmented_control("Reparto de gastos compartidos", C.MODOS_REPARTO, default=cfg["modo_reparto"],
                                    required=True, width="stretch")
        if st.form_submit_button("Guardar", type="primary", width="stretch"):
            n1, n2 = n1.strip(), n2.strip()
            if not n1 or not n2 or n1.lower() == n2.lower():
                st.error("Los dos nombres deben estar completos y ser distintos.")
            else:
                ALM.guardar_config({"p1_nombre": n1, "p2_nombre": n2, "p1_ingreso": i1, "p2_ingreso": i2,
                                    "modo_reparto": modo or C.MODO_50_50})
                invalidar_cache()
                avisar("Configuración guardada.")
                st.rerun()
    r1, r2 = L.proporciones(cfg)
    st.caption(
        f"Con el reparto actual ({cfg['modo_reparto'].lower()}), {nombres[C.P1]} cubre el **{G.porcentaje(r1)}** "
        f"y {nombres[C.P2]}, el **{G.porcentaje(r2)}** de los gastos compartidos."
    )

    # --- Tasa de ahorro -----------------------------------------------------------------------
    mes = L.periodo_mes(hoy.year, hoy.month)
    ingresos, gasto, tasa = L.tasa_ahorro(L.filtrar(cargar_gastos(), mes), cfg, 1)
    st.markdown(f"#### 💰 Tasa de ahorro de {mes.etiqueta}")
    st.progress(min(max(tasa, 0.0), 1.0),
                text=f"Ingresos de {soles(ingresos, 0)} − gastos de {soles(gasto, 0)} = "
                f"**{soles(ingresos - gasto, 0)} ({G.porcentaje(tasa)})** disponibles para ahorrar")
    if tasa < 0.2:
        st.caption("Una meta saludable es ahorrar al menos el 20\u00a0% de los ingresos.")

    # --- Enlaces personales -------------------------------------------------------------------------
    # Se arman con la dirección real de la app: en Streamlit Cloud, cambiar parámetros desde dentro
    # de la app no actualiza la barra del navegador, así que el enlace debe abrirse ya completo.
    st.markdown("#### 📱 Instalar en cada celular")
    token = token_acceso()
    st.caption(
        "Cada uno abre **su** enlace en su celular y lo agrega a la pantalla de inicio; así «¿Quién pagó?» "
        "vendrá marcado" + (" y no tendrá que escribir el PIN" if token else "") + ". "
        "En iPhone: Safari → Compartir → *Agregar a pantalla de inicio* (y deja el nombre como "
        f"«{C.NOMBRE_APP}»). En Android: Chrome → ⋮ → *Agregar a la pantalla principal* → *Crear acceso directo*."
    )
    base = url_publica()
    for clave, numero in ((C.P1, "1"), (C.P2, "2")):
        enlace = f"{base}?yo={numero}" + (f"&k={token}" if token else "")
        st.markdown(f"**{nombres[clave]}** · [abrir su enlace]({enlace})")
        st.code(enlace, language=None, wrap_lines=True)
    if token:
        st.caption("🔒 Cada enlace funciona como una llave: no lo compartan con nadie más.")
    elif _pin():
        st.caption("🔒 Estos enlaces piden el PIN. Para que abran directamente, agreguen `clave_enlaces` "
                   "en *Secrets* (paso 4 del README).")

    # --- Tabla completa ---------------------------------------------------------------------------
    st.markdown("#### 🗂️ Todos los registros")
    df = cargar_gastos().sort_values(["fecha", "creado_en"], ascending=False).reset_index(drop=True)
    inverso = {nombre: clave for clave, nombre in nombres.items()}
    vista = df.assign(fecha=df["fecha"].dt.date, pagado_por=df["pagado_por"].map(nombres).fillna(df["pagado_por"]))
    categorias = list(dict.fromkeys(C.CATEGORIAS + cfg["categorias_activas"] + sorted(df["categoria"].unique())))
    version = st.session_state.setdefault("editor_v", 0)
    with st.form("form_tabla", border=False):
        editado = st.data_editor(
            vista,
            key=f"editor_{version}",
            num_rows="dynamic",
            hide_index=True,
            height=420,
            column_order=["fecha", "monto", "categoria", "pagado_por", "tipo", "detalle"],
            column_config={
                "fecha": st.column_config.DateColumn("Fecha", format="DD/MM/YY", required=True, default=hoy),
                "monto": st.column_config.NumberColumn("Monto", format="S/ %.2f", min_value=0.0, step=0.1,
                                                       required=True),
                "categoria": st.column_config.SelectboxColumn("Categoría", options=categorias, required=True),
                "pagado_por": st.column_config.SelectboxColumn("Pagó", options=list(nombres.values()),
                                                               required=True, default=nombres[C.COMPARTIDA]),
                "tipo": st.column_config.SelectboxColumn("Tipo", options=C.TIPOS, required=True,
                                                         default=C.TIPO_VARIABLE),
                "detalle": st.column_config.TextColumn("Detalle", max_chars=80),
            },
        )
        guardar = st.form_submit_button("💾 Guardar cambios de la tabla", width="stretch")
    st.caption("Edita cualquier celda, agrega filas al final o selecciónalas para borrarlas; "
               "luego toca **Guardar cambios de la tabla**.")

    if guardar:
        editado = editado.assign(pagado_por=editado["pagado_por"].map(lambda x: inverso.get(x, x)))
        nuevas, modificadas, borrados = L.diferencias(df, editado)
        invalidas = [f for f in nuevas + modificadas if f["monto"] <= 0 or not f["fecha"] or not f["categoria"]]
        if invalidas:
            st.error("Hay filas sin fecha, sin categoría o con monto 0. Corrígelas antes de guardar.")
        elif not (nuevas or modificadas or borrados):
            st.info("No hay cambios que guardar.")
        else:
            ahora = C.ahora_iso()
            for f in nuevas:
                f["id"], f["creado_en"] = nuevo_id(), ahora
            ALM.agregar_gastos(nuevas)
            ALM.actualizar_gastos(modificadas)
            ALM.eliminar_gastos(borrados)
            invalidar_cache()
            st.session_state["editor_v"] = version + 1
            avisar(f"Tabla guardada (nuevas: {len(nuevas)}; editadas: {len(modificadas)}; "
                   f"borradas: {len(borrados)}).")
            st.rerun()

    # --- Descargas ------------------------------------------------------------------------------------
    exportar = vista[["fecha", "monto", "categoria", "pagado_por", "tipo", "detalle"]].rename(
        columns={"fecha": "Fecha", "monto": "Monto (S/)", "categoria": "Categoría", "pagado_por": "Pagó",
                 "tipo": "Tipo", "detalle": "Detalle"}
    )
    with st.container(horizontal=True, key="descargas"):
        st.download_button("⬇️ Excel", a_excel(exportar), f"gastos_{hoy:%Y%m%d}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           width="stretch", on_click="ignore")
        st.download_button("⬇️ CSV", exportar.to_csv(index=False).encode("utf-8-sig"), f"gastos_{hoy:%Y%m%d}.csv",
                           mime="text/csv", width="stretch", on_click="ignore")

    # --- Avanzado ---------------------------------------------------------------------------------------
    with st.expander("⚙️ Opciones avanzadas"):
        with st.form("form_avanzado", border=False):
            activas = st.multiselect(
                "Categorías visibles al registrar", list(dict.fromkeys(C.CATEGORIAS + cfg["categorias_activas"])),
                default=cfg["categorias_activas"], accept_new_options=True,
                help="Puedes escribir una nueva, por ejemplo, «👶 Bebé». Las tres últimas salen de tu Excel.",
            )
            personales = st.multiselect(
                "Categorías personales (no se reparten en el balance)",
                list(dict.fromkeys(C.CATEGORIAS + activas)), default=cfg["categorias_personales"],
            )
            umbral = st.number_input("Umbral de gasto hormiga en restaurantes y ocio (S/)", min_value=0.0,
                                     value=L.a_numero(cfg["umbral_hormiga"]), step=1.0, format="%.0f")
            if st.form_submit_button("Guardar opciones", width="stretch"):
                ALM.guardar_config({"categorias_activas": activas or C.CATEGORIAS,
                                    "categorias_personales": personales, "umbral_hormiga": umbral})
                invalidar_cache()
                avisar("Opciones guardadas.")
                st.rerun()

        demos = df.loc[df["id"].str.startswith("demo-"), "id"].tolist()
        if demos and st.button(f"🧹 Borrar los {len(demos)} gastos de ejemplo", width="stretch"):
            ALM.eliminar_gastos(demos)
            invalidar_cache()
            avisar("Gastos de ejemplo eliminados.", "🧹")
            st.rerun()

        if ALM.es_nube:
            st.success(f"☁️ Conectado a **{ALM.nombre}**. Ambos celulares ven los mismos datos.")
        else:
            st.warning(
                f"💾 Modo local: **{ruta_local().name}**. En Streamlit Cloud este archivo se borra al reiniciar "
                "la app; configura Google Sheets en *Settings → Secrets* (ver README)."
            )


# =============================================================================================
# App
# =============================================================================================
puerta_pin()

if mensaje := st.session_state.pop("flash", None):
    st.toast(mensaje[0], icon=mensaje[1])

if ERROR_NUBE:
    st.error(
        "No se pudo conectar con Google Sheets; se está usando el modo local y **los datos no se comparten**. "
        f"Revisa la sección *Secrets* y que la hoja esté compartida con la cuenta de servicio.\n\n`{ERROR_NUBE}`"
    )

config = cargar_config()
if not config["demo_cargado"] and cargar_gastos().empty:
    ALM.agregar_gastos(L.registros_ejemplo(C.hoy()))
    ALM.guardar_config({"demo_cargado": True})
    invalidar_cache()
    config = cargar_config()

NOMBRES = {C.P1: config["p1_nombre"], C.P2: config["p2_nombre"], C.COMPARTIDA: C.NOMBRE_COMPARTIDA}

_hoy = C.hoy()
_gastos = cargar_gastos()
_mes = L.solo_consumo(L.filtrar(_gastos, L.periodo_mes(_hoy.year, _hoy.month)))
_hoy_total = float(_mes.loc[_mes["fecha"].dt.date == _hoy, "monto"].sum())
st.markdown(
    f'<div class="fp-header"><div class="fp-logo">🏡</div><div>'
    f'<div class="fp-title">{C.NOMBRE_APP}</div>'
    f'<div class="fp-sub">Gastado en {C.MESES[_hoy.month - 1].lower()}: <b>{soles(float(_mes["monto"].sum()), 0)}</b>'
    f' · hoy: <b>{soles(_hoy_total, 2)}</b></div></div></div>',
    unsafe_allow_html=True,
)

tab_reg, tab_diag, tab_bal, tab_cfg = st.tabs(
    # «ranking» va en cursiva por ser extranjerismo (norma de la RAE).
    ["➕ Registrar gasto", "📊 Diagnóstico y *ranking*", "⚖️ Balance de pareja", "⚙️ Configuración y datos"]
)
with tab_reg:
    pestana_registrar(config, NOMBRES)
with tab_diag:
    pestana_diagnostico(config)
with tab_bal:
    pestana_balance(config, NOMBRES)
with tab_cfg:
    pestana_config(config, NOMBRES)
