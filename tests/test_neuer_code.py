"""Prüft: Fordert der Knopf wirklich einen neuen Code an?

Am 01.01.2027 verlangte Apple nach einem Neustart einen Code. Der ging raus,
als niemand davor saß, und „Code erneut senden“ meldete Erfolg, ohne Apple
noch einmal zu fragen - pyicloud schickt je Anmeldung nur einen.
"""
import os, pathlib, sys, tempfile, shutil

BASE = str(pathlib.Path(__file__).resolve().parent.parent / "standort_manager")
DATA = tempfile.mkdtemp(prefix="stm-code-")
os.environ.update(DATA_DIR=DATA, TRANSLATIONS_DIR=f"{BASE}/translations")
sys.path.insert(0, f"{BASE}/app")

import apple
import ha
from pyicloud.exceptions import (
    PyiCloudTrustedDeviceChallengeRequiredException,
    PyiCloudTrustedDevicePromptException,
)
from store import store

ha.melde = lambda *a, **kw: None
ha.meldung_zuruecknehmen = lambda *a, **kw: None


class FakeApi:
    """Ein Code je Anmeldung; weitere Anfragen sind wirkungslos."""
    gesendet = 0
    versand_klappt = True

    def __init__(self, *a, **kw):
        self.requires_2fa = True
        self.requires_2sa = False
        self.is_trusted_session = False
        self.devices = []
        self.two_factor_delivery_method = "trusted_device"
        self._eigener_code = False
        self._unterwegs = FakeApi.versand_klappt
        FakeApi.gesendet += self._unterwegs

    def request_2fa_code(self):
        if not self._unterwegs:
            raise PyiCloudTrustedDevicePromptException("kein Versand")
        return True

    def use_existing_trusted_device_code(self):
        self._eigener_code = True

    def validate_2fa_code(self, code):
        if code == ("222222" if self._eigener_code else "111111"):
            self.requires_2fa = False
            return True
        if self._eigener_code:
            return False
        raise PyiCloudTrustedDeviceChallengeRequiredException("verbraucht")

    def trust_session(self):
        return True


apple.PyiCloudService = FakeApi
store.set_credentials("test@example.com", "geheim")
konto = apple.AppleAccount("test@example.com")

print("1. Neustart: Apple verlangt einen Code, einer geht raus")
konto.restore()
assert konto.state == "twofactor" and FakeApi.gesendet == 1

print("2. Sofort noch einmal: wird gebremst")
assert konto.request_new_code() == {"ok": False, "error_key": "error.code_wait"}
assert FakeApi.gesendet == 1

print("3. Später: ein wirklich neuer Code")
konto._letzter_code = 0
assert konto.request_new_code()["ok"] and FakeApi.gesendet == 2

print("4. Schlägt der Versand fehl, wird das gesagt")
FakeApi.versand_klappt = False
konto._letzter_code = 0
assert konto.request_new_code() == {"ok": False, "error_key": "error.code_not_sent"}
FakeApi.versand_klappt = True

print("5. Falscher Code bleibt falsch")
konto._letzter_code = 0
konto.request_new_code()
assert konto.submit_2fa("000000")["error_key"] == "error.bad_code"

print("6. Code aus den iPhone-Einstellungen wird angenommen")
konto._letzter_code = 0
konto.request_new_code()
assert konto.submit_2fa("222222")["state"] == "ready"

print("7. Doppelt getippt: bleibt angemeldet, kein zweiter Versuch")
zustand = konto.submit_2fa("222222")
assert zustand["state"] == "ready" and zustand["error_key"] is None

shutil.rmtree(DATA, ignore_errors=True)
print("\nAlle Prüfungen bestanden.")
