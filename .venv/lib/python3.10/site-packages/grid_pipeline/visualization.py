"""
Visualization module for GRID Pipeline Framework.

This module provides functions to visualize workflow dataflow graphs
in various formats (PDF, PNG, SVG, etc.) using the Graphviz library.
"""

import os
from typing import Optional, Dict, Any

try:
    import graphviz
    GRAPHVIZ_AVAILABLE = True
except ImportError:
    GRAPHVIZ_AVAILABLE = False


class VisualizationError(Exception):
    """Exception raised for visualization errors."""
    pass


def _check_graphviz():
    """Check if graphviz is available."""
    if not GRAPHVIZ_AVAILABLE:
        raise VisualizationError(
            "Graphviz is not installed. Please install it with: "
            "pip install graphviz"
        )


def _get_node_shape(node) -> str:
    """Get the appropriate shape for a node based on its type."""
    node_type = type(node).__name__
    
    shape_map = {
        'LoadNode': 'box',
        'ProcessNode': 'ellipse',
        'FilterNode': 'diamond',
        'ExportNode': 'box',
    }
    
    return shape_map.get(node_type, 'ellipse')


def _get_node_color(node) -> str:
    """Get the appropriate color for a node based on its type."""
    node_type = type(node).__name__
    
    color_map = {
        'LoadNode': 'lightblue',
        'ProcessNode': 'lightgreen',
        'FilterNode': 'lightyellow',
        'ExportNode': 'lightcoral',
    }
    
    return color_map.get(node_type, 'white')


def _get_edge_style(edge) -> Dict[str, str]:
    """Get the appropriate style attributes for an edge based on its mode."""
    from . import EdgeMode
    
    mode_styles = {
        EdgeMode.SYNC: {'style': 'solid', 'label': 'SYNC'},
        EdgeMode.ASYNC: {'style': 'dashed', 'label': 'ASYNC'},
        EdgeMode.BATCH: {'style': 'bold', 'label': 'BATCH'},
        EdgeMode.STREAM: {'style': 'dotted', 'label': 'STREAM'},
        EdgeMode.BROADCAST: {'style': 'solid', 'label': 'BROADCAST', 'arrowhead': 'normal'},
    }
    
    return mode_styles.get(edge.mode, {'style': 'solid', 'label': ''})


def workflow_to_dot(workflow, graph_attrs: Optional[Dict[str, Any]] = None) -> str:
    """
    Convert a workflow to DOT graph description format.
    
    Args:
        workflow: The Workflow object to visualize
        graph_attrs: Optional dictionary of graph attributes (e.g., rankdir, dpi)
    
    Returns:
        str: DOT format string representing the workflow graph
    """
    lines = ['digraph Workflow {']
    
    # Set default graph attributes
    default_attrs = {
        'rankdir': 'LR',  # Left to right layout
        'dpi': '300',
        'bgcolor': 'white',
        'fontname': 'Arial',
        'fontsize': '12',
    }
    
    if graph_attrs:
        default_attrs.update(graph_attrs)
    
    # Add graph attributes
    for key, value in default_attrs.items():
        lines.append(f'  {key}="{value}";')
    
    # Add title
    lines.append(f'  label="{workflow.name}";')
    lines.append('  labelloc="t";')
    
    # Add nodes
    for name, node in workflow.nodes.items():
        node_type = type(node).__name__
        shape = _get_node_shape(node)
        color = _get_node_color(node)
        
        label = f"{name}\\n({node_type})"
        lines.append(
            f'  "{name}" [label="{label}", shape={shape}, '
            f'style=filled, fillcolor="{color}"];'
        )
    
    # Add edges
    for edge in workflow.edges:
        source = edge.source_node.name
        target = edge.target_node.name
        style_attrs = _get_edge_style(edge)
        
        attrs = ', '.join(f'{k}="{v}"' for k, v in style_attrs.items())
        lines.append(f'  "{source}" -> "{target}" [{attrs}];')
    
    lines.append('}')
    return '\n'.join(lines)


def visualize_workflow(workflow, output_path: str, 
                       format: Optional[str] = None,
                       graph_attrs: Optional[Dict[str, Any]] = None,
                       view: bool = False) -> str:
    """
    Visualize a workflow and save it to a file.
    
    This function generates a visual representation of the workflow's dataflow
    graph, showing all nodes and their connections with appropriate styling.
    
    Args:
        workflow: The Workflow object to visualize
        output_path: Path where the visualization file should be saved
        format: Output format (e.g., 'pdf', 'png', 'svg'). If None, inferred from output_path
        graph_attrs: Optional dictionary of Graphviz graph attributes
        view: If True, automatically open the generated file (default: False)
    
    Returns:
        str: Path to the generated visualization file
    
    Raises:
        VisualizationError: If graphviz is not installed or visualization fails
    
    Example:
        >>> import grid_pipeline as gp
        >>> workflow = gp.Workflow("my-pipeline")
        >>> # ... add nodes and edges ...
        >>> gp.visualize_workflow(workflow, "pipeline.pdf")
    """
    _check_graphviz()
    
    # Infer format from output_path if not specified
    if format is None:
        _, ext = os.path.splitext(output_path)
        if ext:
            format = ext[1:]  # Remove the leading dot
        else:
            format = 'pdf'  # Default format
    
    # Remove extension from output_path for graphviz
    # (graphviz adds it automatically)
    base_path, ext = os.path.splitext(output_path)
    if ext and ext[1:] == format:
        output_path = base_path
    
    # Generate DOT representation
    dot_source = workflow_to_dot(workflow, graph_attrs)
    
    # Create Graphviz object
    try:
        graph = graphviz.Source(dot_source)
        
        # Render the graph
        output_file = graph.render(
            filename=output_path,
            format=format,
            cleanup=True,  # Remove intermediate DOT file
            view=view
        )
        
        return output_file
        
    except Exception as e:
        raise VisualizationError(f"Failed to generate visualization: {str(e)}")


def save_dot(workflow, output_path: str) -> str:
    """
    Save the workflow graph as a DOT file (Graphviz format).
    
    This is useful if you want to manually edit the graph or use other
    Graphviz tools to render it.
    
    Args:
        workflow: The Workflow object to visualize
        output_path: Path where the DOT file should be saved
    
    Returns:
        str: Path to the generated DOT file
    
    Example:
        >>> import grid_pipeline as gp
        >>> workflow = gp.Workflow("my-pipeline")
        >>> # ... add nodes and edges ...
        >>> gp.save_dot(workflow, "pipeline.dot")
    """
    dot_source = workflow_to_dot(workflow)
    
    with open(output_path, 'w') as f:
        f.write(dot_source)
    
    return output_path
