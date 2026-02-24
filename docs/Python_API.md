# GRID Pipeline Python API Documentation

This document provides comprehensive documentation for the Python bindings
of the GRID Pipeline Framework.

## Table of Contents

1. [Installation](#installation)
2. [Quick Start](#quick-start)
3. [Core Concepts](#core-concepts)
4. [API Reference](#api-reference)
   - [Enumerations](#enumerations)
   - [Data Classes](#data-classes)
   - [Node Classes](#node-classes)
   - [Edge Classes](#edge-classes)
   - [Workflow Classes](#workflow-classes)
   - [Executor Classes](#executor-classes)
   - [Checkpoint Classes](#checkpoint-classes)
   - [Monitor Classes](#monitor-classes)
   - [Visualization](#visualization)
5. [Examples](#examples)

## Installation

### Building from Source

```bash
# Clone the repository
git clone https://github.com/yuyangJin/grid_science.git
cd grid_science

# Initialize submodules (pybind11)
git submodule update --init --recursive

# Create build directory
mkdir build && cd build

# Configure with Python bindings enabled
cmake .. -DBUILD_PYTHON=ON

# Build
cmake --build .

# The Python module will be built in python/grid_pipeline/
```

### Using the Module

```python
import sys
sys.path.insert(0, '/path/to/grid_science/python')

import grid_pipeline as gp
```

## Quick Start

```python
import grid_pipeline as gp

# Create a workflow
workflow = gp.Workflow("my-workflow")

# Create nodes
source = gp.LoadNode("input", "file", "data/*.dat")
process = gp.ProcessNode("transform", lambda b: b)
sink = gp.ExportNode("output", "file", "result.dat")

# Add nodes to workflow
workflow.add_node(source)
workflow.add_node(process)
workflow.add_node(sink)

# Connect nodes
workflow.connect("input", "transform", gp.EdgeMode.STREAM)
workflow.connect("transform", "output", gp.EdgeMode.STREAM)

# Validate and compile
if workflow.validate():
    workflow.compile()
    
# Execute with pipeline parallelism
executor = gp.PipelineExecutor(chunk_size=10000, max_in_flight=4)
result = executor.execute(workflow, input_data)

print(f"Processed {result.total_processed} items in {result.duration_seconds}s")
```

## Core Concepts

### Dataflow Programming Model

GRID Pipeline uses a dataflow programming model where:

1. **Nodes** represent processing operations (load, transform, filter, export)
2. **Edges** connect nodes and define data flow
3. **Workflows** combine nodes and edges into a directed acyclic graph (DAG)
4. **Executors** run workflows with different execution strategies

### Data Batches

Data flows through the workflow in `DataBatch` objects, which contain:
- An ID for tracking
- A vector of double-precision floating-point values

### Edge Modes

Different edge modes control how data transfers between nodes:

- **SYNC**: Blocking synchronous transfer
- **ASYNC**: Non-blocking asynchronous transfer
- **BATCH**: Collect N items before transfer
- **STREAM**: Continuous real-time transfer
- **BROADCAST**: Send to all connected nodes

## API Reference

### Enumerations

#### EdgeMode

```python
class EdgeMode:
    SYNC = ...       # Synchronous, blocking transfer
    ASYNC = ...      # Asynchronous, non-blocking transfer
    BATCH = ...      # Collect N items before transfer
    STREAM = ...     # Continuous real-time transfer
    BROADCAST = ...  # Send to all connected nodes
```

#### WorkflowState

```python
class WorkflowState:
    CREATED = ...
    COMPILED = ...
    RUNNING = ...
    PAUSED = ...
    STOPPED = ...
    FAILED = ...
```

#### BackendType

```python
class BackendType:
    CPU = ...
    GPU = ...
    DISTRIBUTED = ...
```

#### MetricType

```python
class MetricType:
    COUNTER = ...    # Incrementing counter
    GAUGE = ...      # Point-in-time value
    HISTOGRAM = ...  # Distribution of values
    TIMER = ...      # Duration measurements
```

#### AlertSeverity

```python
class AlertSeverity:
    INFO = ...
    WARNING = ...
    ERROR = ...
    CRITICAL = ...
```

### Data Classes

#### DataBatch

Container for a chunk of data.

```python
class DataBatch:
    def __init__(self) -> None: ...
    def __init__(self, id: int, data: List[float]) -> None: ...
    
    @property
    def id(self) -> int: ...
    
    @property
    def data(self) -> List[float]: ...
    
    @property
    def size(self) -> int: ...
    
    @property
    def empty(self) -> bool: ...
    
    def set_data(self, data: List[float]) -> None: ...
```

**Example:**

```python
# Create empty batch
batch = gp.DataBatch()

# Create batch with data
batch = gp.DataBatch(42, [1.0, 2.0, 3.0, 4.0, 5.0])
print(f"Batch {batch.id} has {batch.size} elements")
print(f"Data: {list(batch.data)}")
```

#### ValidationResult

Result of workflow validation.

```python
class ValidationResult:
    valid: bool           # Whether validation passed
    message: str          # Validation message
    warnings: List[str]   # List of warnings
    
    def __bool__(self) -> bool: ...  # Returns valid
```

#### WorkflowResult

Result of workflow execution.

```python
class WorkflowResult:
    success: bool           # Whether execution succeeded
    message: str            # Execution message
    total_processed: int    # Total items processed
    duration_seconds: float # Execution duration
    
    def __bool__(self) -> bool: ...  # Returns success
```

### Node Classes

#### Node (Base Class)

Abstract base class for all workflow nodes.

```python
class Node:
    def __init__(self, name: str, parallelism: int = 1, 
                 backend: BackendType = BackendType.CPU) -> None: ...
    
    def process(self, data: DataBatch) -> DataBatch: ...
    def validate_input(self, data: DataBatch) -> bool: ...
    def validate_output(self, data: DataBatch) -> bool: ...
    
    # Lifecycle hooks
    def on_start(self) -> None:
        """Called when the node starts execution."""
        ...
    
    def on_stop(self) -> None:
        """Called when the node stops execution."""
        ...
    
    # Callback registration
    def set_on_start_callback(self, callback: Callable[[str], None]) -> None:
        """Set a callback function to be called when the node starts.
        The callback receives the node name as an argument."""
        ...
    
    def set_on_stop_callback(self, callback: Callable[[str], None]) -> None:
        """Set a callback function to be called when the node stops.
        The callback receives the node name as an argument."""
        ...
    
    @property
    def name(self) -> str: ...
    
    @property
    def parallelism(self) -> int: ...
    
    @property
    def backend(self) -> BackendType: ...
```

**Note:** The `on_start()` and `on_stop()` lifecycle hooks are automatically called
when a workflow runs. The callback registration methods (`set_on_start_callback`, 
`set_on_stop_callback`) are primarily used internally by the timing system, but can
also be used for custom monitoring or instrumentation.

#### LoadNode

Reads/loads data from external sources.

```python
class LoadNode(Node):
    def __init__(self, name: str, source_type: str, 
                 path_pattern: str = "") -> None: ...
    
    def read(self) -> DataBatch: ...
    def open(self) -> None: ...
    def close(self) -> None: ...
    
    @property
    def source_type(self) -> str: ...
    
    @property
    def path_pattern(self) -> str: ...
```

**Example:**

```python
# Create a file loader
loader = gp.LoadNode("input", "file", "data/*.csv")
loader.open()
batch = loader.read()
loader.close()
```

#### ProcessNode

Applies processing/transformation to data.

```python
class ProcessNode(Node):
    def __init__(self, name: str, 
                 process_func: Callable[[DataBatch], DataBatch],
                 batch_size: int = 1000) -> None: ...
    
    def transform(self, data: DataBatch) -> DataBatch: ...
    def set_process_func(self, func: Callable[[DataBatch], DataBatch]) -> None: ...
    
    @property
    def batch_size(self) -> int: ...
```

**Example:**

```python
# Create a processor that doubles values
def double_values(batch: gp.DataBatch) -> gp.DataBatch:
    doubled = [v * 2.0 for v in batch.data]
    return gp.DataBatch(batch.id, doubled)

processor = gp.ProcessNode("doubler", double_values)
```

#### FilterNode

Filters data based on a condition.

```python
class FilterNode(Node):
    def __init__(self, name: str, 
                 filter_func: Callable[[DataBatch], bool]) -> None: ...
    
    def filter(self, data: DataBatch) -> bool: ...
    def set_filter_func(self, func: Callable[[DataBatch], bool]) -> None: ...
```

**Example:**

```python
# Create a filter that keeps positive batches
def is_positive(batch: gp.DataBatch) -> bool:
    return sum(batch.data) > 0

filter_node = gp.FilterNode("positive_filter", is_positive)
```

#### ExportNode

Writes/exports data to external destinations.

```python
class ExportNode(Node):
    def __init__(self, name: str, sink_type: str, 
                 output_path: str = "") -> None: ...
    
    def write(self, data: DataBatch) -> None: ...
    def flush(self) -> None: ...
    def close(self) -> None: ...
    
    @property
    def sink_type(self) -> str: ...
    
    @property
    def output_path(self) -> str: ...
```

### Edge Classes

#### EdgeConfig

Configuration for edge behavior.

```python
class EdgeConfig:
    batch_size: int = 1000
    buffer_max_size: int = 10000
    timeout_ms: int = 30000
    retry_count: int = 3
    backpressure_threshold: float = 0.8
```

#### Edge

Connects two nodes in the workflow.

```python
class Edge:
    def __init__(self, id: str, source: Node, target: Node,
                 mode: EdgeMode = EdgeMode.SYNC,
                 config: EdgeConfig = EdgeConfig()) -> None: ...
    
    def send(self, data: DataBatch) -> None: ...
    def receive(self) -> DataBatch: ...
    def is_ready(self) -> bool: ...
    def get_buffer_size(self) -> int: ...
    
    @property
    def id(self) -> str: ...
    
    @property
    def source_node(self) -> Node: ...
    
    @property
    def target_node(self) -> Node: ...
    
    @property
    def mode(self) -> EdgeMode: ...
```

### Workflow Classes

#### WorkflowConfig

Configuration for workflow behavior.

```python
class WorkflowConfig:
    execution_mode: str = "parallel"  # "sequential" or "parallel"
    optimization_level: int = 1
    checkpoint_enabled: bool = False
    checkpoint_dir: str = "/tmp/workflow_checkpoint"
    metrics_enabled: bool = True
    chunk_config: ChunkConfig
```

#### ChunkConfig

Configuration for chunk-based processing.

```python
class ChunkConfig:
    chunk_size: int = 50000
    max_in_flight: int = 4
    backpressure_threshold: float = 0.8
    adaptive: bool = True
    
    def validate(self) -> bool: ...
```

#### Workflow

Main class that manages the dataflow graph.

```python
class Workflow:
    def __init__(self, name: str, 
                 config: WorkflowConfig = WorkflowConfig()) -> None: ...
    
    # Node management
    def add_node(self, node: Node) -> None: ...
    def get_node(self, name: str) -> Node: ...
    
    @property
    def nodes(self) -> Dict[str, Node]: ...
    
    # Edge management
    def connect(self, source_name: str, target_name: str,
                mode: EdgeMode = EdgeMode.SYNC,
                config: EdgeConfig = EdgeConfig()) -> Edge: ...
    
    @property
    def edges(self) -> List[Edge]: ...
    
    # Lifecycle
    def validate(self) -> ValidationResult: ...
    def compile(self, optimization_level: int = 1) -> ExecutionPlan: ...
    def run(self) -> WorkflowResult: ...
    def stop(self) -> None: ...
    def pause(self) -> None: ...
    def resume(self) -> None: ...
    
    # Configuration
    def configure(self, config: WorkflowConfig) -> None: ...
    def set_chunk_config(self, config: ChunkConfig) -> None: ...
    
    # Timing
    def enable_timing(self, enable: bool = True) -> None:
        """Enable or disable node-level timing (enabled by default)."""
        ...
    
    def get_timing_monitor(self) -> TimingMonitor:
        """Get the timing monitor for accessing timing data."""
        ...
    
    @property
    def name(self) -> str: ...
    
    @property
    def state(self) -> WorkflowState: ...
```

**Note on Timing:** By default, workflows automatically track and report the execution
time of each node. After calling `run()`, a timing report is printed to stdout showing
how long each node took to execute. You can disable this feature with 
`workflow.enable_timing(False)` or access the timing data programmatically via 
`workflow.get_timing_monitor()`.

### Executor Classes

#### PipelineExecutor

Executes workflows with chunk-by-chunk pipeline parallelism.

```python
class PipelineExecutor:
    def __init__(self, chunk_size: int = 10000, 
                 max_in_flight: int = 4) -> None: ...
    
    def execute(self, workflow: Workflow, 
                input_data: List[float]) -> WorkflowResult: ...
    def stop(self) -> None: ...
    def is_running(self) -> bool: ...
    
    def set_chunk_size(self, size: int) -> None: ...
    def set_max_in_flight(self, max: int) -> None: ...
    def create_chunks(self, data: List[float]) -> List[DataBatch]: ...
    
    @property
    def name(self) -> str: ...
    
    @property
    def chunk_size(self) -> int: ...
    
    @property
    def max_in_flight(self) -> int: ...
```

**Example:**

```python
# Create executor
executor = gp.PipelineExecutor(chunk_size=10000, max_in_flight=4)

# Execute workflow
input_data = [1.0, 2.0, 3.0] * 100000
result = executor.execute(workflow, input_data)

print(f"Processed {result.total_processed} items")
print(f"Throughput: {result.total_processed / result.duration_seconds:.0f} items/s")
```

#### ProducerConsumerExecutor

Executes workflows using producer-consumer pattern with backpressure.

```python
class ProducerConsumerExecutor:
    def __init__(self, buffer_size: int = 1000, 
                 num_consumers: int = 4) -> None: ...
    
    def execute(self, workflow: Workflow, 
                input_data: List[float]) -> WorkflowResult: ...
    def stop(self) -> None: ...
    
    @property
    def buffer_size(self) -> int: ...
    
    @property
    def num_consumers(self) -> int: ...
```

#### StepByStepExecutor

Executes workflows sequentially, stage by stage.

```python
class StepByStepExecutor:
    def __init__(self) -> None: ...
    
    def execute(self, workflow: Workflow, 
                input_data: List[float]) -> WorkflowResult: ...
    def stop(self) -> None: ...
```

### Checkpoint Classes

#### CheckpointConfig

Configuration for checkpointing.

```python
class CheckpointConfig:
    checkpoint_dir: str = "./checkpoints"
    interval_ms: int = 60000  # 1 minute
    max_checkpoints: int = 5
    enabled: bool = True
    compress_data: bool = False
    
    # Fluent interface
    def set_checkpoint_dir(self, dir: str) -> CheckpointConfig: ...
    def set_interval(self, ms: int) -> CheckpointConfig: ...
    def set_max_checkpoints(self, max: int) -> CheckpointConfig: ...
    def set_enabled(self, enable: bool) -> CheckpointConfig: ...
```

#### Checkpoint

Represents a saved checkpoint.

```python
class Checkpoint:
    id: str
    timestamp: datetime
    workflow_state: WorkflowState
    node_states: Dict[str, str]
    processed_counts: Dict[str, int]
    metadata: str
    
    def get_timestamp_str(self) -> str: ...
```

#### CheckpointManager

Manages workflow checkpointing for fault tolerance.

```python
class CheckpointManager:
    def __init__(self, config: CheckpointConfig = CheckpointConfig()) -> None: ...
    
    def create_checkpoint(self, workflow: Workflow) -> Checkpoint: ...
    def save_checkpoint(self, checkpoint: Checkpoint, filepath: str) -> bool: ...
    def load_checkpoint(self, filepath: str) -> Checkpoint: ...
    def restore_from_checkpoint(self, workflow: Workflow, 
                                 checkpoint: Checkpoint) -> bool: ...
    
    def get_latest_checkpoint(self) -> Checkpoint: ...
    def get_checkpoints(self) -> List[Checkpoint]: ...
    def should_checkpoint(self) -> bool: ...
    def get_checkpoint_count(self) -> int: ...
    
    def on_checkpoint_created(self, callback: Callable[[Checkpoint], None]) -> None: ...
    def on_checkpoint_restored(self, callback: Callable[[Checkpoint], None]) -> None: ...
    def clear_checkpoints(self) -> None: ...
```

### Monitor Classes

#### Metric

A single metric value.

```python
class Metric:
    name: str
    type: MetricType
    value: float
    timestamp: datetime
    labels: Dict[str, str]
```

#### Alert

An alert triggered by monitoring conditions.

```python
class Alert:
    name: str
    message: str
    severity: AlertSeverity
    timestamp: datetime
    acknowledged: bool
```

#### AlertThreshold

Configuration for alert thresholds.

```python
class AlertThreshold:
    metric_name: str
    warning_threshold: float
    error_threshold: float
    critical_threshold: float
    
    def __init__(self, metric_name: str, warning: float, 
                 error: float, critical: float) -> None: ...
```

#### WorkflowStats

Workflow execution statistics.

```python
class WorkflowStats:
    total_items_processed: int
    total_errors: int
    avg_latency_ms: float
    max_latency_ms: float
    min_latency_ms: float
    throughput_per_sec: float
    start_time: datetime
    last_update_time: datetime
```

#### Monitor

Monitors workflow execution and collects metrics.

```python
class Monitor:
    def __init__(self) -> None: ...
    
    def start(self) -> None: ...
    def stop(self) -> None: ...
    def is_running(self) -> bool: ...
    
    # Metrics
    def record_metric(self, name: str, value: float, 
                     type: MetricType = MetricType.GAUGE) -> None: ...
    def increment_counter(self, name: str, delta: int = 1) -> None: ...
    def record_item_processed(self) -> None: ...
    def record_error(self, error_type: str = "unknown") -> None: ...
    def record_latency(self, latency_ms: float) -> None: ...
    def get_metric(self, name: str) -> float: ...
    def get_all_metrics(self) -> Dict[str, Metric]: ...
    
    # Alerts
    def set_threshold(self, threshold: AlertThreshold) -> None: ...
    def trigger_alert(self, name: str, message: str, 
                     severity: AlertSeverity = AlertSeverity.WARNING) -> None: ...
    def get_alerts(self) -> List[Alert]: ...
    def get_active_alerts(self) -> List[Alert]: ...
    def acknowledge_alert(self, index: int) -> None: ...
    
    # Statistics
    def get_stats(self) -> WorkflowStats: ...
    def get_total_processed(self) -> int: ...
    def get_total_errors(self) -> int: ...
    
    # Callbacks
    def on_start(self, callback: Callable[[], None]) -> None: ...
    def on_stop(self, callback: Callable[[], None]) -> None: ...
    def on_metric_recorded(self, callback: Callable[[Metric], None]) -> None: ...
    def on_alert(self, callback: Callable[[Alert], None]) -> None: ...
    
    def reset(self) -> None: ...
```

#### TimingMonitor

Monitors and reports node-level execution timing. This class tracks the execution time
of each node in a workflow and provides a timing report.

```python
class TimingMonitor:
    def __init__(self) -> None: ...
    
    # Recording timing data
    def record_node_start(self, node_name: str) -> None:
        """Record the start time of a node."""
        ...
    
    def record_node_stop(self, node_name: str) -> None:
        """Record the stop time of a node and calculate its duration."""
        ...
    
    # Accessing timing data
    def get_node_duration(self, node_name: str) -> float:
        """Get the execution duration of a specific node in seconds."""
        ...
    
    def get_all_durations(self) -> Dict[str, float]:
        """Get a dictionary mapping node names to their execution durations."""
        ...
    
    # Reporting
    def print_report(self) -> None:
        """Print a formatted timing report to stdout."""
        ...
    
    # Configuration
    def set_enabled(self, enabled: bool) -> None:
        """Enable or disable timing collection."""
        ...
    
    def is_enabled(self) -> bool:
        """Check if timing collection is enabled."""
        ...
    
    def reset(self) -> None:
        """Reset all timing data."""
        ...
```

**Example Usage:**

```python
import grid_pipeline as gp

# Create a workflow (timing is enabled by default)
workflow = gp.Workflow("my-workflow")

# Add nodes
workflow.add_node(gp.LoadNode("source", "file"))
workflow.add_node(gp.ProcessNode("process", lambda b: b))
workflow.add_node(gp.ExportNode("sink", "file"))

# Connect nodes
workflow.connect("source", "process")
workflow.connect("process", "sink")

# Run workflow - timing report will be printed automatically
result = workflow.run()

# Access timing data programmatically
timing_monitor = workflow.get_timing_monitor()
all_durations = timing_monitor.get_all_durations()
for node_name, duration in all_durations.items():
    print(f"{node_name}: {duration:.6f} seconds")

# Disable timing if not needed
workflow.enable_timing(False)
```

**Output Example:**

```
=== Node Timing Report ===
Node Name                        Duration (s)
---------------------------------------------
source                               0.000123
process                              0.000456
sink                                 0.000789
---------------------------------------------
Total                                0.001368
```

### Visualization

The visualization module provides functions to generate visual representations of workflow dataflow graphs.

#### Installation

To use visualization features, install the optional graphviz dependency:

```bash
pip install 'grid_pipeline[visualization]'
# or
pip install graphviz
```

You also need to have the Graphviz system package installed:

```bash
# Ubuntu/Debian
sudo apt-get install graphviz

# macOS
brew install graphviz

# Windows
# Download from https://graphviz.org/download/
```

#### Functions

##### `visualize_workflow(workflow, output_path, format=None, graph_attrs=None, view=False)`

Generate a visual representation of a workflow and save it to a file.

**Parameters:**
- `workflow` (Workflow): The workflow to visualize
- `output_path` (str): Path where the visualization file should be saved
- `format` (str, optional): Output format ('pdf', 'png', 'svg', etc.). If None, inferred from file extension
- `graph_attrs` (dict, optional): Custom Graphviz attributes (e.g., `{'rankdir': 'TB', 'dpi': '300'}`)
- `view` (bool): If True, automatically open the generated file (default: False)

**Returns:** Path to the generated visualization file

**Raises:** `VisualizationError` if graphviz is not installed or visualization fails

**Example:**
```python
import grid_pipeline as gp

workflow = gp.Workflow("my-pipeline")
# ... add nodes and edges ...

# Generate PDF
gp.visualize_workflow(workflow, "pipeline.pdf")

# Generate PNG with custom attributes
gp.visualize_workflow(
    workflow, 
    "pipeline.png",
    graph_attrs={'rankdir': 'TB', 'dpi': '150'}
)
```

##### `save_dot(workflow, output_path)`

Save the workflow as a DOT file (Graphviz format).

**Parameters:**
- `workflow` (Workflow): The workflow to save
- `output_path` (str): Path where the DOT file should be saved

**Returns:** Path to the generated DOT file

**Example:**
```python
gp.save_dot(workflow, "pipeline.dot")
```

##### `workflow_to_dot(workflow, graph_attrs=None)`

Convert a workflow to DOT graph description format.

**Parameters:**
- `workflow` (Workflow): The workflow to convert
- `graph_attrs` (dict, optional): Custom graph attributes

**Returns:** DOT format string

**Example:**
```python
dot_string = gp.workflow_to_dot(workflow)
print(dot_string)
```

#### Workflow Methods

The visualization functions are also available as methods on the `Workflow` class:

```python
class Workflow:
    def visualize(self, output_path: str, format=None, 
                  graph_attrs=None, view: bool = False) -> str:
        """Generate visualization of this workflow."""
        ...
    
    def save_dot(self, output_path: str) -> str:
        """Save this workflow as a DOT file."""
        ...
    
    def to_dot(self, graph_attrs=None) -> str:
        """Convert this workflow to DOT format string."""
        ...
```

**Example:**
```python
# Create and build workflow
workflow = gp.Workflow("data-pipeline")
# ... add nodes and edges ...

# Visualize using workflow methods
workflow.visualize("pipeline.pdf")
workflow.visualize("pipeline.png", format="png")
workflow.save_dot("pipeline.dot")
```

#### Visualization Features

The generated visualizations include:

- **Colored nodes by type:**
  - LoadNode: Light blue
  - ProcessNode: Light green
  - FilterNode: Light yellow
  - ExportNode: Light coral

- **Different shapes by node type:**
  - LoadNode/ExportNode: Box
  - ProcessNode: Ellipse
  - FilterNode: Diamond

- **Edge styling by mode:**
  - SYNC: Solid line
  - ASYNC: Dashed line
  - BATCH: Bold line
  - STREAM: Dotted line
  - BROADCAST: Solid line with special arrowhead

- **Labels:** Node names, types, and edge modes

#### Exception: VisualizationError

Raised when visualization fails:

```python
try:
    workflow.visualize("output.pdf")
except gp.VisualizationError as e:
    print(f"Visualization failed: {e}")
```

## Examples

See the `python/examples/` directory for complete examples:

- `basic_workflow.py` - Simple workflow creation and execution
- `pipeline_parallelism.py` - Using PipelineExecutor for parallel processing
- `monitoring_checkpointing.py` - Monitoring and checkpointing workflows
- `workflow_visualization.py` - Visualizing workflow dataflow graphs

## Error Handling

The module raises `WorkflowException` for workflow-related errors:

```python
try:
    workflow.run()
except gp.WorkflowException as e:
    print(f"Workflow error: {e}")
```

## Thread Safety

- The C++ backend uses proper thread synchronization
- Python GIL is released during long-running operations
- Callbacks are executed with the GIL held

## Performance Tips

1. **Use appropriate chunk sizes**: Larger chunks reduce overhead but increase memory usage
2. **Match max_in_flight to CPU cores**: Set to number of CPU cores for best parallelism
3. **Use STREAM mode for continuous data**: Minimizes latency for real-time processing
4. **Enable adaptive chunking**: Let the system optimize chunk sizes automatically
