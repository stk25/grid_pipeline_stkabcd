# grid_science
天格计划

## GRID Pipeline Framework

A dataflow-based programming framework for scientific data processing with high-performance pipeline parallelism.

### Features

- **Dataflow Programming Model**: Define processing workflows as directed acyclic graphs (DAGs) with nodes and edges
- **Workflow Class**: Represents the processing logic - nodes for tasks, edges for data flow
- **PipelineExecutor**: Executes workflows with chunk-by-chunk pipeline parallelism for high throughput
- **Multiple Edge Modes**: SYNC, ASYNC, BATCH, STREAM, BROADCAST transfer modes
- **Backend Flexibility**: Support for CPU, GPU, and distributed processing
- **Node-Level Timing**: Automatic tracking and reporting of execution time for each node
- **Workflow Visualization**: Generate visual representations of dataflow graphs (PDF, PNG, SVG)
- **Python Bindings**: Full Python interface via pybind11 for easy integration

### Directory Structure

```
.
├── include/                    # Header files
│   ├── grid_pipeline.hpp       # Main include header
│   └── grid_pipeline/
│       ├── common.hpp          # Common types (DataBatch, enums)
│       ├── node.hpp            # Node classes (Load, Process, Filter, Export)
│       ├── edge.hpp            # Edge classes for node connections
│       ├── workflow.hpp        # Workflow class (DAG of nodes)
│       ├── executor.hpp        # PipelineExecutor for chunk-by-chunk processing
│       ├── checkpoint.hpp      # Checkpoint manager for fault tolerance
│       └── monitor.hpp         # Monitoring and metrics collection
├── src/                        # Source implementations
├── python/                     # Python bindings
│   ├── bindings.cpp            # pybind11 bindings
│   ├── grid_pipeline/          # Python package
│   ├── tests/                  # Python tests
│   └── examples/               # Python examples
├── examples/                   # C++ example programs
│   ├── basic_workflow.cpp      # Simple workflow example
│   ├── pipeline_parallelism.cpp # Chunk-by-chunk processing demo
│   └── data_processing.cpp     # GRID-style data processing
├── tests/                      # Unit tests
├── third_party/                # Third-party dependencies
│   └── pybind11/               # Python bindings library
├── docs/                       # Documentation
│   └── Python_API.md           # Python API reference
├── CMakeLists.txt              # Build configuration
└── grid_pre_pipline/           # Documentation and legacy code
```

### Quick Start (Python)

```python
import grid_pipeline as gp

# Create a workflow
workflow = gp.Workflow("my-workflow")

# Create and add nodes
source = gp.LoadNode("input", "file", "data/*.dat")
process = gp.ProcessNode("transform", lambda batch: batch)
sink = gp.ExportNode("output", "file", "result.dat")

workflow.add_node(source)
workflow.add_node(process)
workflow.add_node(sink)

# Connect nodes
workflow.connect("input", "transform", gp.EdgeMode.STREAM)
workflow.connect("transform", "output", gp.EdgeMode.STREAM)

# Visualize the workflow (optional)
workflow.visualize("pipeline.pdf")

# Execute with pipeline parallelism
executor = gp.PipelineExecutor(chunk_size=10000, max_in_flight=4)
result = executor.execute(workflow, input_data)

print(f"Processed {result.total_processed} items in {result.duration_seconds}s")
```

### Building

#### Install via pip (Recommended)

```bash
# Clone the repository
git clone https://git.grid.science:30443/grid/grid-pipeline.git --recursive
cd grid-pipeline

# Check dependencies
ls third_party/pybind11/
# It should not be empty

# Install using pip
pip install .

# For development (editable install)
pip install -e .

# Install with visualization support (optional)
pip install '.[visualization]'

# Run the prepipeline
python3 ./examples/dataflow_prepipeline/pipeline.py --input /path/to/200354914_JL1PT02A03_20250303005526_tiange.dat --output /path/to/output/directory/

```

### Documentation

- [Architecture Design](docs/04_New_Architecture_Design.md)
- [UML Class Diagrams](docs/05_UML_Class_Diagrams.md)
- [Python API Reference](docs/Python_API.md)
- [Workflow Visualization Guide](docs/Visualization.md)
