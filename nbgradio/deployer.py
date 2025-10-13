import asyncio
import sys
from pathlib import Path
from typing import Dict, List, Optional

import gradio as gr
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn


class GradioAppManager:
    """Manages Gradio app execution and deployment."""
    
    def __init__(self, mode: str = "local", port: int = 7860):
        self.mode = mode
        self.port = port
        self.apps = {}
        self.fastapi_app = None
        self.server_task = None
    
    def execute_gradio_cells(self, gradio_cells: Dict[str, List[str]]) -> Dict[str, str]:
        """
        Execute Gradio cells and return app URLs.
        
        Args:
            gradio_cells: Dict mapping app names to lists of code strings
        
        Returns:
            Dict mapping app names to their URLs
        """
        app_urls = {}
        
        for app_name, code_strings in gradio_cells.items():
            try:
                # Concatenate all code for this app
                full_code = '\n'.join(code_strings)
                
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
                    # For local mode, we'll mount the app later
                    self.apps[app_name] = gradio_app
                    app_urls[app_name] = f"http://localhost:{self.port}/{app_name}"
                else:
                    # For spaces mode, we'd deploy here (not implemented in MVP)
                    app_urls[app_name] = f"https://huggingface.co/spaces/{app_name}"
                
            except Exception as e:
                print(f"Error executing Gradio app '{app_name}': {e}")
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
            # Mount the Gradio app's FastAPI app under the app name
            self.fastapi_app.mount(f"/{app_name}", gradio_app.fastapi_app)
        
        # Start the server
        config = uvicorn.Config(
            self.fastapi_app,
            host="0.0.0.0",
            port=self.port,
            log_level="info"
        )
        server = uvicorn.Server(config)
        
        # Run in a separate thread
        import threading
        self.server_thread = threading.Thread(target=server.run, daemon=True)
        self.server_thread.start()
        
        print(f"Started local server on http://localhost:{self.port}")
    
    def stop_local_server(self):
        """Stop the local server."""
        if self.server_thread and self.server_thread.is_alive():
            # Note: This is a simplified approach. In production, you'd want proper shutdown handling
            pass


def deploy_gradio_apps(gradio_cells: Dict[str, List[str]], mode: str = "local", port: int = 7860) -> Dict[str, str]:
    """
    Deploy Gradio apps and return their URLs.
    
    Args:
        gradio_cells: Dict mapping app names to lists of code strings
        mode: Deployment mode ("local" or "spaces")
        port: Port for local deployment
    
    Returns:
        Dict mapping app names to their URLs
    """
    manager = GradioAppManager(mode=mode, port=port)
    app_urls = manager.execute_gradio_cells(gradio_cells)
    
    if mode == "local" and app_urls:
        manager.start_local_server()
    
    return app_urls
