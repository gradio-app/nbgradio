import threading
from typing import Dict, List

import gradio as gr
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


class GradioAppManager:
    """Manages Gradio app execution and deployment."""

    def __init__(self, mode: str = "local", port: int = 7860):
        self.mode = mode
        self.port = port
        self.apps = {}
        self.fastapi_app = None
        self.server_thread = None
        self.server = None

    def execute_gradio_cells(
        self, gradio_cells: Dict[str, List[str]]
    ) -> Dict[str, str]:
        """
        Execute Gradio cells and return app URLs.

        Args:
            gradio_cells: Dict mapping app names to lists of code strings

        Returns:
            Dict mapping app names to their URLs
        """
        if not gradio_cells:
            return {}

        app_urls = {}

        for app_name, code_strings in gradio_cells.items():
            try:
                # Concatenate all code for this app
                full_code = "\n".join(code_strings)

                # Remove the #nbgradio comment line
                lines = full_code.split("\n")
                lines = [
                    line for line in lines if not line.strip().startswith("#nbgradio")
                ]

                # Remove .launch() calls
                modified_lines = []
                for line in lines:
                    if ".launch()" in line:
                        continue
                    modified_lines.append(line)
                full_code = "\n".join(modified_lines)

                # Create a new namespace for execution
                namespace = {}

                # Execute the code
                exec(full_code, namespace)

                # Look for the Gradio interface/demo object
                gradio_app = None
                for key, value in namespace.items():
                    if isinstance(value, (gr.Interface, gr.Blocks, gr.ChatInterface)):
                        gradio_app = value
                        break

                if gradio_app is None:
                    print(f"Warning: No Gradio app found in {app_name}")
                    continue

                if self.mode == "local":
                    # For local mode, store the app
                    self.apps[app_name] = gradio_app
                    app_urls[app_name] = f"http://localhost:{self.port}/{app_name}"
                else:
                    # For spaces mode (not implemented in MVP)
                    app_urls[app_name] = f"https://huggingface.co/spaces/{app_name}"

            except Exception as e:
                print(f"Error executing Gradio app '{app_name}': {e}")
                import traceback

                traceback.print_exc()
                continue

        return app_urls

    def start_local_server(self):
        """Start the local FastAPI server with mounted Gradio apps."""
        if not self.apps:
            return

        self.fastapi_app = FastAPI(title="nbgradio Apps")

        # Add CORS middleware
        self.fastapi_app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

        # Mount each Gradio app
        for app_name, gradio_app in self.apps.items():
            # Create a FastAPI app from the Gradio interface
            # Mount it on a subpath
            gr.mount_gradio_app(self.fastapi_app, gradio_app, f"/{app_name}")

        # Start the server in a background thread
        config = uvicorn.Config(
            self.fastapi_app, host="0.0.0.0", port=self.port, log_level="warning"
        )
        self.server = uvicorn.Server(config)

        # Run in a separate thread
        self.server_thread = threading.Thread(target=self.server.run, daemon=True)
        self.server_thread.start()

        print(f"✅ Started local server on http://localhost:{self.port}")
        for app_name in self.apps:
            print(
                f"   - Gradio app '{app_name}' at http://localhost:{self.port}/{app_name}"
            )

    def stop_local_server(self):
        """Stop the local server."""
        if self.server:
            self.server.should_exit = True


# Global manager instance to maintain server across builds
_manager = None


def deploy_gradio_apps(
    gradio_cells: Dict[str, List[str]], mode: str = "local", port: int = 7860
) -> Dict[str, str]:
    """
    Deploy Gradio apps and return their URLs.

    Args:
        gradio_cells: Dict mapping app names to lists of code strings
        mode: Deployment mode ("local" or "spaces")
        port: Port for local deployment

    Returns:
        Dict mapping app names to their URLs
    """
    global _manager

    if _manager is None:
        _manager = GradioAppManager(mode=mode, port=port)

    app_urls = _manager.execute_gradio_cells(gradio_cells)

    if mode == "local" and app_urls:
        _manager.start_local_server()

    return app_urls
