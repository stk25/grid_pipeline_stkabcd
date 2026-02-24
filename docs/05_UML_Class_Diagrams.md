# GRID Pre-Pipeline: UML Class Diagrams

## Document Overview

This document presents the UML class diagrams for the new GRID Pre-Pipeline architecture, including the pipeline parallelism design for chunk-by-chunk data processing.

**Naming Convention:**
- **Workflow**: Represents the dataflow graph - nodes (tasks) connected by edges (data flow)
- **PipelineExecutor**: Executes workflows with chunk-by-chunk pipeline parallelism

---

## 1. High-Level Component Relationships

```
GRID Pipeline Framework
========================

 USER-FACING API LAYER
+--------------------------------------------------------+
|  Workflow ─◆──▶ Node ─◆──▶ Edge       Config           |
|                  △                     ChunkConfig      |
|    SourceNode  ProcessNode  SinkNode  FilterNode     |
+--------------------------------------------------------+
                    │ uses
                    ▼
 MIDDLEWARE LAYER
+--------------------------------------------------------+
|  WorkflowCompiler  Scheduler(DAG)  Checkpoint  Monitor |
+--------------------------------------------------------+
                    │ executes on
                    ▼
 EXECUTION ENGINE LAYER (with Pipeline Parallelism)
+--------------------------------------------------------+
|  PipelineExecutor ─◆──▶ InterStageQueue                |
|         │                                               |
|         ▼                                               |
|  ExecutionContext ─◆──▶ WorkerPool    DataStore        |
|                          △                 △            |
|  CPUWorkers  GPUWorkers  Distributed   TSDB File Memory|
+--------------------------------------------------------+
```

---

## 2. Workflow and Node Classes

```
+------------------------------------------------------+
|                  <<class>> Workflow                   |
+------------------------------------------------------+
| - name: str                                           |
| - nodes: Dict[str, Node]                              |
| - edges: List[Edge]                                   |
| - config: WorkflowConfig                              |
| - state: WorkflowState                                |
+------------------------------------------------------+
| + add_node(node: Node) -> None                        |
| + connect(source, target, mode) -> Edge               |
| + validate() -> ValidationResult                      |
| + compile(level: int) -> ExecutionPlan                |
| + run() -> WorkflowResult                             |
| + stop() -> None                                      |
+------------------------------------------------------+
        │ contains 0..*
        ▼
+------------------------------------------------------+
|              <<abstract>> Node                        |
+------------------------------------------------------+
| - name: str                                           |
| - operation: Callable                                 |
| - parallelism: int                                    |
| - backend: str  # "cpu", "gpu", "distributed"         |
| - input_edges: List[Edge]                             |
| - output_edges: List[Edge]                            |
+------------------------------------------------------+
| + process(data: DataBatch) -> DataBatch  <<abstract>> |
| + validate_input(data) -> bool                        |
| + validate_output(data) -> bool                       |
| + on_start() -> None                                  |
| + on_stop() -> None                                   |
+------------------------------------------------------+
        △ inherits
        │
+-------+-------+-------+-------+
│       │       │       │
▼       ▼       ▼       ▼
LoadNode  ProcessNode  ExportNode  FilterNode
```

### Node Subclasses Detail

```
+--------------------+  +--------------------+  +--------------------+
|   LoadNode         |  |  ProcessNode       |  |   ExportNode       |
+--------------------+  +--------------------+  +--------------------+
| - source_type: str |  | - transform_func   |  | - sink_type: str   |
| - path_pattern: str|  | - batch_size: int  |  | - output_path: str |
+--------------------+  +--------------------+  +--------------------+
| + read() -> Data   |  | + transform(data)  |  | + write(data)      |
| + open() -> None   |  |   -> Data          |  | + flush() -> None  |
| + close() -> None  |  +--------------------+  | + close() -> None  |
+--------------------+                          +--------------------+
                                                        │ specializes
                                            +-----------+-----------+
                                            │                       │
                                    +---------------+       +---------------+
                                    | FileExportNode|       | TSDBExportNode|
                                    +---------------+       +---------------+
                                    | - format: str |       | - database:str|
                                    | + write_fits()|       | + write_points|
                                    +---------------+       +---------------+
```

---

## 3. Edge Classes

```
+----------------------------------------------+
|            <<enumeration>> EdgeMode          |
+----------------------------------------------+
| SYNC       # Synchronous, blocking           |
| ASYNC      # Asynchronous, non-blocking      |
| BATCH      # Collect N items before transfer |
| STREAM     # Continuous real-time transfer   |
| BROADCAST  # Send to all connected nodes     |
+----------------------------------------------+

+----------------------------------------------+
|               <<class>> Edge                 |
+----------------------------------------------+
| - id: str                                    |
| - source_node: Node                          |
| - target_node: Node                          |
| - mode: EdgeMode                             |
| - buffer: DataBuffer                         |
| - config: EdgeConfig                         |
+----------------------------------------------+
| + send(data: DataBatch) -> None              |
| + receive() -> DataBatch                     |
| + receive_async() -> Future[DataBatch]       |
| + is_ready() -> bool                         |
| + get_buffer_size() -> int                   |
+----------------------------------------------+

+----------------------------------------------+
|            <<class>> EdgeConfig              |
+----------------------------------------------+
| - batch_size: int = 1000                     |
| - buffer_max_size: int = 10000               |
| - timeout_ms: int = 30000                    |
| - retry_count: int = 3                       |
| - backpressure_threshold: float = 0.8        |
+----------------------------------------------+
```

---

## 4. Middleware Layer Classes

### Workflow Compiler

```
+----------------------------------------------+
|          <<class>> WorkflowCompiler          |
+----------------------------------------------+
| - optimization_passes: List[OptimizationPass]|
| - validator: WorkflowValidator               |
+----------------------------------------------+
| + compile(workflow, level) -> ExecutionPlan  |
| + validate(workflow) -> ValidationResult     |
| + optimize(dag, level) -> DAG                |
+----------------------------------------------+
        │ uses
        ▼
+----------------------------------------------+
|       <<interface>> OptimizationPass         |
+----------------------------------------------+
| + apply(dag: DAG) -> DAG                     |
| + get_name() -> str                          |
+----------------------------------------------+
        △ implements
        │
+-------+-------+-------+-------+
│       │       │       │
▼       ▼       ▼       ▼
OperatorFusionPass  PartitionMergingPass  ParallelismInferPass  DeadCodeElimPass
```

### Scheduler Classes

```
+----------------------------------------------+
|          <<interface>> IScheduler            |
+----------------------------------------------+
| + schedule(plan, context) -> None            |
| + submit_task(task) -> Future[TaskResult]    |
| + cancel_task(task_id) -> bool               |
| + get_pending_tasks() -> List[Task]          |
| + shutdown(wait: bool) -> None               |
+----------------------------------------------+
        △ implements
        │
+-------+-------+-------+
│       │       │
▼       ▼       ▼
DAGScheduler  PriorityScheduler  FairScheduler
```

---

## 5. Executor Classes Hierarchy

### Abstract Executor Base Class

```
+------------------------------------------------------+
|           <<abstract>> Executor                       |
+------------------------------------------------------+
| # running_: atomic<bool>                              |
| # stop_requested_: atomic<bool>                       |
+------------------------------------------------------+
| + execute(workflow, input_data) -> WorkflowResult     |
| + stop() -> void                                      |
| + isRunning() -> bool                                 |
| + name() -> string                                    |
| # createChunks(data, chunk_size) -> vector<DataBatch> |
+------------------------------------------------------+
        △ extends
        │
+-------+----------------+----------------+
│                        │                │
▼                        ▼                ▼
PipelineExecutor  ProducerConsumerExecutor  StepByStepExecutor
```

### PipelineExecutor (chunk-by-chunk processing)

```
+------------------------------------------------------+
|           <<class>> PipelineExecutor                 |
+------------------------------------------------------+
| - chunk_size: size_t = 10000                         |
| - max_in_flight: int = 4                             |
| - stage_queues: map<string, InterStageQueue*>        |
| - stage_threads: vector<thread>                      |
+------------------------------------------------------+
| + PipelineExecutor(chunk_size, max_in_flight)        |
| + execute(workflow, input_data) -> WorkflowResult    |
| + stop() -> void                                     |
| + isRunning() -> bool                                |
| + name() -> string {"PipelineExecutor"}              |
| + createChunks(data) -> vector<DataBatch>            |
| + setChunkSize(size) -> void                         |
| + setMaxInFlight(max) -> void                        |
| - runStage(node, input_q, output_q) -> void          |
| - emitResults(chunk_id, result) -> void              |
+------------------------------------------------------+
```

### ProducerConsumerExecutor

```
+------------------------------------------------------+
|       <<class>> ProducerConsumerExecutor             |
+------------------------------------------------------+
| - buffer_size: size_t = 1000                         |
| - num_consumers: int = 4                             |
| - work_queue: InterStageQueue*                       |
| - consumer_threads: vector<thread>                   |
| - results: vector<DataBatch>                         |
+------------------------------------------------------+
| + ProducerConsumerExecutor(buffer_size, num_consumers)|
| + execute(workflow, input_data) -> WorkflowResult    |
| + stop() -> void                                     |
| + isRunning() -> bool                                |
| + name() -> string {"ProducerConsumerExecutor"}      |
| + setBufferSize(size) -> void                        |
| + setNumConsumers(num) -> void                       |
| - consumerLoop(workflow) -> void                     |
+------------------------------------------------------+
```

### StepByStepExecutor

```
+------------------------------------------------------+
|         <<class>> StepByStepExecutor                 |
+------------------------------------------------------+
| (inherits running_, stop_requested_ from base)        |
+------------------------------------------------------+
| + StepByStepExecutor()                               |
| + execute(workflow, input_data) -> WorkflowResult    |
| + stop() -> void                                     |
| + isRunning() -> bool                                |
| + name() -> string {"StepByStepExecutor"}            |
+------------------------------------------------------+
```

### Executor Selection Guide

| Executor Type | Best For | Throughput | Latency | Memory |
|---------------|----------|------------|---------|--------|
| PipelineExecutor | High-throughput streaming | Highest | Medium | High |
| ProducerConsumerExecutor | Variable-rate sources | High | Low | Medium |
| StepByStepExecutor | Debugging, small data | Low | Predictable | Low |

### Pipeline Parallelism Data Flow (PipelineExecutor)

```
┌─────────────────────────────────────────────────────────────────┐
│                  Pipeline Parallelism Architecture               │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│   PipelineExecutor                                               │
│   ┌────────────────────────────────────────────────────────┐    │
│   │                                                        │    │
│   │   ┌─────────┐   Queue   ┌─────────┐   Queue   ┌─────────┐   │
│   │   │ Stage 1 │──────────▶│ Stage 2 │──────────▶│ Stage 3 │   │
│   │   │(Extract)│           │(Unpack) │           │(Calibr.)│   │
│   │   └─────────┘           └─────────┘           └─────────┘   │
│   │        ▲                     ▲                     ▲        │
│   │        │                     │                     │        │
│   │   ┌────┴─────────────────────┴─────────────────────┴────┐   │
│   │   │              Chunk Manager                          │   │
│   │   │  - Creates chunks from input data                   │   │
│   │   │  - Manages backpressure (max_in_flight)             │   │
│   │   │  - Handles adaptive chunk sizing                    │   │
│   │   └─────────────────────────────────────────────────────┘   │
│   │                                                        │    │
│   └────────────────────────────────────────────────────────┘    │
│                                                                  │
│   Time-based execution (overlapped):                             │
│   t=0: [Chunk1:Extract]                                          │
│   t=1: [Chunk1:Unpack]   [Chunk2:Extract]                        │
│   t=2: [Chunk1:Calibr.]  [Chunk2:Unpack]   [Chunk3:Extract]      │
│   t=3: [Chunk1:Output]   [Chunk2:Calibr.]  [Chunk3:Unpack]       │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### ChunkConfig

```
+----------------------------------------------+
|            <<class>> ChunkConfig             |
+----------------------------------------------+
| - chunk_size: int = 50000                    |
| - max_in_flight: int = 4                     |
| - backpressure_threshold: float = 0.8        |
| - adaptive: bool = True                      |
+----------------------------------------------+
| + validate() -> bool                         |
| + to_dict() -> Dict                          |
+----------------------------------------------+
```

### Inter-Stage Queue

```
+----------------------------------------------+
|        <<class>> InterStageQueue             |
+----------------------------------------------+
| - maxsize: int                               |
| - items: List[Tuple[int, DataBatch]]         |
| - lock: threading.Lock                       |
+----------------------------------------------+
| + put(item: Tuple[int, DataBatch]) -> None   |
| + get() -> Tuple[int, DataBatch]             |
| + is_full() -> bool                          |
| + is_empty() -> bool                         |
| + size() -> int                              |
+----------------------------------------------+
```

---

## 6. Middleware Classes

### CheckpointManager

The CheckpointManager provides fault tolerance by periodically saving workflow state.

```
+------------------------------------------------------+
|            <<class>> CheckpointConfig                 |
+------------------------------------------------------+
| - checkpointDir: string = "./checkpoints"             |
| - intervalMs: size_t = 60000                          |
| - maxCheckpoints: size_t = 5                          |
| - enabled: bool = true                                |
| - compressData: bool = false                          |
+------------------------------------------------------+
| + setCheckpointDir(dir) -> CheckpointConfig&          |
| + setInterval(ms) -> CheckpointConfig&                |
| + setMaxCheckpoints(max) -> CheckpointConfig&         |
| + setEnabled(enable) -> CheckpointConfig&             |
+------------------------------------------------------+

+------------------------------------------------------+
|              <<class>> Checkpoint                     |
+------------------------------------------------------+
| - id: string                                          |
| - timestamp: time_point                               |
| - workflowState: WorkflowState                        |
| - nodeStates: map<string, string>                     |
| - processedCounts: map<string, size_t>                |
| - metadata: string                                    |
+------------------------------------------------------+
| + getTimestampStr() -> string                         |
+------------------------------------------------------+

+------------------------------------------------------+
|            <<class>> CheckpointManager                |
+------------------------------------------------------+
| - config_: CheckpointConfig                           |
| - checkpoints_: vector<Checkpoint>                    |
| - checkpointCount_: size_t                            |
| - lastCheckpointTime_: time_point                     |
| - onCheckpointCreated_: function                      |
| - onCheckpointRestored_: function                     |
+------------------------------------------------------+
| + CheckpointManager(config)                           |
| + createCheckpoint(workflow) -> Checkpoint            |
| + saveCheckpoint(checkpoint, filepath) -> bool        |
| + loadCheckpoint(filepath) -> Checkpoint              |
| + restoreFromCheckpoint(workflow, checkpoint) -> bool |
| + getLatestCheckpoint() -> Checkpoint                 |
| + getCheckpoints() -> vector<Checkpoint>              |
| + shouldCheckpoint() -> bool                          |
| + getCheckpointCount() -> size_t                      |
| + getConfig() -> CheckpointConfig                     |
| + onCheckpointCreated(callback) -> void               |
| + onCheckpointRestored(callback) -> void              |
| + clearCheckpoints() -> void                          |
+------------------------------------------------------+
```

### Monitor

The Monitor class collects metrics and manages alerts for workflow execution.

```
+------------------------------------------------------+
|            <<enum>> MetricType                        |
+------------------------------------------------------+
| COUNTER                                               |
| GAUGE                                                 |
| HISTOGRAM                                             |
| TIMER                                                 |
+------------------------------------------------------+

+------------------------------------------------------+
|            <<enum>> AlertSeverity                     |
+------------------------------------------------------+
| INFO                                                  |
| WARNING                                               |
| ERROR                                                 |
| CRITICAL                                              |
+------------------------------------------------------+

+------------------------------------------------------+
|              <<class>> Metric                         |
+------------------------------------------------------+
| - name: string                                        |
| - type: MetricType                                    |
| - value: double                                       |
| - timestamp: time_point                               |
| - labels: map<string, string>                         |
+------------------------------------------------------+

+------------------------------------------------------+
|              <<class>> Alert                          |
+------------------------------------------------------+
| - name: string                                        |
| - message: string                                     |
| - severity: AlertSeverity                             |
| - timestamp: time_point                               |
| - acknowledged: bool                                  |
+------------------------------------------------------+

+------------------------------------------------------+
|            <<class>> AlertThreshold                   |
+------------------------------------------------------+
| - metricName: string                                  |
| - warningThreshold: double                            |
| - errorThreshold: double                              |
| - criticalThreshold: double                           |
+------------------------------------------------------+

+------------------------------------------------------+
|            <<class>> WorkflowStats                    |
+------------------------------------------------------+
| - totalItemsProcessed: size_t                         |
| - totalErrors: size_t                                 |
| - avgLatencyMs: double                                |
| - maxLatencyMs: double                                |
| - minLatencyMs: double                                |
| - throughputPerSec: double                            |
| - startTime: time_point                               |
| - lastUpdateTime: time_point                          |
+------------------------------------------------------+

+------------------------------------------------------+
|               <<class>> Monitor                       |
+------------------------------------------------------+
| - running_: atomic<bool>                              |
| - totalProcessed_: atomic<size_t>                     |
| - totalErrors_: atomic<size_t>                        |
| - metrics_: map<string, Metric>                       |
| - thresholds_: map<string, AlertThreshold>            |
| - alerts_: vector<Alert>                              |
| - latencies_: vector<double>                          |
| - stats_: WorkflowStats                               |
+------------------------------------------------------+
| + start() -> void                                     |
| + stop() -> void                                      |
| + isRunning() -> bool                                 |
| + recordMetric(name, value, type) -> void             |
| + incrementCounter(name, delta) -> void               |
| + recordItemProcessed() -> void                       |
| + recordError(errorType) -> void                      |
| + recordLatency(latencyMs) -> void                    |
| + getMetric(name) -> double                           |
| + getAllMetrics() -> map<string, Metric>              |
| + setThreshold(threshold) -> void                     |
| + triggerAlert(name, message, severity) -> void       |
| + getAlerts() -> vector<Alert>                        |
| + getActiveAlerts() -> vector<Alert>                  |
| + acknowledgeAlert(index) -> void                     |
| + getStats() -> WorkflowStats                         |
| + getTotalProcessed() -> size_t                       |
| + getTotalErrors() -> size_t                          |
| + onStart(callback) -> void                           |
| + onStop(callback) -> void                            |
| + onMetricRecorded(callback) -> void                  |
| + onAlert(callback) -> void                           |
| + reset() -> void                                     |
+------------------------------------------------------+
```

---

## 7. Execution Engine Classes

### Worker Pool Classes

```
+----------------------------------------------+
|          <<interface>> IWorkerPool           |
+----------------------------------------------+
| + submit(func, data) -> Future[DataBatch]    |
| + map(func, iterable) -> List[Any]           |
| + shutdown(wait: bool) -> None               |
| + get_worker_count() -> int                  |
| + scale_up(count: int) -> None               |
| + scale_down(count: int) -> None             |
+----------------------------------------------+
        △ implements
        │
+-------+-------+-------+-------+
│       │       │       │
▼       ▼       ▼       ▼
CPUWorkerPool  GPUWorkerPool  DistributedPool  StreamProcessor
```

### Worker Pool Details

```
+--------------------+  +--------------------+  +--------------------+
|  CPUWorkerPool     |  |  GPUWorkerPool     |  | DistributedPool    |
+--------------------+  +--------------------+  +--------------------+
| - num_workers: int |  | - device_ids: List |  | - backend: str     |
| - mode: str        |  | - memory_limit: int|  | - cluster_config   |
+--------------------+  +--------------------+  +--------------------+
| + vectorized_op()  |  | + submit_kernel()  |  | + scatter()        |
| + batch_process()  |  | + to_gpu()         |  | + gather()         |
+--------------------+  | + from_gpu()       |  | + broadcast()      |
                        +--------------------+  +--------------------+
```

### Data Storage Classes

```
+----------------------------------------------+
|           <<interface>> IDataStore           |
+----------------------------------------------+
| + write(data: DataBatch) -> None             |
| + read(query: Query) -> DataBatch            |
| + read_stream(query) -> Iterator[DataBatch]  |
| + delete(query: Query) -> int                |
| + get_schema() -> Schema                     |
| + close() -> None                            |
+----------------------------------------------+
        △ implements
        │
+-------+-------+-------+-------+
│       │       │       │
▼       ▼       ▼       ▼
TimeSeriesStore  FileStore  InMemoryStore  CacheStore
```

---

## 8. Detector Integration Classes

### Existing Detector Hierarchy (Preserved)

```
+----------------------------------------------+
|            <<abstract>> Detector             |
+----------------------------------------------+
| - detector_name: str                         |
| - short_name: str                            |
| - source_path_pattern: str                   |
| - output_path: str                           |
| - gagg_channels: List[int]                   |
+----------------------------------------------+
| + extract_packets(filename) -> Dict          |
| + unpack_packets(type, packets) -> Dict      |
| + calibrate_adc(value, channel) -> float     |
| + adc_to_energy(adc, channel) -> float       |
| + read_ec_coef() -> None                     |
+----------------------------------------------+
        △ inherits
        │
+-------+-------+-------+
│       │       │
▼       ▼       ▼
GRID11BDetector  GRIDGroundDetector  GRID02Detector(Future)
```

### Detector-to-Node Adapter

```
+----------------------------------------------+
|         <<class>> DetectorNodeAdapter        |
+----------------------------------------------+
| - detector: Detector                         |
+----------------------------------------------+
| + __init__(detector: Detector)               |
| + create_extractor_node() -> ProcessNode   |
| + create_unpacker_node() -> ProcessNode    |
| + create_calibrator_node() -> ProcessNode  |
| + create_full_workflow() -> Workflow         |
+----------------------------------------------+

Usage Example:
    detector = GRID11BDetector()
    adapter = DetectorNodeAdapter(detector)
    workflow = adapter.create_full_workflow()
```

---

## 8. Class Relationships Summary

### Composition Relationships
```
Workflow ◆────── Node (1:N)
Workflow ◆────── Edge (1:N)
Workflow ◆────── WorkflowConfig (1:1)
Workflow ◆────── ChunkConfig (1:1)
Node ◆────── NodeConfig (1:1)
Edge ◆────── EdgeConfig (1:1)
ExecutionContext ◆────── IWorkerPool (1:N)
ExecutionContext ◆────── IDataStore (1:N)
PipelineExecutor ◆────── InterStageQueue (1:N)
ProducerConsumerExecutor ◆────── InterStageQueue (1:1)
CheckpointManager ◆────── Checkpoint (1:N)
CheckpointManager ◆────── CheckpointConfig (1:1)
Monitor ◆────── Metric (1:N)
Monitor ◆────── Alert (1:N)
Monitor ◆────── AlertThreshold (1:N)
Monitor ◆────── WorkflowStats (1:1)
```

### Inheritance Relationships
```
Node <|── LoadNode, ProcessNode, ExportNode, FilterNode
ExportNode <|── FileExportNode, TSDBExportNode
Executor <|── PipelineExecutor, ProducerConsumerExecutor, StepByStepExecutor
IWorkerPool <|── CPUWorkerPool, GPUWorkerPool, DistributedWorkerPool
IDataStore <|── TimeSeriesStore, FileStore, InMemoryStore
IScheduler <|── DAGScheduler, PriorityScheduler
Detector <|── GRID11BDetector, GRIDGroundDetector
```

### Association Relationships
```
Edge ────── Node (N:1) source
Edge ────── Node (N:1) target
DetectorNodeAdapter ────── Detector (1:1)
DetectorNodeAdapter ────── Workflow (creates)
Executor ────── Workflow (executes)
PipelineExecutor ────── ChunkConfig (uses)
```

---

## 9. Mermaid Diagram

```mermaid
classDiagram
    class Workflow {
        -name: str
        -nodes: Dict
        -edges: List
        +add_node(node)
        +connect(source, target, mode)
        +validate()
        +compile()
        +run()
    }
    
    class Node {
        <<abstract>>
        -name: str
        -operation: Callable
        +process(data)*
    }
    
    class LoadNode
    class ProcessNode
    class ExportNode
    class FilterNode
    
    class Edge {
        -source_node: Node
        -target_node: Node
        -mode: EdgeMode
        +send(data)
        +receive()
    }
    
    class PipelineExecutor {
        -chunk_size: int
        -max_in_flight: int
        -stage_queues: Dict
        +execute(workflow, input_data)
        +_run_stage(stage)
    }
    
    class ChunkConfig {
        -chunk_size: int
        -max_in_flight: int
        -adaptive: bool
        +validate()
    }
    
    class InterStageQueue {
        -maxsize: int
        -items: List
        +put(item)
        +get()
    }
    
    class IWorkerPool {
        <<interface>>
        +submit(func, data)
        +shutdown()
    }
    
    class CPUWorkerPool
    class GPUWorkerPool
    
    class Detector {
        <<abstract>>
        +extract_packets()*
        +unpack_packets()*
    }
    
    class GRID11BDetector
    
    class Executor {
        <<abstract>>
        +execute(workflow, input_data)*
        +stop()*
        +isRunning()*
        +name()*
    }
    
    class PipelineExecutor {
        -chunk_size: int
        -max_in_flight: int
        -stage_queues: Dict
        +execute(workflow, input_data)
        +name() "PipelineExecutor"
    }
    
    class ProducerConsumerExecutor {
        -buffer_size: int
        -num_consumers: int
        +execute(workflow, input_data)
        +name() "ProducerConsumerExecutor"
    }
    
    class StepByStepExecutor {
        +execute(workflow, input_data)
        +name() "StepByStepExecutor"
    }
    
    class ChunkConfig {
        -chunk_size: int
        -max_in_flight: int
        -adaptive: bool
        +validate()
    }
    
    class InterStageQueue {
        -maxsize: int
        -items: List
        +put(item)
        +get()
    }
    
    class DetectorNodeAdapter {
        -detector: Detector
        +create_full_pipeline()
    }
    
    class CheckpointConfig {
        -checkpointDir: string
        -intervalMs: size_t
        -maxCheckpoints: size_t
        -enabled: bool
        +setCheckpointDir(dir)
        +setInterval(ms)
        +setEnabled(enable)
    }
    
    class Checkpoint {
        -id: string
        -timestamp: time_point
        -workflowState: WorkflowState
        -nodeStates: map
        +getTimestampStr()
    }
    
    class CheckpointManager {
        -config: CheckpointConfig
        -checkpoints: vector
        +createCheckpoint(workflow)
        +saveCheckpoint(checkpoint, filepath)
        +loadCheckpoint(filepath)
        +getLatestCheckpoint()
        +shouldCheckpoint()
    }
    
    class Monitor {
        -running: atomic_bool
        -totalProcessed: atomic_size_t
        -metrics: map
        -alerts: vector
        +start()
        +stop()
        +recordMetric(name, value)
        +recordItemProcessed()
        +recordError(errorType)
        +recordLatency(latencyMs)
        +triggerAlert(name, message)
        +getStats()
    }
    
    class IWorkerPool {
        <<interface>>
        +submit(func, data)
        +shutdown()
    }
    
    class CPUWorkerPool
    class GPUWorkerPool
    
    class Detector {
        <<abstract>>
        +extract_packets()*
        +unpack_packets()*
    }
    
    Workflow "1" *-- "*" Node
    Workflow "1" *-- "*" Edge
    Workflow "1" *-- "1" ChunkConfig
    Node <|-- LoadNode
    Node <|-- ProcessNode
    Node <|-- ExportNode
    Node <|-- FilterNode
    Executor <|-- PipelineExecutor
    Executor <|-- ProducerConsumerExecutor
    Executor <|-- StepByStepExecutor
    IWorkerPool <|.. CPUWorkerPool
    IWorkerPool <|.. GPUWorkerPool
    Detector <|-- GRID11BDetector
    DetectorNodeAdapter --> Detector
    DetectorNodeAdapter ..> Workflow : creates
    Executor --> Workflow : executes
    PipelineExecutor --> ChunkConfig : uses
    PipelineExecutor "1" *-- "*" InterStageQueue
    CheckpointManager "1" *-- "*" Checkpoint
    CheckpointManager "1" *-- "1" CheckpointConfig
    CheckpointManager --> Workflow : monitors
    Monitor --> Workflow : monitors
```

---

## 10. Summary

This UML documentation provides a comprehensive view of the new GRID Pre-Pipeline architecture:

1. **User-Facing API**: Workflow, Node (Load/Process/Export/Filter), Edge, Config classes
2. **Middleware Layer**: CheckpointManager, Monitor, Compiler, Scheduler classes
3. **Executor Hierarchy**: Abstract Executor base with PipelineExecutor, ProducerConsumerExecutor, StepByStepExecutor
4. **Pipeline Parallelism**: PipelineExecutor with ChunkConfig, InterStageQueue for chunk-by-chunk processing
5. **Execution Engine**: Worker pools (CPU/GPU/Distributed), Data stores, Execution context
6. **Detector Integration**: Adapter pattern to preserve existing detector implementations

**Key Naming:**
- **Workflow**: The dataflow graph defining processing logic
- **Executor**: Abstract base class for all executors
- **PipelineExecutor**: Runs workflows with chunk-by-chunk pipeline parallelism
- **ProducerConsumerExecutor**: Runs workflows with producer-consumer pattern
- **StepByStepExecutor**: Runs workflows stage-by-stage sequentially

---

**Document Version**: 1.3
**Last Updated**: 2026-02-09
**Author**: GRID Pipeline Team
