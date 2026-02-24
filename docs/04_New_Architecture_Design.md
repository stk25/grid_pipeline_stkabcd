# GRID Pre-Pipeline: New Architecture Design

## Document Overview

This document presents a comprehensive architectural redesign for the GRID Pre-Pipeline framework. The new architecture introduces a **dataflow-based programming model** that provides scientists with an intuitive interface while enabling high-performance parallel processing on the backend.

---

## 1. Architecture Goals and Design Principles

### 1.1 Design Goals

1. **User-Friendliness**: Provide a programming model that aligns with scientific thinking patterns
2. **Extensibility**: Support easy addition of new processing nodes and data types
3. **Scalability**: Enable horizontal scaling across multiple computing resources
4. **Performance**: Maximize throughput through parallel processing and efficient I/O
5. **Maintainability**: Clean separation of concerns between user interface and execution engine

### 1.2 Design Principles

- **Dataflow Paradigm**: Data moves through a directed graph of processing nodes
- **Separation of Concerns**: User-facing API is decoupled from execution backend
- **Configuration over Code**: Pipeline structure defined declaratively
- **Lazy Evaluation**: Operations are defined first, executed optimally later
- **Fault Tolerance**: Graceful handling of failures with checkpointing and retry

---

## 2. High-Level Architecture

### 2.1 Two-Layer Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         USER-END SIDE                                        │
│                   (Dataflow Programming Model)                               │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   ┌──────────────┐     ┌──────────────┐     ┌──────────────┐                │
│   │   LoadNode   │────▶│ ProcessNode  │────▶│  ExportNode  │                │
│   │ (Data Load)  │     │ (Processing) │     │  (Export)    │                │
│   └──────────────┘     └──────────────┘     └──────────────┘                │
│          │                                        │                          │
│          │              ┌──────────────┐          │                          │
│          └─────────────▶│  FilterNode  │─────────▶│                          │
│                         │ (Filter/Agg) │                                     │
│                         └──────────────┘                                     │
│                                                                              │
│   Workflow Definition API:                                                   │
│   - Create nodes (LoadNode, ProcessNode, FilterNode, ExportNode)             │
│   - Connect nodes via edges (SYNC/ASYNC/BATCH/STREAM/BROADCAST)              │
│   - Configure parallelism and scheduling                                     │
│                                                                              │
├─────────────────────────────────────────────────────────────────────────────┤
│                        MIDDLEWARE LAYER                                      │
│                   (Workflow Orchestrator)                                    │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐    │
│   │   Workflow   │  │   Scheduler  │  │  Checkpoint  │  │   Monitor    │    │
│   │   Compiler   │  │   (DAG)      │  │   Manager    │  │   (Metrics)  │    │
│   └──────────────┘  └──────────────┘  └──────────────┘  └──────────────┘    │
│                                                                              │
├─────────────────────────────────────────────────────────────────────────────┤
│                         BACKEND SIDE                                         │
│                   (Parallel Execution Engine)                                │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   ┌──────────────────────────────────────────────────────────────────┐      │
│   │                    Executor Hierarchy                             │      │
│   │  ┌────────────────────────────────────────────────────────────┐  │      │
│   │  │                  Executor (Abstract Base)                   │  │      │
│   │  └────────────────────────────────────────────────────────────┘  │      │
│   │         ▲                    ▲                    ▲               │      │
│   │         │                    │                    │               │      │
│   │  ┌──────┴─────┐    ┌────────┴────────┐    ┌─────┴──────┐        │      │
│   │  │  Pipeline  │    │ProducerConsumer │    │ StepByStep │        │      │
│   │  │  Executor  │    │    Executor     │    │  Executor  │        │      │
│   │  │ (chunked)  │    │ (backpressure)  │    │(sequential)│        │      │
│   │  └────────────┘    └─────────────────┘    └────────────┘        │      │
│   └──────────────────────────────────────────────────────────────────┘      │
│                                                                              │
│   ┌──────────────────────────────────────────────────────────────────┐      │
│   │                    Worker Pools                                   │      │
│   │  ┌────────────┐  ┌────────────┐  ┌────────────┐  ┌────────────┐  │      │
│   │  │   CPU      │  │   GPU      │  │ Distributed│  │   Stream   │  │      │
│   │  │  Workers   │  │  Workers   │  │  Workers   │  │  Processor │  │      │
│   │  └────────────┘  └────────────┘  └────────────┘  └────────────┘  │      │
│   └──────────────────────────────────────────────────────────────────┘      │
│                                                                              │
│   ┌──────────────────────────────────────────────────────────────────┐      │
│   │                    Data Storage Layer                             │      │
│   │  ┌────────────┐  ┌────────────┐  ┌────────────┐  ┌────────────┐  │      │
│   │  │ Time-Series│  │   File     │  │   Memory   │  │   Cache    │  │      │
│   │  │  Database  │  │   Storage  │  │   Store    │  │   Layer    │  │      │
│   │  │ (InfluxDB) │  │   (FITS)   │  │  (Arrow)   │  │  (Redis)   │  │      │
│   │  └────────────┘  └────────────┘  └────────────┘  └────────────┘  │      │
│   └──────────────────────────────────────────────────────────────────┘      │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. User-End Side: Dataflow Programming Model

### 3.1 Core Concepts

#### 3.1.1 Node (Processing Unit)

A **Node** represents a processing unit in the pipeline. Each node:
- Receives input data from upstream edges
- Processes the data using a defined operation
- Produces output data for downstream edges

**Node Types:**

| Type | Description | Example |
|------|-------------|---------|
| `LoadNode` | Data ingestion point (no inputs) | File reader, database query |
| `ProcessNode` | Data transformation (1+ inputs, 1+ outputs) | Packet parser, energy calibrator |
| `ExportNode` | Data output point (no outputs) | File writer, database writer |
| `FilterNode` | Conditional data filtering | Quality filter, time range filter |
| `AggregateNode` | Data aggregation | Statistics, histogramming |
| `BranchNode` | Conditional branching | Route by detector type |
| `MergeNode` | Combine multiple streams | Merge channels |

#### 3.1.2 Edge (Data Connection)

An **Edge** represents the connection between two nodes, defining:
- **Source Node**: Where data comes from
- **Target Node**: Where data goes to
- **Transfer Mode**: How data is transferred

**Edge Modes:**

| Mode | Description | Use Case |
|------|-------------|----------|
| `SYNC` | Blocking, sequential processing | When order matters |
| `ASYNC` | Non-blocking, concurrent processing | Independent operations |
| `BATCH` | Collect N items before forwarding | Vectorized processing |
| `STREAM` | Real-time continuous flow | Live data processing |
| `BROADCAST` | Send to all connected nodes | Fan-out operations |

#### 3.1.3 Workflow (Graph Container)

A **Workflow** is the container for the entire dataflow graph:
- Holds all nodes and edges
- Provides validation and optimization
- Compiles into an ExecutionPlan
- Executed by one of the Executor implementations

### 3.2 User API Design

```python
# Example: Defining a GRID data processing pipeline

from grid_pipeline import Workflow, LoadNode, ProcessNode, ExportNode, Edge

# Create workflow
workflow = Workflow(name="GRID-11B-Processing")

# Define nodes
raw_reader = LoadNode(
    name="raw_data_reader",
    operation=read_raw_files,
    config={"path_pattern": "/data/GRID/11B/*.dat"}
)

packet_extractor = ProcessNode(
    name="packet_extractor",
    operation=extract_packets,
    parallelism=4,  # Process 4 files concurrently
    config={"detector_type": "GRID-11B"}
)

data_unpacker = ProcessNode(
    name="data_unpacker",
    operation=unpack_data,
    parallelism=8,
    config={"validate_checksum": True}
)

event_reconstructor = ProcessNode(
    name="event_reconstructor",
    operation=reconstruct_events,
    parallelism=16,  # Highly parallel
    backend="gpu",   # Use GPU acceleration
    config={"calibration_file": "ec_coef.json"}
)

quality_filter = FilterNode(
    name="quality_filter",
    condition=lambda event: event.energy > 10 and event.energy < 2000,
    config={"drop_invalid": True}
)

fits_writer = ExportNode(
    name="fits_writer",
    operation=write_fits,
    config={"output_path": "/output/", "format": "EVT"}
)

tsdb_writer = ExportNode(
    name="tsdb_writer",
    operation=write_tsdb,
    config={"database": "influxdb", "measurement": "grid_events"}
)

# Add nodes to workflow
workflow.add_nodes([
    raw_reader, 
    packet_extractor, 
    data_unpacker,
    event_reconstructor, 
    quality_filter,
    fits_writer, 
    tsdb_writer
])

# Connect nodes with edges
workflow.connect(raw_reader, packet_extractor, mode="ASYNC")
workflow.connect(packet_extractor, data_unpacker, mode="BATCH", batch_size=100)
workflow.connect(data_unpacker, event_reconstructor, mode="STREAM")
workflow.connect(event_reconstructor, quality_filter, mode="SYNC")
pipeline.connect(quality_filter, fits_writer, mode="BATCH", batch_size=10000)
pipeline.connect(quality_filter, tsdb_writer, mode="STREAM")  # Fan-out to TSDB

# Validate and compile
pipeline.validate()
pipeline.compile(optimization_level=2)

# Execute
result = pipeline.run()
print(f"Processed {result.total_events} events in {result.duration}s")
```

### 3.3 Visual Pipeline Builder (Future)

For non-programmers, a visual drag-and-drop interface:

```
┌─────────────────────────────────────────────────────────────────────┐
│  GRID Pipeline Builder                                       [Run] │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│   ┌─────────────┐                                                   │
│   │ Components  │     Canvas                                        │
│   ├─────────────┤     ┌─────────────────────────────────────────┐   │
│   │ ○ Source    │     │                                         │   │
│   │   ├ File    │     │  [Raw Data]──────▶[Extractor]           │   │
│   │   ├ TSDB    │     │                        │                │   │
│   │   └ Stream  │     │                        ▼                │   │
│   │             │     │              [Unpacker]──▶[Calibrator]  │   │
│   │ ○ Transform │     │                              │          │   │
│   │   ├ Extract │     │                              ▼          │   │
│   │   ├ Unpack  │     │              [Filter]──▶[FITS Writer]   │   │
│   │   ├ Calibr. │     │                  │                      │   │
│   │   └ Filter  │     │                  └──▶[TSDB Writer]      │   │
│   │             │     │                                         │   │
│   │ ○ Sink      │     └─────────────────────────────────────────┘   │
│   │   ├ File    │                                                   │
│   │   └ TSDB    │     Properties                                    │
│   └─────────────┘     ┌─────────────────────────────────────────┐   │
│                       │ Selected: [Calibrator]                  │   │
│                       │ Parallelism: [16    ▼]                  │   │
│                       │ Backend:     [GPU   ▼]                  │   │
│                       │ Config:      [Edit...]                  │   │
│                       └─────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 4. Backend Side: Parallel Execution Engine

### 4.1 Execution Engine Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         Execution Engine                                     │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   ┌──────────────────────────────────────────────────────────────────┐      │
│   │                      Task Scheduler                               │      │
│   │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐               │      │
│   │  │   DAG       │  │  Priority   │  │  Resource   │               │      │
│   │  │  Analyzer   │  │   Queue     │  │  Allocator  │               │      │
│   │  └─────────────┘  └─────────────┘  └─────────────┘               │      │
│   └──────────────────────────────────────────────────────────────────┘      │
│                              │                                               │
│              ┌───────────────┼───────────────┐                              │
│              ▼               ▼               ▼                              │
│   ┌────────────────┐ ┌────────────────┐ ┌────────────────┐                  │
│   │   CPU Worker   │ │   GPU Worker   │ │ Distributed    │                  │
│   │     Pool       │ │     Pool       │ │   Worker Pool  │                  │
│   ├────────────────┤ ├────────────────┤ ├────────────────┤                  │
│   │ • Process Pool │ │ • CUDA Kernels │ │ • Ray/Dask     │                  │
│   │ • Thread Pool  │ │ • CuPy Arrays  │ │ • MPI Workers  │                  │
│   │ • Vectorized   │ │ • cuDF DataFr. │ │ • Spark Tasks  │                  │
│   │   NumPy Ops    │ │ • RAPIDS       │ │                │                  │
│   └────────────────┘ └────────────────┘ └────────────────┘                  │
│                                                                              │
│   ┌──────────────────────────────────────────────────────────────────┐      │
│   │                    Memory Manager                                 │      │
│   │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐               │      │
│   │  │   Shared    │  │   Memory    │  │   Zero-Copy │               │      │
│   │  │   Memory    │  │   Pool      │  │   Transfer  │               │      │
│   │  └─────────────┘  └─────────────┘  └─────────────┘               │      │
│   └──────────────────────────────────────────────────────────────────┘      │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 4.2 Worker Types

#### 4.2.1 CPU Workers

**Use Cases:** General processing, I/O-bound tasks, complex logic

```python
class CPUWorkerPool:
    """
    Manages a pool of CPU worker processes/threads.
    
    Features:
    - Process-based parallelism for CPU-bound tasks
    - Thread-based parallelism for I/O-bound tasks
    - Vectorized NumPy operations for batch processing
    - Automatic work distribution and load balancing
    """
    
    def __init__(self, num_workers=None, mode="process"):
        self.num_workers = num_workers or os.cpu_count()
        self.mode = mode  # "process" or "thread"
        
    def submit(self, func, data_batch):
        """Submit a batch of data for parallel processing."""
        pass
        
    def map(self, func, iterable, chunksize=None):
        """Apply function to iterable in parallel."""
        pass
```

#### 4.2.2 GPU Workers

**Use Cases:** Vectorized numerical computations, energy calibration, large array operations

```python
class GPUWorkerPool:
    """
    Manages GPU-accelerated computation using CUDA.
    
    Features:
    - CuPy for NumPy-compatible GPU arrays
    - RAPIDS cuDF for DataFrame operations
    - Custom CUDA kernels for specialized operations
    - Multi-GPU support with load balancing
    """
    
    def __init__(self, device_ids=None):
        self.devices = device_ids or list(range(torch.cuda.device_count()))
        
    def submit_kernel(self, kernel_func, data, grid_size, block_size):
        """Execute a custom CUDA kernel."""
        pass
        
    def vectorized_op(self, func, gpu_array):
        """Execute vectorized operation on GPU array."""
        pass
```

#### 4.2.3 Distributed Workers

**Use Cases:** Large-scale processing, cluster computing, fault tolerance

```python
class DistributedWorkerPool:
    """
    Manages distributed computation across multiple machines.
    
    Supported Backends:
    - Ray: Easy distributed Python
    - Dask: Parallel computing with task graphs
    - Apache Spark: Large-scale data processing
    - MPI: High-performance computing clusters
    """
    
    def __init__(self, backend="ray", cluster_config=None):
        self.backend = backend
        self.cluster = self._initialize_cluster(cluster_config)
        
    def scatter(self, data):
        """Distribute data across cluster nodes."""
        pass
        
    def gather(self, distributed_data):
        """Collect results from cluster nodes."""
        pass
```

### 4.3 Pipeline Parallelism (Chunk-by-Chunk Processing)

When dealing with large input data, the backend employs **pipeline parallelism** to process data chunk-by-chunk, enabling overlapped execution across multiple pipeline stages.

#### 4.3.1 Pipeline Parallelism Concept

```
┌─────────────────────────────────────────────────────────────────────────────────────┐
│                         PIPELINE PARALLELISM                                         │
│                    (Chunk-by-Chunk Processing)                                       │
├─────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                      │
│   Large Input Data                                                                   │
│   ┌─────────────────────────────────────────────────────────────────────────┐       │
│   │  Chunk 1  │  Chunk 2  │  Chunk 3  │  Chunk 4  │  Chunk 5  │    ...     │       │
│   └─────────────────────────────────────────────────────────────────────────┘       │
│        │            │            │            │            │                         │
│        ▼            ▼            ▼            ▼            ▼                         │
│                                                                                      │
│   Time ──────────────────────────────────────────────────────────────────────▶      │
│                                                                                      │
│   t=0   ┌──────────┐                                                                │
│         │ Extract  │                                                                │
│         │ Chunk 1  │                                                                │
│         └──────────┘                                                                │
│   t=1   ┌──────────┐  ┌──────────┐                                                  │
│         │ Unpack   │  │ Extract  │                                                  │
│         │ Chunk 1  │  │ Chunk 2  │                                                  │
│         └──────────┘  └──────────┘                                                  │
│   t=2   ┌──────────┐  ┌──────────┐  ┌──────────┐                                    │
│         │Calibrate │  │ Unpack   │  │ Extract  │                                    │
│         │ Chunk 1  │  │ Chunk 2  │  │ Chunk 3  │                                    │
│         └──────────┘  └──────────┘  └──────────┘                                    │
│   t=3   ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐                      │
│         │  Write   │  │Calibrate │  │ Unpack   │  │ Extract  │                      │
│         │ Chunk 1  │  │ Chunk 2  │  │ Chunk 3  │  │ Chunk 4  │                      │
│         └──────────┘  └──────────┘  └──────────┘  └──────────┘                      │
│                                                                                      │
│   ▲ All stages process different chunks simultaneously!                             │
│                                                                                      │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

#### 4.3.2 Benefits of Pipeline Parallelism

| Benefit | Description |
|---------|-------------|
| **Memory Efficiency** | Only load one chunk per stage, reducing peak memory usage |
| **Overlapped Execution** | Multiple stages execute concurrently on different chunks |
| **Continuous Output** | Results are produced incrementally without waiting for all data |
| **Better Resource Utilization** | CPU, GPU, and I/O operations overlap in time |

#### 4.3.3 Pipeline Parallelism Implementation

```python
class PipelineExecutor:
    """
    Executes pipeline stages using chunk-by-chunk processing.
    
    Features:
    - Automatic data chunking based on memory constraints
    - Overlapped execution of pipeline stages
    - Backpressure handling when downstream is slower
    - Adaptive chunk sizing for optimal throughput
    """
    
    def __init__(self, chunk_size=10000, max_in_flight=4):
        self.chunk_size = chunk_size
        self.max_in_flight = max_in_flight
        self.stage_queues = {}  # Inter-stage buffers
        
    def execute_pipeline(self, pipeline, input_data):
        """
        Execute pipeline with chunk-by-chunk processing.
        
        Args:
            pipeline: Compiled pipeline DAG
            input_data: Large input dataset (file path or iterator)
        """
        # Initialize queues for each stage
        for stage in pipeline.stages:
            self.stage_queues[stage] = Queue(maxsize=self.max_in_flight)
        
        # Create chunk iterator
        chunks = self._create_chunks(input_data, self.chunk_size)
        
        # Start pipeline stages as concurrent workers
        with ThreadPoolExecutor(max_workers=len(pipeline.stages)) as executor:
            futures = []
            for stage in pipeline.stages:
                future = executor.submit(self._run_stage, stage)
                futures.append(future)
            
            # Feed chunks into first stage
            for chunk_id, chunk in enumerate(chunks):
                self.stage_queues[pipeline.stages[0]].put((chunk_id, chunk))
            
            # Signal end of input
            self.stage_queues[pipeline.stages[0]].put(None)
            
            # Wait for completion
            for future in futures:
                future.result()
    
    def _run_stage(self, stage):
        """Process chunks for a single stage."""
        input_queue = self.stage_queues[stage]
        output_queue = self.stage_queues.get(stage.next_stage)
        
        while True:
            item = input_queue.get()
            if item is None:
                if output_queue:
                    output_queue.put(None)
                break
            
            chunk_id, chunk = item
            result = stage.process(chunk)
            
            if output_queue:
                output_queue.put((chunk_id, result))
            else:
                # Final stage - emit results
                self._emit_results(chunk_id, result)
```

#### 4.3.4 Chunk Configuration

```python
# Configure chunking for optimal performance
pipeline.configure(
    chunking=ChunkConfig(
        chunk_size=50000,           # Events per chunk
        max_in_flight=8,            # Max concurrent chunks
        backpressure_threshold=0.8, # Buffer fullness threshold
        adaptive=True,              # Auto-tune chunk size
    )
)
```

#### 4.3.5 Data Flow with Pipeline Parallelism

```
┌──────────────────────────────────────────────────────────────────────────────────────┐
│                     DATA FLOW WITH PIPELINE PARALLELISM                               │
├──────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                       │
│   ┌─────────────────┐                                                                │
│   │  Large Input    │                                                                │
│   │  File (500MB)   │                                                                │
│   └────────┬────────┘                                                                │
│            │                                                                          │
│            ▼                                                                          │
│   ┌─────────────────┐      ┌───────┐   ┌───────┐   ┌───────┐   ┌───────┐            │
│   │  Chunk Splitter │─────▶│Chunk 1│   │Chunk 2│   │Chunk 3│   │Chunk N│            │
│   │  (50K events)   │      └───┬───┘   └───┬───┘   └───┬───┘   └───┬───┘            │
│   └─────────────────┘          │           │           │           │                 │
│                                ▼           ▼           ▼           ▼                 │
│   ┌─────────────────┐      ┌───────────────────────────────────────────┐            │
│   │  Stage 1        │      │            Inter-Stage Queue              │            │
│   │  (Extraction)   │◀────▶│  [Chunk1] [Chunk2] [Chunk3] ...          │            │
│   └─────────────────┘      └───────────────────────────────────────────┘            │
│          │                                                                           │
│          ▼                 ┌───────────────────────────────────────────┐            │
│   ┌─────────────────┐      │            Inter-Stage Queue              │            │
│   │  Stage 2        │◀────▶│  [Proc1] [Proc2] [Proc3] ...             │            │
│   │  (Unpacking)    │      └───────────────────────────────────────────┘            │
│   └─────────────────┘                                                                │
│          │                                                                           │
│          ▼                 ┌───────────────────────────────────────────┐            │
│   ┌─────────────────┐      │            Inter-Stage Queue              │            │
│   │  Stage 3        │◀────▶│  [Cal1] [Cal2] [Cal3] ...                │            │
│   │  (Calibration)  │      └───────────────────────────────────────────┘            │
│   └─────────────────┘                                                                │
│          │                                                                           │
│          ▼                                                                           │
│   ┌─────────────────┐      ┌─────────────────────────────────────────┐              │
│   │  Stage 4        │─────▶│  Continuous Output Stream                │              │
│   │  (Output)       │      │  (Results appear incrementally)          │              │
│   └─────────────────┘      └─────────────────────────────────────────┘              │
│                                                                                       │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

---

### 4.4 Executor Hierarchy

The framework provides an abstract `Executor` base class with multiple implementations to support different execution strategies.

#### 4.4.1 Executor Base Class

```cpp
// Abstract base class for all workflow executors
class Executor {
public:
    virtual ~Executor() = default;
    
    // Execute a workflow with given input data
    virtual WorkflowResult execute(Workflow& workflow, 
                                   const std::vector<DataBatch>& input_data) = 0;
    
    // Stop execution
    virtual void stop() = 0;
    
    // Check if currently running
    virtual bool isRunning() const = 0;
    
    // Get executor name
    virtual std::string name() const = 0;
    
protected:
    std::atomic<bool> running_{false};
    std::atomic<bool> stop_requested_{false};
    
    // Helper to split data into chunks
    std::vector<DataBatch> createChunks(const std::vector<DataBatch>& data, 
                                        size_t chunk_size);
};
```

#### 4.4.2 Executor Implementations

| Executor | Description | Use Case |
|----------|-------------|----------|
| **PipelineExecutor** | High-throughput chunk-by-chunk processing with overlapped execution | Large datasets, continuous streaming |
| **ProducerConsumerExecutor** | Producer-consumer pattern with backpressure control | Variable-rate data sources |
| **StepByStepExecutor** | Sequential stage-by-stage execution | Debugging, small datasets |

#### 4.4.3 PipelineExecutor

```cpp
class PipelineExecutor : public Executor {
public:
    PipelineExecutor(size_t chunk_size = 10000, int max_in_flight = 4);
    
    WorkflowResult execute(Workflow& workflow, 
                          const std::vector<DataBatch>& input_data) override;
    void stop() override;
    bool isRunning() const override;
    std::string name() const override { return "PipelineExecutor"; }
    
    void setChunkSize(size_t size);
    void setMaxInFlight(int max);
    
private:
    size_t chunk_size_;
    int max_in_flight_;
    std::map<std::string, InterStageQueue*> stage_queues_;
    std::vector<std::thread> stage_threads_;
    
    void runStage(std::shared_ptr<Node> node, 
                  InterStageQueue* input_queue,
                  InterStageQueue* output_queue);
};
```

#### 4.4.4 ProducerConsumerExecutor

```cpp
class ProducerConsumerExecutor : public Executor {
public:
    ProducerConsumerExecutor(size_t buffer_size = 1000, int num_consumers = 4);
    
    WorkflowResult execute(Workflow& workflow, 
                          const std::vector<DataBatch>& input_data) override;
    void stop() override;
    bool isRunning() const override;
    std::string name() const override { return "ProducerConsumerExecutor"; }
    
    void setBufferSize(size_t size);
    void setNumConsumers(int num);
    
private:
    size_t buffer_size_;
    int num_consumers_;
    std::unique_ptr<InterStageQueue> work_queue_;
    std::vector<std::thread> consumer_threads_;
    
    void consumerLoop(Workflow& workflow);
};
```

#### 4.4.5 StepByStepExecutor

```cpp
class StepByStepExecutor : public Executor {
public:
    StepByStepExecutor() = default;
    
    WorkflowResult execute(Workflow& workflow, 
                          const std::vector<DataBatch>& input_data) override;
    void stop() override;
    bool isRunning() const override;
    std::string name() const override { return "StepByStepExecutor"; }
};
```

#### 4.4.6 Executor Selection Guide

| Factor | PipelineExecutor | ProducerConsumerExecutor | StepByStepExecutor |
|--------|------------------|--------------------------|-------------------|
| **Throughput** | Highest | High | Low |
| **Latency** | Medium | Low | Predictable |
| **Memory Usage** | High | Medium | Low |
| **Debugging** | Difficult | Moderate | Easy |
| **Best For** | Large streaming data | Variable-rate sources | Debugging, testing |

#### 4.4.7 Usage Example

```cpp
#include <grid_pipeline.hpp>
using namespace grid::pipeline;

// Create workflow
Workflow workflow("data-processing");
workflow.addNode(std::make_shared<LoadNode>("load", load_func));
workflow.addNode(std::make_shared<ProcessNode>("process", process_func, 8));
workflow.addNode(std::make_shared<ExportNode>("export", export_func));
workflow.connect("load", "process", EdgeMode::STREAM);
workflow.connect("process", "export", EdgeMode::ASYNC);

// Choose executor based on use case
// Option 1: High-throughput pipeline execution
auto executor = std::make_unique<PipelineExecutor>(10000, 4);

// Option 2: Producer-consumer pattern
// auto executor = std::make_unique<ProducerConsumerExecutor>(1000, 4);

// Option 3: Sequential for debugging
// auto executor = std::make_unique<StepByStepExecutor>();

// Execute
auto result = executor->execute(workflow, input_data);
```

---

### 4.5 Data Storage Layer

#### 4.5.1 Time-Series Database (InfluxDB/TimescaleDB)

**Purpose:** Store event data for real-time querying and monitoring

```
┌─────────────────────────────────────────────────────────────────┐
│                    Time-Series Database                          │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│   Measurement: grid_events                                       │
│   Tags: detector, channel, quality_flag                          │
│   Fields: energy, adc_value, pi_channel                          │
│   Timestamp: utc_time (nanosecond precision)                     │
│                                                                  │
│   Schema:                                                        │
│   ┌─────────────────────────────────────────────────────────┐   │
│   │ time              │ detector │ channel │ energy │ adc   │   │
│   ├─────────────────────────────────────────────────────────┤   │
│   │ 2024-01-30T12:00:00.123456789Z │ 11B │ 0  │ 662.5 │ 2048│   │
│   │ 2024-01-30T12:00:00.123457123Z │ 11B │ 1  │ 511.2 │ 1756│   │
│   │ 2024-01-30T12:00:00.123458456Z │ 11B │ 2  │ 356.8 │ 1234│   │
│   └─────────────────────────────────────────────────────────┘   │
│                                                                  │
│   Queries:                                                       │
│   • SELECT mean(energy) FROM grid_events                         │
│       WHERE time > now() - 1h GROUP BY time(1m), channel         │
│   • SELECT count(*) FROM grid_events                             │
│       WHERE detector='11B' AND energy > 100 AND energy < 500     │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

**Python Interface:**

```python
class TimeSeriesStore:
    """
    Interface to time-series database for event storage.
    
    Features:
    - High-throughput batch writes (100K+ events/sec)
    - Efficient time-range queries
    - Automatic downsampling and retention policies
    - Real-time aggregation queries
    """
    
    def __init__(self, backend="influxdb", config=None):
        self.client = self._create_client(backend, config)
        
    def write_events(self, events: List[Event], batch_size=10000):
        """Write events in optimized batches."""
        pass
        
    def query_time_range(self, start, end, filters=None):
        """Query events within a time range."""
        pass
        
    def aggregate(self, metric, time_bucket, group_by=None):
        """Perform time-series aggregation."""
        pass
```

#### 4.5.2 File Storage (FITS, HDF5)

**Purpose:** Persistent storage for archival and compatibility with astronomical tools

```python
class FileStorage:
    """
    Manages file-based storage with various formats.
    
    Supported Formats:
    - FITS: Standard astronomical format, XSPEC/HEASOFT compatible
    - HDF5: High-performance hierarchical data format
    - Parquet: Columnar format for analytics
    """
    
    def write_fits(self, data, path, extensions=None):
        """Write data to FITS format with proper HDU structure."""
        pass
        
    def write_hdf5(self, data, path, compression="gzip"):
        """Write data to HDF5 with compression."""
        pass
        
    def stream_read(self, path, chunk_size=10000):
        """Read file in streaming chunks for memory efficiency."""
        pass
```

#### 4.5.3 In-Memory Store (Apache Arrow)

**Purpose:** Fast inter-process data sharing, zero-copy transfers

```python
class InMemoryStore:
    """
    In-memory data storage using Apache Arrow format.
    
    Features:
    - Zero-copy data sharing between processes
    - Efficient columnar memory layout
    - Language-agnostic format (Python, C++, Java)
    - Direct GPU memory mapping support
    """
    
    def __init__(self, plasma_store_path="/tmp/plasma"):
        self.store = plasma.connect(plasma_store_path)
        
    def put(self, data, key):
        """Store data in shared memory."""
        pass
        
    def get(self, key):
        """Retrieve data from shared memory (zero-copy)."""
        pass
```

---

## 5. Middleware Layer: Pipeline Orchestrator

### 5.1 Pipeline Compiler

Transforms the user-defined dataflow graph into an optimized execution plan.

```
User Pipeline Definition
         │
         ▼
┌─────────────────────┐
│  Validation Phase   │  • Check for cycles
│                     │  • Validate node types
│                     │  • Verify edge compatibility
└─────────┬───────────┘
          │
          ▼
┌─────────────────────┐
│ Optimization Phase  │  • Operator fusion
│                     │  • Partition merging
│                     │  • Parallelism inference
└─────────┬───────────┘
          │
          ▼
┌─────────────────────┐
│  Scheduling Phase   │  • Task dependency analysis
│                     │  • Resource assignment
│                     │  • Execution order determination
└─────────┬───────────┘
          │
          ▼
   Execution Plan (DAG)
```

### 5.2 Scheduler

Manages task execution based on data dependencies and resource availability.

```python
class DAGScheduler:
    """
    Schedules pipeline execution based on task dependencies.
    
    Scheduling Strategies:
    - FIFO: First-in, first-out
    - Priority: Based on task priority and deadline
    - Fair: Equal resource allocation across pipelines
    - ASAP: As-soon-as-possible for latency optimization
    """
    
    def __init__(self, strategy="priority"):
        self.strategy = strategy
        self.task_queue = PriorityQueue()
        
    def schedule(self, dag):
        """Generate execution schedule from DAG."""
        pass
        
    def submit_ready_tasks(self, execution_context):
        """Submit tasks whose dependencies are satisfied."""
        pass
```

### 5.3 Checkpoint Manager

Enables fault tolerance and pipeline resumption.

```python
class CheckpointManager:
    """
    Manages pipeline state checkpoints for fault tolerance.
    
    Features:
    - Periodic state snapshots
    - Incremental checkpointing
    - Recovery from failures
    - Progress persistence
    """
    
    def __init__(self, checkpoint_dir, interval_seconds=60):
        self.checkpoint_dir = checkpoint_dir
        self.interval = interval_seconds
        
    def save_checkpoint(self, pipeline_state):
        """Save current pipeline state to disk."""
        pass
        
    def restore_checkpoint(self, checkpoint_id=None):
        """Restore pipeline state from checkpoint."""
        pass
```

### 5.4 Monitor

Real-time monitoring and metrics collection.

```python
class PipelineMonitor:
    """
    Monitors pipeline execution and collects metrics.
    
    Metrics:
    - Throughput (events/second)
    - Latency (processing time per event)
    - Resource utilization (CPU, GPU, memory)
    - Error rates and types
    - Queue depths
    """
    
    def __init__(self, metrics_backend="prometheus"):
        self.backend = metrics_backend
        
    def record_throughput(self, node_name, count, duration):
        """Record throughput metrics for a node."""
        pass
        
    def record_latency(self, node_name, latency_ms):
        """Record latency metrics for a node."""
        pass
        
    def get_dashboard_url(self):
        """Return URL to metrics dashboard (Grafana)."""
        pass
```

---

## 6. Component Interactions

### 6.1 Sequence Diagram: Pipeline Execution

```
User           Pipeline        Compiler        Scheduler       Workers         Storage
 │                │                │               │              │               │
 │  define()      │                │               │              │               │
 │───────────────▶│                │               │              │               │
 │                │                │               │              │               │
 │  validate()    │                │               │              │               │
 │───────────────▶│  validate()    │               │              │               │
 │                │───────────────▶│               │              │               │
 │                │◀───────────────│               │              │               │
 │◀───────────────│                │               │              │               │
 │                │                │               │              │               │
 │  compile()     │                │               │              │               │
 │───────────────▶│  optimize()    │               │              │               │
 │                │───────────────▶│               │              │               │
 │                │  schedule()    │               │              │               │
 │                │───────────────▶│               │              │               │
 │                │◀───────────────│               │              │               │
 │◀───────────────│                │               │              │               │
 │                │                │               │              │               │
 │  run()         │                │               │              │               │
 │───────────────▶│                │  dispatch()   │              │               │
 │                │                │───────────────▶│              │               │
 │                │                │               │  execute()   │               │
 │                │                │               │─────────────▶│               │
 │                │                │               │              │  read()       │
 │                │                │               │              │───────────────▶│
 │                │                │               │              │◀───────────────│
 │                │                │               │              │  process()    │
 │                │                │               │              │──────┐        │
 │                │                │               │              │◀─────┘        │
 │                │                │               │              │  write()      │
 │                │                │               │              │───────────────▶│
 │                │                │               │              │◀───────────────│
 │                │                │               │◀─────────────│               │
 │                │                │◀──────────────│               │              │
 │                │◀───────────────│               │              │               │
 │◀───────────────│                │               │              │               │
 │                │                │               │              │               │
```

### 6.2 Data Flow Through the System

```
                           ┌───────────────────┐
                           │   Raw Data Files  │
                           │    (.dat, etc.)   │
                           └─────────┬─────────┘
                                     │
                                     ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                            Source Node                                       │
│  • Memory-mapped file reading                                                │
│  • Chunked streaming I/O                                                     │
│  • Parallel file loading                                                     │
└─────────────────────────────────────┬───────────────────────────────────────┘
                                      │
                         ┌────────────┴────────────┐
                         │   Apache Arrow Buffer   │ (Zero-copy shared memory)
                         └────────────┬────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                          Transform Nodes                                     │
│                                                                              │
│   ┌─────────────┐     ┌─────────────┐     ┌─────────────┐                   │
│   │   Packet    │────▶│    Data     │────▶│   Event     │                   │
│   │  Extractor  │     │  Unpacker   │     │Reconstructor│                   │
│   └─────────────┘     └─────────────┘     └─────────────┘                   │
│         │                   │                   │                            │
│         │ CPU Workers       │ CPU Workers       │ GPU Workers                │
│         │ (Parallel)        │ (Vectorized)      │ (CUDA Kernels)             │
│                                                                              │
└─────────────────────────────────────┬───────────────────────────────────────┘
                                      │
                         ┌────────────┴────────────┐
                         │   Event Data Buffer     │
                         └────────────┬────────────┘
                                      │
                    ┌─────────────────┼─────────────────┐
                    │                 │                 │
                    ▼                 ▼                 ▼
           ┌───────────────┐  ┌───────────────┐  ┌───────────────┐
           │   FITS File   │  │  Time-Series  │  │   Real-time   │
           │    Storage    │  │   Database    │  │   Dashboard   │
           │  (Archival)   │  │  (Queries)    │  │  (Monitoring) │
           └───────────────┘  └───────────────┘  └───────────────┘
```

---

## 7. Performance Characteristics

### 7.1 Expected Performance Improvements

| Metric | Current (Single-threaded) | New Architecture (8-core) | Improvement |
|--------|--------------------------|---------------------------|-------------|
| File Processing | 1 file/210s | 8 files/30s | **56x** |
| Event Calibration | 100K events/120s | 100K events/0.5s (GPU) | **240x** |
| Database Writes | N/A | 500K events/s | New capability |
| Query Latency | N/A | <100ms for 1M events | New capability |
| Memory Usage | 2GB peak | 500MB streaming | **4x reduction** |

### 7.2 Scalability Projections

```
Throughput vs. Workers (Events/Second)
│
│     ┌───────────────────────────────────────────────────────┐
│ 10M │                                              ●        │
│     │                                         ●             │
│     │                                    ●                  │
│  1M │                               ●                       │
│     │                          ●                            │
│     │                     ●                                 │
│100K │                ●                                      │ GPU
│     │           ●                                           │
│     │      ●                                                │
│ 10K │ ●                                                     │ CPU
│     └───────────────────────────────────────────────────────┘
│       1    2    4    8    16   32   64   128  256   Workers
```

---

## 8. Deployment Options

### 8.1 Single Machine (Development/Small Scale)

```yaml
# config/deployment_single.yaml
deployment:
  mode: single
  
workers:
  cpu:
    count: 8
    mode: process
  gpu:
    enabled: true
    device_ids: [0]
    
storage:
  tsdb:
    backend: influxdb
    url: http://localhost:8086
  files:
    output_dir: /data/output
```

### 8.2 Cluster (Production/Large Scale)

```yaml
# config/deployment_cluster.yaml
deployment:
  mode: cluster
  backend: ray
  
head_node:
  address: 192.168.1.100
  port: 6379
  
worker_nodes:
  - address: 192.168.1.101
    cpu_workers: 16
    gpu_workers: 2
  - address: 192.168.1.102
    cpu_workers: 16
    gpu_workers: 2
    
storage:
  tsdb:
    backend: timescaledb
    url: postgresql://tsdb.cluster.local:5432/grid
  files:
    backend: hdfs
    namenode: hdfs://namenode.cluster.local:9000
```

---

## 9. Migration Path from Current Architecture

### 9.1 Phased Migration

```
Phase 1: Core Infrastructure (Weeks 1-4)
├── Implement Node and Edge base classes
├── Create Pipeline container and validation
├── Set up basic CPU worker pool
└── Integrate with existing detector classes

Phase 2: Data Storage (Weeks 5-8)
├── Integrate Apache Arrow for in-memory data
├── Set up InfluxDB for time-series storage
├── Implement streaming FITS reader/writer
└── Add checkpoint/recovery support

Phase 3: Parallel Execution (Weeks 9-12)
├── Implement GPU worker pool
├── Add distributed worker support (Ray)
├── Optimize data transfer (zero-copy)
└── Performance benchmarking and tuning

Phase 4: User Interface (Weeks 13-16)
├── Build Python API for pipeline definition
├── Create configuration-based pipeline setup
├── Add monitoring dashboard (Grafana)
└── Documentation and examples
```

### 9.2 Backward Compatibility

The new architecture will maintain compatibility with existing detector classes:

```python
# Existing detector classes work unchanged
from detectors.detector_grid_11b import GRID11BDetector

# Wrap existing operations as nodes
detector = GRID11BDetector()

extract_node = ProcessNode(
    name="extract",
    operation=detector.extract_packets,  # Reuse existing method
    config={}
)

unpack_node = ProcessNode(
    name="unpack",
    operation=detector.unpack_packets,  # Reuse existing method
    config={}
)
```

---

## 10. Summary

The new GRID Pre-Pipeline architecture provides:

1. **For Scientists (User-End)**:
   - Intuitive dataflow programming model
   - Visual pipeline builder (future)
   - Configuration-based pipeline definition
   - Real-time monitoring dashboards

2. **For Engineers (Backend)**:
   - High-performance parallel execution
   - GPU acceleration support
   - Distributed computing capability
   - Time-series database integration

3. **For Operations (Middleware)**:
   - Automatic pipeline optimization
   - Fault tolerance with checkpoints
   - Comprehensive monitoring and alerting
   - Easy deployment and scaling

This architecture positions the GRID pipeline for handling increasing data volumes while providing a scientist-friendly interface for pipeline customization.

---

## 11. User Guide: Achieving High-Performance Data Processing

This section provides a practical guide for users to configure and optimize their pipelines for maximum performance.

### 11.1 Quick Start for High-Performance Processing

```python
from grid_pipeline import Workflow, LoadNode, ProcessNode, ExportNode

# Step 1: Create workflow with performance-optimized settings
workflow = Workflow(
    name="high-performance-workflow",
    config={
        "execution_mode": "parallel",
        "optimization_level": 2,  # Enable all optimizations
    }
)

# Step 2: Configure nodes with appropriate parallelism
extractor = ProcessNode(
    name="packet_extractor",
    operation=extract_packets,
    parallelism=4,              # 4 parallel workers
    backend="cpu"
)

calibrator = ProcessNode(
    name="energy_calibrator",
    operation=calibrate_energy,
    parallelism=1,              # Single GPU handles all data
    backend="gpu"               # Use GPU acceleration
)

# Step 3: Use streaming edge mode for continuous processing
pipeline.connect(extractor, calibrator, mode="STREAM")
```

### 11.2 Performance Optimization Checklist

| Step | Action | Expected Improvement |
|------|--------|---------------------|
| 1 | Enable pipeline parallelism (chunk-by-chunk) | 2-4x throughput |
| 2 | Use GPU for numerical operations | 10-100x for calibration |
| 3 | Configure appropriate chunk sizes | Reduce memory by 50-80% |
| 4 | Use STREAM mode for continuous data | Lower latency |
| 5 | Enable vectorized operations | 5-10x for array ops |
| 6 | Use Apache Arrow for data transfer | Zero-copy overhead |

### 11.3 Configuring Pipeline Parallelism

To process large datasets efficiently, enable chunk-by-chunk processing:

```python
# Configure chunking for your data size and memory constraints
pipeline.configure(
    chunking={
        "enabled": True,
        "chunk_size": 50000,        # Events per chunk (tune based on memory)
        "max_in_flight": 4,         # Number of concurrent chunks
        "adaptive": True,           # Auto-tune chunk size
    }
)
```

**Chunk Size Guidelines:**

| Data Size | Recommended Chunk Size | Memory Usage |
|-----------|----------------------|--------------|
| < 1M events | 100,000 events | ~500 MB |
| 1M - 10M events | 50,000 events | ~250 MB |
| > 10M events | 10,000 - 20,000 events | ~100 MB |

### 11.4 Choosing the Right Backend

```python
# CPU Backend: Best for I/O-bound and complex logic
extractor = ProcessNode(
    name="extractor",
    operation=extract_packets,
    backend="cpu",
    parallelism=8,  # Use all CPU cores
    config={"vectorize": True}  # Enable NumPy vectorization
)

# GPU Backend: Best for numerical computations
calibrator = ProcessNode(
    name="calibrator",
    operation=calibrate_energy,
    backend="gpu",
    config={
        "device_id": 0,       # GPU device
        "batch_size": 100000, # Large batches for GPU efficiency
    }
)

# Distributed Backend: Best for massive datasets
processor = ProcessNode(
    name="distributed_processor",
    operation=process_events,
    backend="distributed",
    config={
        "framework": "ray",   # or "dask", "spark"
        "num_workers": 16,
    }
)
```

### 11.5 Optimizing Data Transfer

```python
# Use BATCH mode to accumulate data before expensive operations
pipeline.connect(source, transform, mode="BATCH", batch_size=10000)

# Use STREAM mode for continuous, low-latency processing
pipeline.connect(transform, sink, mode="STREAM")

# Use ASYNC mode to decouple stages with different speeds
pipeline.connect(fast_stage, slow_stage, mode="ASYNC", buffer_size=5000)
```

### 11.6 Memory Management Best Practices

```python
# Enable streaming for large files (never load entire file)
source = LoadNode(
    name="large_file_reader",
    operation=read_fits_file,
    config={
        "streaming": True,
        "chunk_size": 100000,
    }
)

# Use zero-copy transfers between stages
workflow.configure(
    memory={
        "zero_copy": True,          # Use Apache Arrow
        "shared_memory": True,      # Share data between processes
        "preallocate": True,        # Pre-allocate output buffers
    }
)
```

### 11.7 Monitoring Performance

```python
# Enable performance monitoring
workflow.configure(
    monitoring={
        "enabled": True,
        "metrics_port": 9090,       # Prometheus metrics endpoint
        "dashboard": True,          # Enable Grafana dashboard
    }
)

# Run with profiling
result = workflow.run(profile=True)

# Print performance report
print(result.performance_report())
# Output:
# ┌─────────────────────────────────────────────────────────┐
# │ Stage              │ Throughput │ Latency │ CPU │ GPU  │
# ├─────────────────────────────────────────────────────────┤
# │ packet_extractor   │ 50K ev/s   │ 2.1ms   │ 85% │ 0%   │
# │ data_unpacker      │ 100K ev/s  │ 0.8ms   │ 60% │ 0%   │
# │ energy_calibrator  │ 500K ev/s  │ 0.2ms   │ 10% │ 95%  │
# │ fits_writer        │ 80K ev/s   │ 1.5ms   │ 20% │ 0%   │
# └─────────────────────────────────────────────────────────┘
```

### 11.8 Complete High-Performance Example

```python
from grid_pipeline import (
    Workflow, LoadNode, ProcessNode, ExportNode,
    ChunkConfig, MemoryConfig, MonitorConfig
)

# Create optimized workflow
workflow = Workflow(name="grid-11b-optimized")

# Configure for high performance
pipeline.configure(
    chunking=ChunkConfig(
        enabled=True,
        chunk_size=50000,
        max_in_flight=4,
        adaptive=True,
    ),
    memory=MemoryConfig(
        zero_copy=True,
        shared_memory=True,
        max_memory_gb=8,
    ),
    monitoring=MonitorConfig(
        enabled=True,
        metrics_port=9090,
    ),
)

# Define nodes with optimal settings
file_reader = LoadNode(
    name="file_reader",
    config={"path": "/data/grid/*.dat", "streaming": True}
)

packet_extractor = ProcessNode(
    name="packet_extractor",
    parallelism=4,
    backend="cpu",
)

data_unpacker = ProcessNode(
    name="data_unpacker",
    parallelism=8,
    backend="cpu",
    config={"vectorize": True}
)

energy_calibrator = ProcessNode(
    name="energy_calibrator",
    backend="gpu",
    config={"device_id": 0}
)

fits_writer = ExportNode(
    name="fits_writer",
    config={"output_dir": "/output/", "compression": "gzip"}
)

tsdb_writer = ExportNode(
    name="tsdb_writer",
    config={"database": "influxdb", "batch_size": 50000}
)

# Build workflow with optimized connections
workflow.add_nodes([
    file_reader, packet_extractor, data_unpacker,
    energy_calibrator, fits_writer, tsdb_writer
])

workflow.connect(file_reader, packet_extractor, mode="STREAM")
workflow.connect(packet_extractor, data_unpacker, mode="BATCH", batch_size=5000)
workflow.connect(data_unpacker, energy_calibrator, mode="STREAM")
workflow.connect(energy_calibrator, fits_writer, mode="BATCH", batch_size=50000)
workflow.connect(energy_calibrator, tsdb_writer, mode="STREAM")

# Validate and compile with optimizations
workflow.validate()
workflow.compile(optimization_level=2)

# Execute
result = pipeline.run()
print(f"Processed {result.total_events:,} events in {result.duration:.1f}s")
print(f"Throughput: {result.events_per_second:,.0f} events/second")
```

### 11.9 Troubleshooting Performance Issues

| Symptom | Likely Cause | Solution |
|---------|--------------|----------|
| High memory usage | Chunk size too large | Reduce `chunk_size` |
| Low GPU utilization | Batch size too small | Increase GPU `batch_size` |
| CPU bottleneck | Insufficient parallelism | Increase `parallelism` |
| I/O bottleneck | Synchronous file access | Enable `streaming` mode |
| High latency | Too many queued chunks | Reduce `max_in_flight` |
| Memory errors | Too many in-flight chunks | Reduce `max_in_flight` |

---

## References

- [Apache Arrow](https://arrow.apache.org/)
- [InfluxDB](https://www.influxdata.com/)
- [Ray](https://www.ray.io/)
- [RAPIDS cuDF](https://rapids.ai/)
- [Dask](https://dask.org/)

---

**Document Version**: 1.2  
**Last Updated**: 2026-02-09  
**Author**: GRID Pipeline Team
