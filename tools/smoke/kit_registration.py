"""Verify a packaged extension in a fresh manager without preloading its SDK."""

import argparse
import importlib.util
import os
import traceback
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extension", type=Path)
    root = parser.parse_args().extension.resolve(strict=True)
    name = "isaac_audio_sensors.omni"
    if root.name != name or not (root / "config/extension.toml").is_file():
        parser.error(f"Extract the archive directly into a {name} directory")
    from isaacsim import SimulationApp

    args = ["--/app/extensions/registryEnabled=false"]
    if cache := os.getenv("ISAAC_SHARED_KIT_ROOT"):
        args.extend(["--portable-root", cache])
    app = SimulationApp({"headless": True, "extra_args": args})
    try:
        import omni.kit.actions.core
        import omni.kit.app

        for module in ("isaac_audio_sensors", "isaac_audio_sensors_omni"):
            if importlib.util.find_spec(module):
                raise RuntimeError(f"Remove {module} from the launcher path first")
        manager = omni.kit.app.get_app().get_extension_manager()
        manager.add_path(str(root.parent))
        app.update()  # Finish local discovery before requesting enable.
        manager.set_extension_enabled_immediate(name, True)
        app.update()
        enabled = manager.get_enabled_extension_id(name)
        if not enabled or Path(manager.get_extension_path(enabled)).resolve() != root:
            raise RuntimeError(f"Kit did not enable {root}")
        # Kit may report enabled even if Python startup raised an exception.
        actions = omni.kit.actions.core.get_action_registry()
        if not actions.get_action(enabled, "toggle_window"):
            raise RuntimeError(f"{enabled} did not register its window action")
        import optional_audio

        import isaac_audio_sensors

        if not Path(isaac_audio_sensors.__file__).resolve().is_relative_to(root):
            raise RuntimeError("Kit imported a different SDK")
        optional_audio.main()
        manager.set_extension_enabled_immediate(name, False)
        app.update()
        if manager.is_extension_enabled(name) or actions.get_action(
            enabled, "toggle_window"
        ):
            raise RuntimeError(f"{enabled} did not shut down")
        print(f"Enabled, exercised and disabled {enabled} from {root}", flush=True)
    except BaseException:
        traceback.print_exc()
        app.close(exit_code=1)
        raise
    app.close()


if __name__ == "__main__":
    main()
