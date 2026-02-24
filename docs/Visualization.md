# Workflow Visualization

This document describes the workflow visualization feature in GRID Pipeline Framework.

## Overview

The visualization feature allows you to generate visual representations of your workflow's dataflow graph before execution. This helps with:

- **Understanding** workflow structure and data flow
- **Debugging** pipeline issues and bottlenecks
- **Documenting** pipeline architectures for team collaboration
- **Validating** graph structure visually

## Quick Start

```python
import grid_pipeline as gp

# Create and build your workflow
workflow = gp.Workflow("my-pipeline")
# ... add nodes and edges ...

# Generate visualization
workflow.visualize("pipeline.pdf")
```

## Installation

### Python Package

Install the visualization dependencies:

```bash
# Install grid_pipeline with visualization extras
pip install 'grid_pipeline[visualization]'

# Or install graphviz separately
pip install graphviz
```

### System Requirements

You need the Graphviz system package installed:

**Ubuntu/Debian:**
```bash
sudo apt-get install graphviz
```

**macOS:**
```bash
brew install graphviz
```

**Windows:**
- Download from: https://graphviz.org/download/
- Add to PATH during installation

**Verify installation:**
```bash
dot -V
# Should output: dot - graphviz version X.X.X
```

## Usage

### Basic Usage

```python
import grid_pipeline as gp

# Create workflow
workflow = gp.Workflow("data-processing")

# Add nodes
source = gp.LoadNode("input", "file", "data.dat")
processor = gp.ProcessNode("transform", lambda b: b)
sink = gp.ExportNode("output", "file", "result.dat")

workflow.add_node(source)
workflow.add_node(processor)
workflow.add_node(sink)

# Connect nodes
workflow.connect("input", "transform", gp.EdgeMode.STREAM)
workflow.connect("transform", "output", gp.EdgeMode.STREAM)

# Generate visualization
workflow.visualize("pipeline.pdf")
```

### Multiple Output Formats

Generate visualizations in different formats:

```python
# PDF (high quality, good for documentation)
workflow.visualize("pipeline.pdf")

# PNG (for web pages and presentations)
workflow.visualize("pipeline.png")

# SVG (vector format, scalable)
workflow.visualize("pipeline.svg")

# Explicitly specify format
workflow.visualize("output", format="pdf")
```

### Custom Graph Attributes

Customize the visualization appearance:

```python
# Top-to-bottom layout instead of left-to-right
workflow.visualize(
    "pipeline.pdf",
    graph_attrs={'rankdir': 'TB'}
)

# High DPI for better quality
workflow.visualize(
    "pipeline.png",
    graph_attrs={'dpi': '300'}
)

# Custom styling
workflow.visualize(
    "pipeline.pdf",
    graph_attrs={
        'rankdir': 'LR',
        'dpi': '300',
        'bgcolor': 'white',
        'fontname': 'Helvetica',
        'fontsize': '14'
    }
)
```

### Saving DOT Files

Save the workflow as a DOT file for manual editing:

```python
# Save as DOT file
workflow.save_dot("pipeline.dot")

# You can then edit the DOT file and render it manually:
# dot -Tpdf pipeline.dot -o pipeline.pdf
```

### Getting DOT Source

Get the DOT source as a string:

```python
dot_source = workflow.to_dot()
print(dot_source)
```

### Automatic Viewing

Open the generated visualization automatically:

```python
# This will generate and open the file in your default viewer
workflow.visualize("pipeline.pdf", view=True)
```

## Visual Elements

### Node Colors and Shapes

The visualization uses different colors and shapes for different node types:

| Node Type    | Color       | Shape   | Description                    |
|--------------|-------------|---------|--------------------------------|
| LoadNode     | Light Blue  | Box     | Data source/input nodes        |
| ProcessNode  | Light Green | Ellipse | Processing/transformation nodes|
| FilterNode   | Light Yellow| Diamond | Filtering nodes                |
| ExportNode   | Light Coral | Box     | Data sink/output nodes         |

### Edge Styles

Different edge modes are represented with different line styles:

| Edge Mode   | Style         | Label        |
|-------------|---------------|--------------|
| SYNC        | Solid line    | "SYNC"       |
| ASYNC       | Dashed line   | "ASYNC"      |
| BATCH       | Bold line     | "BATCH"      |
| STREAM      | Dotted line   | "STREAM"     |
| BROADCAST   | Solid line    | "BROADCAST"  |

### Labels

- **Node labels** show the node name and type (e.g., "processor (ProcessNode)")
- **Edge labels** show the transfer mode
- **Graph title** shows the workflow name

## API Reference

### Functions

#### `visualize_workflow(workflow, output_path, format=None, graph_attrs=None, view=False)`

Generate visualization and save to file.

**Parameters:**
- `workflow`: Workflow object to visualize
- `output_path`: Where to save the file
- `format`: Output format ('pdf', 'png', 'svg', etc.)
- `graph_attrs`: Custom Graphviz attributes
- `view`: Auto-open the file

**Returns:** Path to generated file

#### `save_dot(workflow, output_path)`

Save workflow as DOT file.

**Parameters:**
- `workflow`: Workflow object
- `output_path`: Where to save DOT file

**Returns:** Path to generated file

#### `workflow_to_dot(workflow, graph_attrs=None)`

Convert workflow to DOT string.

**Parameters:**
- `workflow`: Workflow object
- `graph_attrs`: Custom graph attributes

**Returns:** DOT format string

### Workflow Methods

These methods are available on `Workflow` instances:

```python
workflow.visualize(output_path, format=None, graph_attrs=None, view=False)
workflow.save_dot(output_path)
workflow.to_dot(graph_attrs=None)
```

### Exception

`VisualizationError` - Raised when:
- Graphviz is not installed
- Invalid output path
- Rendering fails

```python
try:
    workflow.visualize("output.pdf")
except gp.VisualizationError as e:
    print(f"Error: {e}")
```

## Examples

### Simple Linear Pipeline

```python
workflow = gp.Workflow("simple-pipeline")

source = gp.LoadNode("source", "file", "input.dat")
processor = gp.ProcessNode("processor", lambda b: b)
sink = gp.ExportNode("sink", "file", "output.dat")

workflow.add_node(source)
workflow.add_node(processor)
workflow.add_node(sink)

workflow.connect("source", "processor", gp.EdgeMode.SYNC)
workflow.connect("processor", "sink", gp.EdgeMode.SYNC)

workflow.visualize("simple_pipeline.pdf")
```

### Complex Pipeline with Branching

```python
workflow = gp.Workflow("complex-pipeline")

# Input
source = gp.LoadNode("data_source", "file", "input.dat")

# Processing stages
normalize = gp.ProcessNode("normalizer", normalize_func)
amplify = gp.ProcessNode("amplifier", amplify_func)

# Quality control
quality = gp.FilterNode("quality_check", quality_func)

# Multiple outputs
output1 = gp.ExportNode("processed", "file", "processed.dat")
output2 = gp.ExportNode("archive", "file", "archive.dat")

# Build graph
workflow.add_node(source)
workflow.add_node(normalize)
workflow.add_node(amplify)
workflow.add_node(quality)
workflow.add_node(output1)
workflow.add_node(output2)

# Connect with different edge modes
workflow.connect("data_source", "normalizer", gp.EdgeMode.STREAM)
workflow.connect("normalizer", "amplifier", gp.EdgeMode.SYNC)
workflow.connect("amplifier", "quality_check", gp.EdgeMode.ASYNC)
workflow.connect("quality_check", "processed", gp.EdgeMode.BATCH)
workflow.connect("quality_check", "archive", gp.EdgeMode.BROADCAST)

# Generate visualization
workflow.visualize("complex_pipeline.pdf")
workflow.visualize("complex_pipeline.png")
```

### Using Standalone Functions

```python
import grid_pipeline as gp

# Build workflow
workflow = gp.Workflow("my-pipeline")
# ... add nodes and edges ...

# Use standalone function
gp.visualize_workflow(workflow, "output.pdf")

# Save DOT file
gp.save_dot(workflow, "workflow.dot")

# Get DOT source
dot_source = gp.workflow_to_dot(workflow)
print(dot_source)
```

## Best Practices

1. **Generate visualizations early** - Create visualizations during development to verify graph structure
2. **Use appropriate formats**:
   - PDF for documentation and printing
   - PNG for embedding in presentations
   - SVG for web pages (scalable)
   - DOT for manual editing
3. **Customize for readability** - Adjust `rankdir` and `dpi` for better layout
4. **Include in documentation** - Check visualizations into version control alongside code
5. **Validate before execution** - Always visualize complex pipelines before running them

## Troubleshooting

### "graphviz not installed" Error

Install the Python package:
```bash
pip install graphviz
```

And the system package (see Installation section above).

### "Graphviz's executables not found" Error

Graphviz is installed but not in PATH. Either:
1. Add Graphviz to your PATH
2. Or install system package properly

### Output File Not Generated

Check:
- Write permissions for the output directory
- Valid file path (no invalid characters)
- Sufficient disk space

### Visualization Looks Cluttered

Try:
- Different `rankdir` (LR, TB, RL, BT)
- Increase DPI for better quality
- Simplify complex workflows into stages

## Supported Output Formats

Graphviz supports many output formats:

- **Vector formats**: pdf, svg, eps, ps
- **Raster formats**: png, jpg, gif, bmp
- **Text formats**: dot, plain, json
- **Other**: See `dot -T?` for full list

## Advanced Usage

### Custom Node Styling (Future)

Currently, node styles are predefined. Future versions may support:
```python
# Example of potential future API
workflow.visualize(
    "output.pdf",
    node_styles={
        'processor': {'fillcolor': 'red', 'shape': 'box'}
    }
)
```

### Integration with CI/CD

Generate visualizations automatically in your CI pipeline:
```yaml
# Example: GitHub Actions
- name: Generate Workflow Visualizations
  run: |
    python generate_workflow_viz.py
    git add workflows/*.pdf
    git commit -m "Update workflow visualizations"
```

## See Also

- [Python API Documentation](Python_API.md)
- [Examples](../python/examples/workflow_visualization.py)
- [Graphviz Documentation](https://graphviz.org/documentation/)
