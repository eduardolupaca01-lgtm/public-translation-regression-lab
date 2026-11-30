"""Report only activation configuration completeness. Never print secret values."""
import os,sys
KEYS=("UNITY_LICENSE","UNITY_EMAIL","UNITY_PASSWORD","UNITY_SERIAL","UNITY_LICENSING_SERVER")
def classify(env):
    license,email,password,serial,server=(bool(env.get(k,"").strip()) for k in KEYS)
    if not any((license,email,password,serial,server)):return "HOLD_NO_ACTIVATION"
    if server:
        return "FLOATING_CONFIGURED" if not any((license,email,password,serial)) else "HOLD_MIXED_ACTIVATION"
    if license and serial:return "HOLD_MIXED_ACTIVATION"
    if not (email and password):return "HOLD_INCOMPLETE_CREDENTIALS"
    if license:return "PERSONAL_CONFIGURED"
    if serial:return "PRO_SERIAL_CONFIGURED"
    return "HOLD_MISSING_LICENSE_OR_SERIAL"
def main():
    state=classify(os.environ)
    print("UNITY_R13_"+state)
    if state.startswith("HOLD"):
        print("Activation configuration incomplete. No editor run or certification.")
        return 2
    print("Configuration present; actual editor activation must still succeed.")
    return 0
if __name__=="__main__":raise SystemExit(main())
