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


def button_agent():
    label = "org.unixnu.opd2513.buttons"
    job = {"Label": label, "ProgramArguments": ["/Library/OPD2513/button-agent"],
           "LimitLoadToSessionType": ["LoginWindow", "Aqua"], "RunAtLoad": True}
    return f"Library/LaunchAgents/{label}.plist", plistlib.dumps(job)


def entries(profile):
    if profile not in {"developer", "full"}:
        raise ValueError(profile)
    source = Path(__file__).resolve().parent / "desktop"
    files = {f"{FOLDER}/{name}": (source / name).read_bytes()
             for name in ("agents.txt", "appearance.js", "profile.sh", "tablet-defaults.sh")}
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


def stage(profile, out, button_binary=None):
    files = entries(profile)
    if button_binary:
        name, body = button_agent()
        files[name] = body
        files[f"{FOLDER}/button-agent"] = button_binary.read_bytes()
    for name, body in files.items():
        dest = out / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
        dest.chmod(0o755 if name == f"{FOLDER}/button-agent" else 0o644)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("profile", choices=("developer", "full"))
    ap.add_argument("out", type=Path)
    ap.add_argument("--button-agent", type=Path)
    args = ap.parse_args()
    stage(args.profile, args.out, args.button_agent)
