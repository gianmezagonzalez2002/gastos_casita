import hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from finanzas import acceso

PIN, CLAVE = "482915", "k" * 20 + "Zy-_" * 6
APP = str(Path(__file__).resolve().parent.parent / "streamlit_app.py")


class Reloj:
    t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def limite():
    reloj = Reloj()
    lim = acceso.LimiteIntentos(reloj=reloj)
    lim.reloj = reloj
    return lim


def test_bloquea_al_quinto_fallo_y_se_libera_a_los_15_minutos(limite):
    for _ in range(4):
        assert not limite.probar("000000", PIN)
    assert limite.espera() == 0
    limite.probar("000000", PIN)
    assert limite.espera() == 15 * 60
    assert not limite.probar(PIN, PIN)  # bloqueado: ni el correcto entra
    limite.reloj.t += 15 * 60
    assert limite.espera() == 0 and limite.probar(PIN, PIN)


def test_maximo_20_fallos_al_dia(limite):
    inicio, probados = limite.reloj.t, 0
    while limite.reloj.t < inicio + 24 * 60 * 60 - 1:
        if limite.espera() == 0:
            limite.probar("000000", PIN)
            probados += 1
        else:
            limite.reloj.t += 60
    assert probados == 20


def test_acertar_no_borra_los_fallos(limite):
    for _ in range(4):
        limite.probar("000000", PIN)
    assert limite.probar(f" {PIN} ", PIN)
    limite.probar("000000", PIN)
    assert limite.espera() > 0


def test_intentos_simultaneos_no_se_cuelan(limite):
    with ThreadPoolExecutor(16) as hilos:
        list(hilos.map(lambda i: limite.probar(f"{i:06}", PIN), range(200)))
    assert len(limite._fallos) == 5


def test_caracteres_raros_no_fallan():
    assert not acceso.iguales("ñandú", PIN) and not acceso.iguales("\ud800", PIN)


@pytest.mark.parametrize(("clave", "sirve"), [("", False), ("corta", False), ("x" * 31, False), (CLAVE, True)])
def test_clave_de_enlaces(clave, sirve):
    assert (acceso.clave_valida(clave) is not None) == sirve


# --- La puerta en la app -------------------------------------------------------------------
@pytest.fixture
def abrir(monkeypatch, tmp_path):
    # Sin hoja de Google y con una base de datos vacía, para no tocar datos reales.
    monkeypatch.setenv("FINANZAS_DB", str(tmp_path / "gastos.db"))
    acceso._mtime = Path(acceso.__file__).stat().st_mtime  # que la app no recargue el módulo
    monkeypatch.setattr(acceso, "INTENTOS", acceso.LimiteIntentos())

    def _abrir(k=None, **app):
        at = AppTest.from_file(APP, default_timeout=30)
        at.secrets["app"] = {"pin": PIN, **app}
        if k is not None:
            at.query_params["k"] = k
        return at.run()

    return _abrir


def _entrar(at, pin):
    at.text_input[0].set_value(pin)
    return at.button[0].click().run()


def _dentro(at):
    assert not at.exception
    return len(at.tabs) > 0


def test_enlace_nuevo_entra_sin_pin(abrir):
    assert _dentro(abrir(CLAVE, clave_enlaces=CLAVE))


@pytest.mark.parametrize("k", [None, "", "x", "ñ", "4a1f0c9d2b7e8a63"])
def test_sin_la_clave_pide_pin(abrir, k):
    assert not _dentro(abrir(k, clave_enlaces=CLAVE))


def test_el_enlace_derivado_del_pin_ya_no_sirve(abrir):
    viejo = hashlib.sha256(f"finanzas-en-pareja:{PIN}".encode()).hexdigest()[:16]
    at = abrir(viejo, clave_enlaces=CLAVE)
    assert not _dentro(at) and "enlace nuevo" in at.info[0].value
    assert not _dentro(abrir(viejo))


@pytest.mark.parametrize("clave", ["", "corta"])
def test_clave_ausente_o_corta_no_abre(abrir, clave):
    assert not _dentro(abrir(clave, clave_enlaces=clave))
    at = _entrar(abrir(clave_enlaces=clave), PIN)
    assert _dentro(at) and not any("&k=" in c.value for c in at.code)


def test_pin_correcto_entra_y_muestra_los_enlaces(abrir):
    at = _entrar(abrir(clave_enlaces=CLAVE), PIN)
    assert _dentro(at) and sum(f"&k={CLAVE}" in c.value for c in at.code) == 2


def test_bloqueo_vale_para_otras_sesiones_pero_no_para_el_enlace(abrir):
    at = abrir(clave_enlaces=CLAVE)
    for _ in range(5):
        at = _entrar(at, "000000")
    assert "demasiados intentos" in at.error[0].value and "15 min" in at.error[0].value
    assert not _dentro(_entrar(abrir(clave_enlaces=CLAVE), PIN))
    assert _dentro(abrir(CLAVE, clave_enlaces=CLAVE))
