import re
import socket
import threading
from pathlib import Path
from typing import Dict, List

import gradio as gr
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


def find_available_port(start_port: int = 7860) -> int:
    """Find the next available port starting from start_port."""
    port = start_port
    while True:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(("0.0.0.0", port))
                return port
        except OSError:
            port += 1
            if port > 65535:  # Max port number
                raise RuntimeError("No available ports found")


class GradioAppManager:
    """Manages Gradio app execution and deployment."""

    def __init__(
        self,
        mode: str = "local",
        port: int = 7860,
        output_dir: Path = None,
        overwrite: bool = False,
    ):
        self.mode = mode
        self.requested_port = port
        self.port = find_available_port(port) if mode == "local" else port
        self.output_dir = output_dir or Path("site")
        self.overwrite = overwrite
        self.apps = {}
        self.fastapi_app = None
        self.server_thread = None
        self.server = None

    def execute_gradio_cells(
        self, gradio_cells: Dict[str, List[str]]
    ) -> Dict[str, str]:
        """Execute Gradio cells and return app URLs."""
        if not gradio_cells:
            return {}

        app_urls = {}

        for app_name, code_strings in gradio_cells.items():
            try:
                full_code = "\n".join(code_strings)

                lines = full_code.split("\n")
                nbgradio_pattern = re.compile(r"#\s*nbgradio")
                lines = [
                    line for line in lines if not nbgradio_pattern.match(line.strip())
                ]

                modified_lines = []
                for line in lines:
                    if ".launch()" in line:
                        continue
                    modified_lines.append(line)
                full_code = "\n".join(modified_lines)

                namespace = {
                    "__builtins__": __builtins__,
                    "gr": gr,
                    "gradio": gr,
                }

                exec(full_code, namespace)

                gradio_app = None
                for key, value in namespace.items():
                    if isinstance(value, (gr.Interface, gr.Blocks, gr.ChatInterface)):
                        gradio_app = value
                        break

                if gradio_app is None:
                    continue

                if hasattr(gradio_app, "dev_mode"):
                    gradio_app.dev_mode = False

                if self.mode == "local":
                    self.apps[app_name] = gradio_app
                    app_urls[app_name] = f"http://localhost:{self.port}/{app_name}"
                else:
                    app_urls[app_name] = f"https://huggingface.co/spaces/{app_name}"

            except Exception:
                continue

        return app_urls

    def start_local_server(self):
        """Start the local FastAPI server with mounted Gradio apps and main page."""
        self.fastapi_app = FastAPI(title="nbgradio Development Server")

        self.fastapi_app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

        static_dir = self.output_dir / "static"
        if static_dir.exists():
            self.fastapi_app.mount(
                "/static", StaticFiles(directory=str(static_dir)), name="static"
            )

        for app_name, gradio_app in self.apps.items():
            gr.mount_gradio_app(self.fastapi_app, gradio_app, path=f"/{app_name}")

        index_file = self.output_dir / "index.html"
        if index_file.exists():

            @self.fastapi_app.get("/")
            async def serve_main_page():
                return FileResponse(str(index_file))

        config = uvicorn.Config(
            self.fastapi_app, host="0.0.0.0", port=self.port, log_level="warning"
        )
        self.server = uvicorn.Server(config)

        self.server_thread = threading.Thread(target=self.server.run, daemon=True)
        self.server_thread.start()

        print(f"✅ nbgradio development server started!")
        if self.port != self.requested_port:
            print(
                f"   ℹ️  Port {self.requested_port} was in use, using port {self.port} instead"
            )
        print(f"   📖 Main page: http://localhost:{self.port}/")
        for app_name in self.apps:
            print(
                f"   ⚡ Gradio app '{app_name}': http://localhost:{self.port}/{app_name}"
            )

    def stop_local_server(self):
        """Stop the local server."""
        if self.server:
            self.server.should_exit = True


_manager = None


def deploy_gradio_apps(
    gradio_cells: Dict[str, List[str]],
    mode: str = "local",
    port: int = 7860,
    output_dir: Path = None,
    overwrite: bool = False,
    start_server: bool = True,
) -> tuple[Dict[str, str], int]:
    """Deploy Gradio apps and return their URLs and the actual port used."""
    global _manager

    if _manager and _manager.server:
        _manager.stop_local_server()
    _manager = GradioAppManager(
        mode=mode, port=port, output_dir=output_dir, overwrite=overwrite
    )

    app_urls = _manager.execute_gradio_cells(gradio_cells)

    if mode == "local" and start_server:
        _manager.start_local_server()

    return app_urls, _manager.port
