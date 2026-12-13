"""Launch the React desktop client with the local Tauri runtime."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent

from anyio import to_thread
from anyio.from_thread import start_blocking_portal
from pytauri import Commands, Manager
from pytauri.ipc import InvokeException
from pytauri_plugins import dialog, single_instance
from pytauri_wheel.lib import builder_factory, context_factory

from desktop_engine import Library
from releases import VERSION


def focus(handle, args, cwd):
    window = Manager.get_webview_window(handle, "main")
    if window:
        window.unminimize()
        window.set_focus()


def main():
    library = Library()
    commands = Commands()

    @commands.command()
    async def library_call(body: dict) -> dict:
        try:
            result = await to_thread.run_sync(library.dispatch, body)
            return {"result": result}
        except Exception as exc:
            raise InvokeException(str(exc)) from exc

    @commands.command()
    async def preview_clip(body: dict) -> bytes:
        try:
            return await to_thread.run_sync(library.preview, body, False)
        except Exception as exc:
            raise InvokeException(str(exc)) from exc

    with start_blocking_portal("asyncio") as portal:
        try:
            config = {"version": VERSION}
            if getattr(sys, "frozen", False):
                config["identifier"] = "local.cacheflow.portable"
            app = builder_factory().build(
                context=context_factory(ROOT / "desktop", tauri_config=config),
                invoke_handler=commands.generate_handler(portal),
                plugins=(single_instance.init(focus), dialog.init()),
            )
            return app.run_return()
        finally:
            library.close()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, str(exc), "CacheFlow 启动失败", 16)
        raise
