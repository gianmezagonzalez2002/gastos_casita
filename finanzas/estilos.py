"""CSS mobile-first: oculta el "chrome" de Streamlit y agranda los controles para el pulgar."""

CSS = """
<style>
/* ---------- Ocultar menús y barras de Streamlit ---------- */
#MainMenu, footer, header[data-testid="stHeader"], [data-testid="stToolbar"],
[data-testid="stDecoration"], [data-testid="stAppDeployButton"] { display: none !important; }

[data-testid="stMainBlockContainer"], .block-container {
  padding: 0.8rem 0.9rem 5rem !important;
  max-width: 720px;
}

/* iOS hace zoom al enfocar inputs con letra < 16px: lo evitamos. */
input, textarea, select { font-size: 16px !important; }

/* ---------- Encabezado ---------- */
.fp-header { display: flex; align-items: center; gap: .7rem; margin: .1rem 0 .6rem; }
.fp-logo { font-size: 1.9rem; line-height: 1; }
.fp-title { font-size: 1.25rem; font-weight: 800; letter-spacing: -.01em; color: #191919; }
.fp-sub { font-size: .86rem; color: #666; margin-top: .1rem; }
.fp-sub b { color: #191919; }

/* ---------- Pestañas ---------- */
[data-testid="stTabs"] [role="tablist"] {
  gap: .4rem; position: sticky; top: 0; z-index: 50; background: #fff;
  padding: .35rem 0 .55rem; border: none !important; box-shadow: none !important;
}
[data-testid="stTabs"] [role="tablist"]::before, [data-testid="stTabs"] [role="tablist"]::after { display: none !important; }
[data-testid="stTab"] {
  border-radius: 12px; padding: .5rem .75rem !important; min-height: 2.8rem;
  background: #f3f6fb; border: 1px solid transparent; align-items: center;
}
[data-testid="stTab"] p { font-size: .93rem !important; font-weight: 600; }
[data-testid="stTab"][aria-selected="true"] { background: #e8f1fc; border-color: #9dc8f7; }
[data-testid="stTab"][aria-selected="true"] p { color: #1757ac !important; font-weight: 700; }
[data-testid="stTab"] .react-aria-SelectionIndicator { display: none !important; }

@media (max-width: 640px) {
  /* En el celular las 4 pestañas se vuelven una botonera 2x2, cómoda para el pulgar. */
  [data-testid="stTabs"] [role="tablist"] {
    display: grid !important; grid-template-columns: 1fr 1fr; overflow: visible !important;
  }
  [data-testid="stTab"] { width: 100%; justify-content: flex-start; margin: 0 !important; }
  [data-testid="stTabsScrollLeft"], [data-testid="stTabsScrollRight"] { display: none !important; }
}

/* ---------- Botones y controles segmentados ---------- */
.stButton button, .stFormSubmitButton button, .stDownloadButton button, [data-testid="stPopover"] > div > button {
  min-height: 3rem; border-radius: 14px; font-weight: 600;
}
.stFormSubmitButton button[kind="primary"], .stFormSubmitButton button[data-testid="stBaseButton-primaryFormSubmit"] {
  min-height: 3.4rem; font-size: 1.1rem;
}
button[data-variant="segmented_control"], button[data-variant="pills"] { min-height: 2.75rem; }
button[data-variant="segmented_control"] p { font-size: .95rem; }

/* Monto: sin botones +/- (en el celular se escribe directo con el teclado numérico). */
.st-key-registro [data-testid="stNumberInputStepDown"],
.st-key-registro [data-testid="stNumberInputStepUp"] { display: none !important; }
.st-key-registro [data-testid="stNumberInputField"] { font-size: 1.35rem !important; font-weight: 700; }

/* Categorías como cuadrícula de baldosas (emoji arriba, nombre abajo): 3 columnas en el celular. */
.st-key-categorias [role="radiogroup"] {
  display: grid !important; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: .45rem;
}
@media (min-width: 641px) { .st-key-categorias [role="radiogroup"] { grid-template-columns: repeat(4, minmax(0, 1fr)); } }
.st-key-categorias button[data-variant="pills"] {
  width: 100%; min-height: 4.3rem; border-radius: 16px; padding: .4rem .3rem; margin: 0;
}
.st-key-categorias button[data-variant="pills"] [data-has-shortcut] {
  flex-direction: column; align-items: center; gap: .2rem;
}
.st-key-categorias [data-testid="stIconEmoji"] { font-size: 1.45rem; line-height: 1; margin: 0 !important; }
.st-key-categorias button[data-variant="pills"] p {
  font-size: .78rem !important; line-height: 1.15; white-space: normal; text-align: center;
}

/* ---------- Tarjetas métricas ---------- */
[data-testid="stMetric"] {
  background: linear-gradient(180deg, #ffffff 0%, #f7faff 100%);
  border: 1px solid rgba(11, 11, 11, .08); border-radius: 16px;
  padding: .8rem 1rem !important; box-shadow: 0 1px 2px rgba(16, 24, 40, .05);
}
[data-testid="stMetricLabel"] p { font-size: .85rem !important; color: #666 !important; font-weight: 600; }
[data-testid="stMetricValue"] { font-size: 1.55rem !important; font-weight: 750; color: #191919; }
[data-testid="stMetricValue"] > div { white-space: normal !important; overflow-wrap: anywhere; line-height: 1.2; }
.st-key-kpis [data-testid="stMetric"], .st-key-balance_kpis [data-testid="stMetric"] { min-width: 0; }
/* La descripción del delta («frente a su parte») baja a otra línea en vez de cortarse. */
[data-testid="stMetric"] div:has(> [data-testid="stMetricDeltaDescription"]) { flex-wrap: wrap; row-gap: .15rem; }
[data-testid="stMetricDeltaDescription"] { white-space: normal !important; overflow: visible !important; text-overflow: clip !important; }

/* Contenedores horizontales que no deben apilarse en el celular */
.st-key-kpis, .st-key-balance_kpis, .st-key-descargas { flex-wrap: nowrap !important; }
.st-key-kpis > div, .st-key-balance_kpis > div, .st-key-descargas > div { flex: 1 1 0 !important; min-width: 0 !important; }

/* ---------- Tarjetas propias ---------- */
.fp-card {
  border-radius: 18px; padding: 1rem 1.1rem; margin: .4rem 0 .8rem;
  border: 1px solid rgba(11, 11, 11, .08); background: #fff;
}
.fp-card .t { font-size: .9rem; font-weight: 700; color: #666; }
.fp-card .v { font-size: 1.9rem; font-weight: 800; color: #191919; margin: .15rem 0; line-height: 1.15; }
.fp-card .v small { font-size: .9rem; font-weight: 500; color: #666; }
.fp-card .d { font-size: .92rem; color: #333; line-height: 1.45; }
.fp-fuga { background: linear-gradient(180deg, #fff5ef 0%, #ffffff 100%); border-color: #f6c3a6; }
.fp-ok { background: linear-gradient(180deg, #eefaf1 0%, #ffffff 100%); border-color: #9fdcab; }
.fp-deuda { background: linear-gradient(180deg, #eef5fe 0%, #ffffff 100%); border-color: #b6d5f8; }
.fp-balance { font-size: 1.25rem; line-height: 1.45; color: #191919; }
.fp-balance b { font-weight: 800; }

/* ---------- Leyenda de gráficos ---------- */
.fp-leyenda { display: flex; flex-wrap: wrap; gap: .3rem 1rem; font-size: .85rem; color: #666; margin: .1rem 0 -.3rem; }
.fp-leyenda span { display: inline-flex; align-items: center; gap: .4rem; }
.fp-leyenda i { width: .75rem; height: .75rem; border-radius: 3px; display: inline-block; }

/* ---------- Lista de últimos movimientos ---------- */
.st-key-movimientos { border: 1px solid rgba(11, 11, 11, .08); border-radius: 16px; overflow: hidden; margin-bottom: .6rem; }
.st-key-movimientos [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; }
.st-key-movimientos [data-testid="stHorizontalBlock"]:not(:first-child),
.st-key-movimientos > :not(:first-child) [data-testid="stHorizontalBlock"] { border-top: 1px solid #efefef; }
.st-key-movimientos [data-testid="stElementContainer"]:has(.fp-mov) { flex: 1 1 0 !important; min-width: 0 !important; }
.st-key-movimientos [data-testid="stMarkdownContainer"] { margin: 0 !important; }
/* Botón de borrar: solo el tacho, con área táctil de 44 px; el texto queda para lectores de pantalla. */
.st-key-movimientos .stButton button { min-width: 2.75rem; min-height: 2.75rem; padding: 0; margin-right: .3rem; color: #8a8a8a; }
.st-key-movimientos .stButton button:hover, .st-key-movimientos .stButton button:active { color: #c62f2f; }
.st-key-movimientos .stButton button [data-testid="stMarkdownContainer"] {
  position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap;
}
.st-key-confirmar_borrado { flex-wrap: nowrap !important; }
.fp-mov { display: flex; align-items: center; gap: .75rem; padding: .65rem .2rem .65rem .85rem; }
.fp-mov .i { font-size: 1.35rem; width: 2.2rem; height: 2.2rem; display: grid; place-items: center;
             background: #f3f6fb; border-radius: 12px; flex: none; }
.fp-mov .x { flex: 1; min-width: 0; }
.fp-mov .n { font-weight: 650; font-size: .95rem; color: #191919; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.fp-mov .s { font-size: .8rem; color: #666; }
.fp-mov .m { font-weight: 750; font-size: 1rem; color: #191919; white-space: nowrap; font-variant-numeric: tabular-nums; }

[data-testid="stMarkdownContainer"] h4 {
  font-size: 1.08rem !important; font-weight: 750; margin-top: .9rem !important; padding-bottom: .1rem !important;
}
</style>
"""
