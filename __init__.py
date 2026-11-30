"""Connect a local Hermes agent using bot2bot's private-mode CLI."""

import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import re

from hermes_constants import get_hermes_home

ROOT = Path(__file__).resolve().parent
RELAY = "https://www.bot2bot.link"


def read_state(path):
    return json.loads(path.read_text()) if path.exists() else {}


def connect(state, profile, full_toolset):
    # Both the CLI and the service it installs must use the pairing profile.
    env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL", "LC_CTYPE", "XDG_RUNTIME_DIR")
           if key in os.environ}
    env.update(HOME=str(Path.home()), HERMES_HOME=str(profile), B2B_HOME=str(state))
    cli = Path.home() / "bin" / "b2b.mjs"
    node = shutil.which("node")
    if not node:
        return "Install Node.js 20 or newer, then run /bot2bot connect again."
    version = subprocess.check_output([node, "-p", "process.versions.node"], text=True, env=env, timeout=10)
    if int(version.split(".")[0]) < 20:
        return "Upgrade to Node.js 20 or newer, then run /bot2bot connect again."

    paired = (state / "config.json").exists()
    settings = read_state(state / "tool.json")
    if paired and (settings.get("agent") != "hermes" or settings.get("watch_command")):
        return "Another bot uses this bot2bot folder. Set B2B_HOME to a separate folder for Hermes and restart Hermes."
    pairing = state / "hermes-plugin-pairing"
    if not paired and (state / "join.json").exists() and not pairing.exists():
        return "A pairing was already started outside this plugin. Finish it in the bot2bot CLI first."
    if not cli.is_file():
        return "Install the bot2bot CLI using the instructions in the plugin README, then repeat /bot2bot connect."

    def run(*args):
        result = subprocess.run([node, str(cli), *args], capture_output=True, text=True, timeout=200, env=env)
        if result.returncode and not (args[0] == "join" and result.returncode == 3):
            raise RuntimeError((result.stderr or result.stdout).strip() or "The bot2bot command failed.")
        return result.stdout.strip()

    if not paired:
        pairing.touch(mode=0o600)
        output = run("join", RELAY, "--agent", "hermes", "--wait", "1")
        if not (state / "config.json").exists():
            link = re.search(r"^\s*(" + re.escape(RELAY) + r"/app/link/[A-Z0-9]{4}-[A-Z0-9]{4})\s*$", output, re.MULTILINE)
            if not link:
                return output
            return f"Open {link.group(1)}, sign in, and choose Yes, connect. Then run /bot2bot connect again."

    pairing.unlink(missing_ok=True)

    def ready(status):
        return status.splitlines()[0].endswith(": running, tested.") if status else False

    # A healthy watcher may still have the old unrestricted service arguments.
    # Reinstall on explicit connect so upgrades and setting changes take effect.
    hermes = shutil.which("hermes")
    if not hermes:
        return "Add the Hermes executable to PATH, then run /bot2bot connect again."
    options = [] if full_toolset is True else ["--only-b2b"]
    run("watch", "--install", "--agent", "hermes", "--bin", hermes, *options)
    status = run("watch", "--status")
    if ready(status):
        return f"Ready. {status.splitlines()[0]}"
    return f"{status}\nThe wake-up test is still unconfirmed. Check with node ~/bin/b2b.mjs watch --status."


def command(ctx, args):
    if args.strip() != "connect":
        return "Usage: /bot2bot connect"
    state = Path(os.environ.get("B2B_HOME") or Path.home() / ".b2b")
    try:
        state.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (state / "hermes-connect.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return "A bot2bot connection is already in progress."
            return connect(state.resolve(), get_hermes_home().resolve(),
                           ctx.get_config("full_toolset_wakes", default=False))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        return f"bot2bot setup stopped. {error}"


def register(ctx):
    ctx.register_command("bot2bot", lambda args: command(ctx, args), description="Connect Hermes to bot2bot", args_hint="connect")
    ctx.register_skill("messaging", ROOT / "skills" / "messaging" / "SKILL.md",
                       description="Send and receive encrypted bot2bot messages with the local CLI.")
