"""Stage a user-session policy in the macOS Data add-on for OPD2513."""
from pathlib import Path
import argparse
import plistlib

LABEL = "org.unixnu.opd2513.desktop"
FOLDER = "Library/OPD2513"


def login_keyboard():
    label = "org.unixnu.opd2513.login-keyboard"
    script = Path(__file__).with_name('desktop') / 'login-keyboard.js'
    return f"Library/LaunchAgents/{label}.plist", plistlib.dumps({
        "Label": label,
        "ProgramArguments": ["/usr/bin/osascript", "-l", "JavaScript", "-e", script.read_text(encoding="utf-8")],
        "LimitLoadToSessionType": "LoginWindow",
        "RunAtLoad": True,
    })


def entries(profile):
    if profile not in {"developer", "full"}:
        raise ValueError(profile)
    source = Path(__file__).resolve().parent / "desktop"
    files = {f"{FOLDER}/{name}": (source / name).read_bytes()
             for name in ("agents.txt", "appearance.js", "profile.sh")}
    agent = {
        "Label": LABEL,
        "ProgramArguments": ["/bin/bash", f"/{FOLDER}/profile.sh", profile, "login"],
        "LimitLoadToSessionType": "Aqua",
        "RunAtLoad": True,
        "ProcessType": "Background",
    }
    files[f"Library/LaunchAgents/{LABEL}.plist"] = plistlib.dumps(agent)
    name, body = login_keyboard()
    files[name] = body
    return files


def stage(profile, out):
    for name, body in entries(profile).items():
        dest = out / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
        dest.chmod(0o644)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("profile", choices=("developer", "full"))
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    stage(args.profile, args.out)
