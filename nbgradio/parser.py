import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import nbformat


class NotebookCell:
    """Represents a parsed notebook cell."""
    
    def __init__(self, cell_type: str, source: str, cell_id: Optional[str] = None):
        self.cell_type = cell_type
        self.source = source
        self.cell_id = cell_id
        self.is_gradio = False
        self.gradio_name = None


class NotebookParser:
    """Parses Jupyter notebooks and extracts Gradio cells."""
    
    def __init__(self):
        self.gradio_pattern = re.compile(r'#nbgradio\s+name\s*=\s*["\']([^"\']+)["\']')
    
    def parse_notebook(self, notebook_path: Path) -> Tuple[str, List[NotebookCell], Dict[str, List[str]]]:
        """
        Parse a Jupyter notebook file.
        
        Returns:
            Tuple of (notebook_title, list_of_cells, gradio_cells_by_name)
        """
        with open(notebook_path, 'r', encoding='utf-8') as f:
            nb = nbformat.read(f, as_version=4)
        
        # Extract notebook title from filename or first markdown cell
        title = self._extract_title(nb, notebook_path)
        
        cells = []
        gradio_cells = {}
        
        for i, cell in enumerate(nb.cells):
            cell_type = cell.cell_type
            source = cell.source
            
            # Handle multi-line source
            if isinstance(source, list):
                source = ''.join(source)
            
            notebook_cell = NotebookCell(cell_type, source, cell_id=f"cell_{i}")
            
            # Check if this is a Gradio cell
            if cell_type == 'code':
                match = self.gradio_pattern.search(source)
                if match:
                    gradio_name = match.group(1)
                    notebook_cell.is_gradio = True
                    notebook_cell.gradio_name = gradio_name
                    
                    if gradio_name not in gradio_cells:
                        gradio_cells[gradio_name] = []
                    gradio_cells[gradio_name].append(source)
            
            cells.append(notebook_cell)
        
        return title, cells, gradio_cells
    
    def _extract_title(self, nb: nbformat.NotebookNode, notebook_path: Path) -> str:
        """Extract title from notebook metadata or filename."""
        # Try to get title from notebook metadata
        if 'title' in nb.metadata:
            return nb.metadata['title']
        
        # Try to extract from first markdown cell
        for cell in nb.cells:
            if cell.cell_type == 'markdown':
                source = cell.source
                if isinstance(source, list):
                    source = ''.join(source)
                
                # Look for # Title pattern
                lines = source.split('\n')
                for line in lines:
                    line = line.strip()
                    if line.startswith('# '):
                        return line[2:].strip()
                break
        
        # Fallback to filename
        return notebook_path.stem.replace('_', ' ').replace('-', ' ').title()


def parse_notebooks(notebook_paths: List[Path]) -> Dict[str, Tuple[str, List[NotebookCell], Dict[str, List[str]]]]:
    """
    Parse multiple notebook files.
    
    Returns:
        Dictionary mapping notebook paths to parsed data
    """
    parser = NotebookParser()
    results = {}
    
    for notebook_path in notebook_paths:
        if notebook_path.exists():
            results[str(notebook_path)] = parser.parse_notebook(notebook_path)
        else:
            raise FileNotFoundError(f"Notebook not found: {notebook_path}")
    
    return results
