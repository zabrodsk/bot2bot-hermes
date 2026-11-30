"""Regression coverage for watcher installation from an already-paired profile."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import __init__ as plugin


class ConnectTest(unittest.TestCase):
    def test_existing_watcher_gets_current_profile_permissions_and_clean_env(self):
        for setting, restricted in [(False, True), (True, False), ("true", True)]:
            with self.subTest(setting=setting), tempfile.TemporaryDirectory() as temp:
                home = Path(temp)
                profile = home / "profiles" / "work"
                state = home / "bot"
                state.mkdir()
                (state / "config.json").touch()
                (state / "tool.json").write_text('{"agent":"hermes"}')
                (home / "bin").mkdir()
                (home / "bin/b2b.mjs").touch()
                ctx = Mock()
                ctx.get_config.return_value = setting
                result = Mock(returncode=0, stdout="Watcher for @bot: running, tested.")
                with patch.dict(os.environ, {"HOME": temp, "B2B_HOME": str(state),
                         "HERMES_HOME": "/wrong-profile", "MOCK_PROVIDER_KEY": "dummy",
                         "NODE_OPTIONS": "--inspect", "PATH": "/bin"}, clear=True), \
                     patch.object(plugin, "get_hermes_home", return_value=profile), \
                     patch.object(plugin.shutil, "which", side_effect=lambda name: "/bin/" + name), \
                     patch.object(plugin.subprocess, "check_output", return_value="22.0.0") as probe, \
                     patch.object(plugin.subprocess, "run", return_value=result) as run:
                    self.assertTrue(plugin.command(ctx, "connect").startswith("Ready."))
                install, status = run.call_args_list
                self.assertIn("--install", install.args[0])
                self.assertIn("--status", status.args[0])
                self.assertEqual("--only-b2b" in install.args[0], restricted)
                for call in (probe.call_args, install, status):
                    self.assertEqual(call.kwargs["env"], {"PATH": "/bin", "HOME": temp,
                        "B2B_HOME": str(state.resolve()), "HERMES_HOME": str(profile.resolve())})
