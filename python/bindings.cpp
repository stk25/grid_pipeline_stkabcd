/**
 * @file bindings.cpp
 * @brief Python bindings for GRID Pipeline Framework using pybind11
 * 
 * This file provides Python bindings for all major C++ classes in the
 * grid::pipeline namespace, enabling Python users to build and execute
 * data processing workflows.
 */

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include <pybind11/functional.h>
#include <pybind11/chrono.h>

#include <grid_pipeline.hpp>

namespace py = pybind11;
using namespace grid::pipeline;

// Trampoline class for Node to allow Python subclassing
class PyNode : public Node {
public:
    using Node::Node;
    
    DataBatch process(const DataBatch& data) override {
        PYBIND11_OVERRIDE_PURE(
            DataBatch,      // Return type
            Node,           // Parent class
            process,        // Name of function in C++
            data            // Argument(s)
        );
    }
    
    bool validateInput(const DataBatch& data) override {
        PYBIND11_OVERRIDE(
            bool,
            Node,
            validateInput,
            data
        );
    }
    
    bool validateOutput(const DataBatch& data) override {
        PYBIND11_OVERRIDE(
            bool,
            Node,
            validateOutput,
            data
        );
    }
    
    void onStart() override {
        PYBIND11_OVERRIDE(void, Node, onStart);
    }
    
    void onStop() override {
        PYBIND11_OVERRIDE(void, Node, onStop);
    }
};

// Trampoline class for Executor to allow Python subclassing
class PyExecutor : public Executor {
public:
    using Executor::Executor;
    
    WorkflowResult execute(Workflow& workflow, 
                           const std::any& input_data) override {
        // Convert std::any to py::object if it contains one
        py::object py_data;
        try {
            py_data = std::any_cast<py::object>(input_data);
        } catch (const std::bad_any_cast&) {
            // If not a py::object, try to handle as vector<double>
            try {
                const auto& vec = std::any_cast<const std::vector<double>&>(input_data);
                py_data = py::cast(vec);
            } catch (const std::bad_any_cast&) {
                throw std::runtime_error("Unsupported input data type");
            }
        }
        
        PYBIND11_OVERRIDE_PURE(
            WorkflowResult,
            Executor,
            execute,
            workflow,
            py_data
        );
    }
    
    void stop() override {
        PYBIND11_OVERRIDE_PURE(void, Executor, stop);
    }
    
    bool isRunning() const override {
        PYBIND11_OVERRIDE_PURE(bool, Executor, isRunning);
    }
    
    std::string name() const override {
        PYBIND11_OVERRIDE_PURE(std::string, Executor, name);
    }
};

PYBIND11_MODULE(_grid_pipeline, m) {
    m.doc() = R"pbdoc(
        GRID Pipeline Framework - Python Bindings
        -----------------------------------------

        A dataflow-based programming framework for scientific data processing
        with high-performance pipeline parallelism.

        .. currentmodule:: grid_pipeline

        .. autosummary::
           :toctree: _generate

           EdgeMode
           WorkflowState
           BackendType
           DataBatch
           Node
           LoadNode
           ProcessNode
           FilterNode
           ExportNode
           EdgeConfig
           Edge
           Workflow
           Executor
           PipelineExecutor
           ProducerConsumerExecutor
           StepByStepExecutor
           CheckpointConfig
           CheckpointManager
           Monitor
    )pbdoc";

    // ========================================================================
    // Enums
    // ========================================================================
    
    py::enum_<EdgeMode>(m, "EdgeMode", "Edge transfer modes")
        .value("SYNC", EdgeMode::SYNC, "Synchronous, blocking transfer")
        .value("ASYNC", EdgeMode::ASYNC, "Asynchronous, non-blocking transfer")
        .value("BATCH", EdgeMode::BATCH, "Collect N items before transfer")
        .value("STREAM", EdgeMode::STREAM, "Continuous real-time transfer")
        .value("BROADCAST", EdgeMode::BROADCAST, "Send to all connected nodes")
        .export_values();
    
    py::enum_<WorkflowState>(m, "WorkflowState", "Workflow execution state")
        .value("CREATED", WorkflowState::CREATED)
        .value("COMPILED", WorkflowState::COMPILED)
        .value("RUNNING", WorkflowState::RUNNING)
        .value("PAUSED", WorkflowState::PAUSED)
        .value("STOPPED", WorkflowState::STOPPED)
        .value("FAILED", WorkflowState::FAILED)
        .export_values();
    
    py::enum_<BackendType>(m, "BackendType", "Backend types for processing")
        .value("CPU", BackendType::CPU)
        .value("GPU", BackendType::GPU)
        .value("DISTRIBUTED", BackendType::DISTRIBUTED)
        .export_values();
    
    py::enum_<MetricType>(m, "MetricType", "Types of metrics that can be collected")
        .value("COUNTER", MetricType::COUNTER, "Incrementing counter")
        .value("GAUGE", MetricType::GAUGE, "Point-in-time value")
        .value("HISTOGRAM", MetricType::HISTOGRAM, "Distribution of values")
        .value("TIMER", MetricType::TIMER, "Duration measurements")
        .export_values();
    
    py::enum_<AlertSeverity>(m, "AlertSeverity", "Alert severity levels")
        .value("INFO", AlertSeverity::INFO)
        .value("WARNING", AlertSeverity::WARNING)
        .value("ERROR", AlertSeverity::ERROR)
        .value("CRITICAL", AlertSeverity::CRITICAL)
        .export_values();

    // ========================================================================
    // DataBatch
    // ========================================================================
    
    py::class_<DataBatch>(m, "DataBatch", "Container for a chunk of data")
        .def(py::init<>(), "Create an empty DataBatch")
        .def(py::init<size_t, const std::vector<double>&>(),
             py::arg("id"), py::arg("data"),
             "Create a DataBatch with an ID and numeric data")
        .def(py::init([](size_t id, py::object data) {
            // Create DataBatch with Python object
            size_t size = 0;
            if (py::isinstance<py::list>(data)) {
                size = py::len(data);
            } else if (py::isinstance<py::tuple>(data)) {
                size = py::len(data);
            }
            return new DataBatch(id, std::any(data), size);
        }), py::arg("id"), py::arg("data"),
        "Create a DataBatch with an ID and flexible Python data")
        .def_property_readonly("id", &DataBatch::id, "Get the batch ID")
        .def_property("data", 
            [](DataBatch& self) -> py::object {
                // Try to get as Python object first
                try {
                    return std::any_cast<py::object>(self.dataAny());
                } catch (const std::bad_any_cast&) {
                    // Fall back to vector<double>
                    try {
                        const auto& vec = std::any_cast<const std::vector<double>&>(self.dataAny());
                        return py::cast(vec);
                    } catch (const std::bad_any_cast&) {
                        return py::list();
                    }
                }
            },
            [](DataBatch& self, py::object data) {
                // Check if it's a list of numbers (backward compatibility)
                if (py::isinstance<py::list>(data) || py::isinstance<py::tuple>(data)) {
                    try {
                        auto vec = data.cast<std::vector<double>>();
                        self.setData(vec);
                        return;
                    } catch (const py::cast_error&) {
                        // Not a numeric list, store as Python object
                    }
                }
                // Store as Python object
                size_t size = 0;
                if (py::isinstance<py::list>(data)) {
                    size = py::len(data);
                } else if (py::isinstance<py::tuple>(data)) {
                    size = py::len(data);
                }
                self.setDataAny(std::any(data), size);
            },
            "Get/set the data (supports flexible Python objects)")
        .def_property_readonly("size", &DataBatch::size, "Get the number of elements")
        .def_property_readonly("empty", &DataBatch::empty, "Check if the batch is empty")
        .def("set_data", [](DataBatch& self, py::object data) {
            // Same as property setter
            if (py::isinstance<py::list>(data) || py::isinstance<py::tuple>(data)) {
                try {
                    auto vec = data.cast<std::vector<double>>();
                    self.setData(vec);
                    return;
                } catch (const py::cast_error&) {
                    // Not a numeric list
                }
            }
            size_t size = 0;
            if (py::isinstance<py::list>(data)) {
                size = py::len(data);
            } else if (py::isinstance<py::tuple>(data)) {
                size = py::len(data);
            }
            self.setDataAny(std::any(data), size);
        }, py::arg("data"), "Set the data")
        .def("__len__", &DataBatch::size)
        .def("__repr__", [](const DataBatch& b) {
            return "<DataBatch id=" + std::to_string(b.id()) + 
                   " size=" + std::to_string(b.size()) + ">";
        });

    // ========================================================================
    // ValidationResult and WorkflowResult
    // ========================================================================
    
    py::class_<ValidationResult>(m, "ValidationResult", "Result of workflow validation")
        .def(py::init<>())
        .def_readwrite("valid", &ValidationResult::valid, "Whether validation passed")
        .def_readwrite("message", &ValidationResult::message, "Validation message")
        .def_readwrite("warnings", &ValidationResult::warnings, "List of warnings")
        .def("__repr__", [](const ValidationResult& r) {
            return "<ValidationResult valid=" + std::string(r.valid ? "True" : "False") +
                   " message='" + r.message + "'>";
        })
        .def("__bool__", [](const ValidationResult& r) { return r.valid; });
    
    py::class_<WorkflowResult>(m, "WorkflowResult", "Result of workflow execution")
        .def(py::init<>())
        .def_readwrite("success", &WorkflowResult::success, "Whether execution succeeded")
        .def_readwrite("message", &WorkflowResult::message, "Execution message")
        .def_readwrite("total_processed", &WorkflowResult::total_processed, 
                      "Total items processed")
        .def_readwrite("duration_seconds", &WorkflowResult::duration_seconds, 
                      "Execution duration in seconds")
        .def("__repr__", [](const WorkflowResult& r) {
            return "<WorkflowResult success=" + std::string(r.success ? "True" : "False") +
                   " total_processed=" + std::to_string(r.total_processed) +
                   " duration=" + std::to_string(r.duration_seconds) + "s>";
        })
        .def("__bool__", [](const WorkflowResult& r) { return r.success; });

    // ========================================================================
    // WorkflowException
    // ========================================================================
    
    py::register_exception<WorkflowException>(m, "WorkflowException");

    // ========================================================================
    // Node classes
    // ========================================================================
    
    py::class_<Node, PyNode, std::shared_ptr<Node>>(m, "Node", 
        "Abstract base class for all workflow nodes")
        .def(py::init<const std::string&, int, BackendType>(),
             py::arg("name"),
             py::arg("parallelism") = 1,
             py::arg("backend") = BackendType::CPU,
             "Create a Node with name, parallelism, and backend type")
        .def("process", &Node::process, py::arg("data"),
             "Process a data batch (must be overridden)")
        .def("validate_input", &Node::validateInput, py::arg("data"),
             "Validate input data")
        .def("validate_output", &Node::validateOutput, py::arg("data"),
             "Validate output data")
        .def("on_start", &Node::onStart, "Called when node starts")
        .def("on_stop", &Node::onStop, "Called when node stops")
        .def("set_on_start_callback", &Node::setOnStartCallback, py::arg("callback"),
             "Set callback to be called when node starts")
        .def("set_on_stop_callback", &Node::setOnStopCallback, py::arg("callback"),
             "Set callback to be called when node stops")
        .def_property_readonly("name", &Node::name, "Get the node name")
        .def_property_readonly("parallelism", &Node::parallelism, 
                              "Get the parallelism level")
        .def_property_readonly("backend", &Node::backend, "Get the backend type")
        .def_property_readonly("input_edges", &Node::inputEdges, 
                              "Get input edges")
        .def_property_readonly("output_edges", &Node::outputEdges, 
                              "Get output edges")
        .def("__repr__", [](const Node& n) {
            return "<Node name='" + n.name() + "'>";
        });
    
    py::class_<LoadNode, Node, std::shared_ptr<LoadNode>>(m, "LoadNode",
        "Load node - reads/loads data from external sources")
        .def(py::init<const std::string&, const std::string&, const std::string&>(),
             py::arg("name"),
             py::arg("source_type"),
             py::arg("path_pattern") = "",
             "Create a LoadNode with name, source type, and path pattern")
        .def("process", &LoadNode::process, py::arg("data"))
        .def("read", &LoadNode::read, "Read data from the source")
        .def("open", &LoadNode::open, "Open the data source")
        .def("close", &LoadNode::close, "Close the data source")
        .def_property_readonly("source_type", &LoadNode::sourceType, 
                              "Get the source type")
        .def_property_readonly("path_pattern", &LoadNode::pathPattern, 
                              "Get the path pattern")
        .def("__repr__", [](const LoadNode& n) {
            return "<LoadNode name='" + n.name() + 
                   "' source_type='" + n.sourceType() + "'>";
        });
    
    py::class_<ProcessNode, Node, std::shared_ptr<ProcessNode>>(m, "ProcessNode",
        "Process node - applies processing/transformation to data")
        .def(py::init<const std::string&, ProcessNode::ProcessFunc, int>(),
             py::arg("name"),
             py::arg("process_func"),
             py::arg("batch_size") = 1000,
             "Create a ProcessNode with name, processing function, and batch size")
        .def(py::init([](const std::string& name, py::object func, int batch_size) {
                 ProcessNode::ProcessFunc cpp_func = nullptr;
                 if (!func.is_none()) {
                     cpp_func = [func](const DataBatch& batch) -> DataBatch {
                         py::gil_scoped_acquire gil;
                         return func(batch).cast<DataBatch>();
                     };
                 }
                 return std::make_shared<ProcessNode>(name, cpp_func, batch_size);
             }),
             py::arg("name"),
             py::arg("process_func"),
             py::arg("batch_size") = 1000,
             "Create a ProcessNode with name, Python function, and batch size")
        .def("process", &ProcessNode::process, py::arg("data"))
        .def("transform", &ProcessNode::transform, py::arg("data"),
             "Transform data using the processing function")
        .def("set_process_func", &ProcessNode::setProcessFunc, py::arg("func"),
             "Set the processing function")
        .def_property_readonly("batch_size", &ProcessNode::batchSize, 
                              "Get the batch size")
        .def("__repr__", [](const ProcessNode& n) {
            return "<ProcessNode name='" + n.name() + 
                   "' batch_size=" + std::to_string(n.batchSize()) + ">";
        });
    
    py::class_<FilterNode, Node, std::shared_ptr<FilterNode>>(m, "FilterNode",
        "Filter node - filters data based on condition")
        .def(py::init<const std::string&, FilterNode::FilterFunc>(),
             py::arg("name"),
             py::arg("filter_func"),
             "Create a FilterNode with name and filter function")
        .def(py::init([](const std::string& name, py::object func) {
                 FilterNode::FilterFunc cpp_func = nullptr;
                 if (!func.is_none()) {
                     cpp_func = [func](const DataBatch& batch) -> bool {
                         py::gil_scoped_acquire gil;
                         return func(batch).cast<bool>();
                     };
                 }
                 return std::make_shared<FilterNode>(name, cpp_func);
             }),
             py::arg("name"),
             py::arg("filter_func"),
             "Create a FilterNode with name and Python filter function")
        .def("process", &FilterNode::process, py::arg("data"))
        .def("filter", &FilterNode::filter, py::arg("data"),
             "Test if data passes the filter")
        .def("set_filter_func", &FilterNode::setFilterFunc, py::arg("func"),
             "Set the filter function")
        .def("__repr__", [](const FilterNode& n) {
            return "<FilterNode name='" + n.name() + "'>";
        });
    
    py::class_<ExportNode, Node, std::shared_ptr<ExportNode>>(m, "ExportNode",
        "Export node - writes/exports data to external destinations")
        .def(py::init<const std::string&, const std::string&, const std::string&>(),
             py::arg("name"),
             py::arg("sink_type"),
             py::arg("output_path") = "",
             "Create an ExportNode with name, sink type, and output path")
        .def("process", &ExportNode::process, py::arg("data"))
        .def("write", &ExportNode::write, py::arg("data"),
             "Write data to the destination")
        .def("flush", &ExportNode::flush, "Flush buffered data")
        .def("close", &ExportNode::close, "Close the destination")
        .def_property_readonly("sink_type", &ExportNode::sinkType, 
                              "Get the sink type")
        .def_property_readonly("output_path", &ExportNode::outputPath, 
                              "Get the output path")
        .def("__repr__", [](const ExportNode& n) {
            return "<ExportNode name='" + n.name() + 
                   "' sink_type='" + n.sinkType() + "'>";
        });

    // ========================================================================
    // Edge classes
    // ========================================================================
    
    py::class_<EdgeConfig>(m, "EdgeConfig", "Configuration for edge behavior")
        .def(py::init<>())
        .def_readwrite("batch_size", &EdgeConfig::batch_size, 
                      "Number of items per batch")
        .def_readwrite("buffer_max_size", &EdgeConfig::buffer_max_size, 
                      "Maximum buffer size")
        .def_readwrite("timeout_ms", &EdgeConfig::timeout_ms, 
                      "Timeout in milliseconds")
        .def_readwrite("retry_count", &EdgeConfig::retry_count, 
                      "Number of retries")
        .def_readwrite("backpressure_threshold", &EdgeConfig::backpressure_threshold, 
                      "Backpressure threshold (0.0-1.0)")
        .def("__repr__", [](const EdgeConfig& c) {
            return "<EdgeConfig batch_size=" + std::to_string(c.batch_size) +
                   " buffer_max_size=" + std::to_string(c.buffer_max_size) + ">";
        });
    
    py::class_<DataBuffer>(m, "DataBuffer", "Thread-safe data buffer for edge")
        .def(py::init<size_t>(), py::arg("max_size") = 10000,
             "Create a DataBuffer with maximum size")
        .def("push", &DataBuffer::push, py::arg("batch"),
             "Push a batch into the buffer")
        .def("pop", &DataBuffer::pop, "Pop a batch from the buffer")
        .def("try_pop", [](DataBuffer& self, int timeout_ms) -> py::object {
            DataBatch batch;
            if (self.tryPop(batch, timeout_ms)) {
                return py::cast(batch);
            }
            return py::none();
        }, py::arg("timeout_ms") = 0,
        "Try to pop a batch with timeout. Returns batch or None if timeout.")
        .def_property_readonly("empty", &DataBuffer::empty, 
                              "Check if buffer is empty")
        .def_property_readonly("full", &DataBuffer::full, 
                              "Check if buffer is full")
        .def_property_readonly("size", &DataBuffer::size, 
                              "Get current buffer size")
        .def_property_readonly("max_size", &DataBuffer::maxSize, 
                              "Get maximum buffer size")
        .def("__len__", &DataBuffer::size);
    
    py::class_<Edge, std::shared_ptr<Edge>>(m, "Edge",
        "Edge connecting two nodes in the workflow")
        .def(py::init<const std::string&, std::shared_ptr<Node>, 
                      std::shared_ptr<Node>, EdgeMode, const EdgeConfig&>(),
             py::arg("id"),
             py::arg("source"),
             py::arg("target"),
             py::arg("mode") = EdgeMode::SYNC,
             py::arg("config") = EdgeConfig(),
             "Create an Edge connecting source to target node")
        .def("send", &Edge::send, py::arg("data"),
             "Send data through the edge")
        .def("receive", &Edge::receive,
             "Receive data from the edge")
        .def("receive_async", &Edge::receiveAsync,
             "Receive data asynchronously")
        .def("is_ready", &Edge::isReady, "Check if edge is ready")
        .def("get_buffer_size", &Edge::getBufferSize, 
             "Get current buffer size")
        .def_property_readonly("id", &Edge::id, "Get edge ID")
        .def_property_readonly("source_node", &Edge::sourceNode, 
                              "Get source node")
        .def_property_readonly("target_node", &Edge::targetNode, 
                              "Get target node")
        .def_property_readonly("mode", &Edge::mode, "Get edge mode")
        .def_property_readonly("config", &Edge::config, "Get edge configuration")
        .def("__repr__", [](const Edge& e) {
            return "<Edge id='" + e.id() + "'>";
        });

    // ========================================================================
    // Workflow classes
    // ========================================================================
    
    py::class_<ChunkConfig>(m, "ChunkConfig", 
                            "Configuration for chunk-based processing")
        .def(py::init<>())
        .def_readwrite("chunk_size", &ChunkConfig::chunk_size, 
                      "Size of each chunk")
        .def_readwrite("max_in_flight", &ChunkConfig::max_in_flight, 
                      "Maximum chunks in flight")
        .def_readwrite("backpressure_threshold", &ChunkConfig::backpressure_threshold, 
                      "Backpressure threshold")
        .def_readwrite("adaptive", &ChunkConfig::adaptive, 
                      "Enable adaptive chunking")
        .def("validate", &ChunkConfig::validate, 
             "Validate the configuration");
    
    py::class_<WorkflowConfig>(m, "WorkflowConfig", 
                               "Configuration for workflow behavior")
        .def(py::init<>())
        .def_readwrite("execution_mode", &WorkflowConfig::execution_mode, 
                      "Execution mode ('sequential' or 'parallel')")
        .def_readwrite("optimization_level", &WorkflowConfig::optimization_level, 
                      "Optimization level")
        .def_readwrite("checkpoint_enabled", &WorkflowConfig::checkpoint_enabled, 
                      "Enable checkpointing")
        .def_readwrite("checkpoint_dir", &WorkflowConfig::checkpoint_dir, 
                      "Checkpoint directory")
        .def_readwrite("metrics_enabled", &WorkflowConfig::metrics_enabled, 
                      "Enable metrics collection")
        .def_readwrite("chunk_config", &WorkflowConfig::chunk_config, 
                      "Chunk configuration");
    
    py::class_<ExecutionPlan>(m, "ExecutionPlan", 
                              "Execution plan generated by compiler")
        .def(py::init<>())
        .def("add_stage", &ExecutionPlan::addStage, py::arg("nodes"),
             "Add a stage with nodes")
        .def_property_readonly("stages", &ExecutionPlan::stages, 
                              "Get all stages")
        .def_property_readonly("num_stages", &ExecutionPlan::numStages, 
                              "Get number of stages")
        .def("__len__", &ExecutionPlan::numStages);
    
    py::class_<Workflow>(m, "Workflow", 
        "Main workflow class that manages the dataflow graph")
        .def(py::init<const std::string&, const WorkflowConfig&>(),
             py::arg("name"),
             py::arg("config") = WorkflowConfig(),
             "Create a Workflow with name and optional configuration")
        .def("add_node", &Workflow::addNode, py::arg("node"),
             "Add a node to the workflow")
        .def("get_node", &Workflow::getNode, py::arg("name"),
             "Get a node by name")
        .def_property_readonly("nodes", &Workflow::nodes, 
                              "Get all nodes")
        .def("connect", &Workflow::connect,
             py::arg("source_name"),
             py::arg("target_name"),
             py::arg("mode") = EdgeMode::SYNC,
             py::arg("config") = EdgeConfig(),
             "Connect two nodes with an edge")
        .def_property_readonly("edges", &Workflow::edges, "Get all edges")
        .def("validate", &Workflow::validate, 
             "Validate the workflow")
        .def("compile", &Workflow::compile, 
             py::arg("optimization_level") = 1,
             "Compile the workflow")
        .def("run", &Workflow::run, 
             py::call_guard<py::gil_scoped_release>(),
             "Run the workflow")
        .def("stop", &Workflow::stop, "Stop the workflow")
        .def("pause", &Workflow::pause, "Pause the workflow")
        .def("resume", &Workflow::resume, "Resume the workflow")
        .def("configure", &Workflow::configure, py::arg("config"),
             "Set workflow configuration")
        .def("set_chunk_config", &Workflow::setChunkConfig, py::arg("config"),
             "Set chunk configuration")
        .def("enable_timing", &Workflow::enableTiming, py::arg("enable") = true,
             "Enable or disable node-level timing")
        .def("get_timing_monitor", &Workflow::getTimingMonitor,
             "Get the timing monitor")
        .def_property_readonly("name", &Workflow::name, "Get workflow name")
        .def_property_readonly("state", &Workflow::state, "Get workflow state")
        .def_property_readonly("config", &Workflow::config, 
                              "Get workflow configuration")
        .def("__repr__", [](const Workflow& w) {
            return "<Workflow name='" + w.name() + "'>";
        });

    // ========================================================================
    // Executor classes
    // ========================================================================
    
    py::class_<InterStageQueue>(m, "InterStageQueue", 
        "Thread-safe queue for inter-stage communication")
        .def(py::init<size_t>(), py::arg("max_size") = 100)
        .def("put", &InterStageQueue::put, py::arg("item"))
        .def("get", &InterStageQueue::get)
        .def("try_get", [](InterStageQueue& self, int timeout_ms) -> py::object {
            std::pair<size_t, DataBatch> item;
            if (self.tryGet(item, timeout_ms)) {
                return py::cast(item);
            }
            return py::none();
        }, py::arg("timeout_ms") = 0,
        "Try to get an item with timeout. Returns item or None if timeout.")
        .def("is_full", &InterStageQueue::isFull)
        .def("is_empty", &InterStageQueue::isEmpty)
        .def_property_readonly("size", &InterStageQueue::size)
        .def("close", &InterStageQueue::close)
        .def("is_closed", &InterStageQueue::isClosed)
        .def("__len__", &InterStageQueue::size);
    
    py::class_<Executor, PyExecutor>(m, "Executor",
        "Abstract base class for workflow executors")
        .def(py::init<>())
        .def("execute", [](Executor& self, Workflow& workflow, py::object input_data) -> WorkflowResult {
            // Convert py::object to std::any
            return self.execute(workflow, std::any(input_data));
        },
             py::arg("workflow"), py::arg("input_data"),
             py::call_guard<py::gil_scoped_release>(),
             "Execute workflow with input data")
        .def("stop", &Executor::stop, "Stop execution")
        .def("is_running", &Executor::isRunning, "Check if executor is running")
        .def_property_readonly("name", &Executor::name, "Get executor name");
    
    py::class_<PipelineExecutor, Executor>(m, "PipelineExecutor",
        "Executor with chunk-by-chunk pipeline processing")
        .def(py::init<size_t, int>(),
             py::arg("chunk_size") = 10000,
             py::arg("max_in_flight") = 4,
             "Create PipelineExecutor with chunk size and max in-flight")
        .def("execute", [](PipelineExecutor& self, Workflow& workflow, py::object input_data) -> WorkflowResult {
            return self.execute(workflow, std::any(input_data));
        },
             py::arg("workflow"), py::arg("input_data"),
             py::call_guard<py::gil_scoped_release>(),
             "Execute workflow with pipeline parallelism")
        .def("stop", &PipelineExecutor::stop)
        .def("is_running", &PipelineExecutor::isRunning)
        .def_property_readonly("name", &PipelineExecutor::name)
        .def("set_chunk_size", &PipelineExecutor::setChunkSize, 
             py::arg("size"), "Set chunk size")
        .def("set_max_in_flight", &PipelineExecutor::setMaxInFlight, 
             py::arg("max"), "Set max chunks in flight")
        .def_property_readonly("chunk_size", &PipelineExecutor::chunkSize, 
                              "Get chunk size")
        .def_property_readonly("max_in_flight", &PipelineExecutor::maxInFlight, 
                              "Get max in-flight")
        .def("create_chunks", [](PipelineExecutor& self, py::object data) {
            return self.createChunks(std::any(data));
        }, py::arg("data"),
             "Create chunks from input data")
        .def("__repr__", [](const PipelineExecutor& e) {
            return "<PipelineExecutor chunk_size=" + 
                   std::to_string(e.chunkSize()) + 
                   " max_in_flight=" + std::to_string(e.maxInFlight()) + ">";
        });
    
    py::class_<ProducerConsumerExecutor, Executor>(m, "ProducerConsumerExecutor",
        "Executor using producer-consumer pattern with backpressure")
        .def(py::init<size_t, int>(),
             py::arg("buffer_size") = 1000,
             py::arg("num_consumers") = 4,
             "Create ProducerConsumerExecutor")
        .def("execute", [](ProducerConsumerExecutor& self, Workflow& workflow, py::object input_data) -> WorkflowResult {
            return self.execute(workflow, std::any(input_data));
        },
             py::arg("workflow"), py::arg("input_data"),
             py::call_guard<py::gil_scoped_release>())
        .def("stop", &ProducerConsumerExecutor::stop)
        .def("is_running", &ProducerConsumerExecutor::isRunning)
        .def_property_readonly("name", &ProducerConsumerExecutor::name)
        .def("set_buffer_size", &ProducerConsumerExecutor::setBufferSize, 
             py::arg("size"))
        .def("set_num_consumers", &ProducerConsumerExecutor::setNumConsumers, 
             py::arg("num"))
        .def_property_readonly("buffer_size", &ProducerConsumerExecutor::bufferSize)
        .def_property_readonly("num_consumers", &ProducerConsumerExecutor::numConsumers)
        .def("__repr__", [](const ProducerConsumerExecutor& e) {
            return "<ProducerConsumerExecutor buffer_size=" + 
                   std::to_string(e.bufferSize()) + 
                   " num_consumers=" + std::to_string(e.numConsumers()) + ">";
        });
    
    py::class_<StepByStepExecutor, Executor>(m, "StepByStepExecutor",
        "Executor that processes workflow step-by-step")
        .def(py::init<>(), "Create StepByStepExecutor")
        .def("execute", [](StepByStepExecutor& self, Workflow& workflow, py::object input_data) -> WorkflowResult {
            return self.execute(workflow, std::any(input_data));
        },
             py::arg("workflow"), py::arg("input_data"))
        // NOTE: No py::call_guard<py::gil_scoped_release>() here because StepByStepExecutor
        // calls Python ProcessNode functions sequentially and needs the GIL held
        .def("stop", &StepByStepExecutor::stop)
        .def("is_running", &StepByStepExecutor::isRunning)
        .def_property_readonly("name", &StepByStepExecutor::name)
        .def("__repr__", [](const StepByStepExecutor&) {
            return "<StepByStepExecutor>";
        });

    // ========================================================================
    // Checkpoint classes
    // ========================================================================
    
    py::class_<CheckpointConfig>(m, "CheckpointConfig",
        "Configuration for checkpoint behavior")
        .def(py::init<>())
        .def_readwrite("checkpoint_dir", &CheckpointConfig::checkpointDir,
                      "Directory to store checkpoints")
        .def_readwrite("interval_ms", &CheckpointConfig::intervalMs,
                      "Checkpoint interval in milliseconds")
        .def_readwrite("max_checkpoints", &CheckpointConfig::maxCheckpoints,
                      "Maximum number of checkpoints to keep")
        .def_readwrite("enabled", &CheckpointConfig::enabled,
                      "Whether checkpointing is enabled")
        .def_readwrite("compress_data", &CheckpointConfig::compressData,
                      "Whether to compress checkpoint data")
        .def("set_checkpoint_dir", &CheckpointConfig::setCheckpointDir,
             py::arg("dir"), py::return_value_policy::reference)
        .def("set_interval", &CheckpointConfig::setInterval,
             py::arg("ms"), py::return_value_policy::reference)
        .def("set_max_checkpoints", &CheckpointConfig::setMaxCheckpoints,
             py::arg("max"), py::return_value_policy::reference)
        .def("set_enabled", &CheckpointConfig::setEnabled,
             py::arg("enable"), py::return_value_policy::reference);
    
    py::class_<Checkpoint>(m, "Checkpoint", "Represents a saved checkpoint")
        .def(py::init<>())
        .def_readwrite("id", &Checkpoint::id, "Unique checkpoint identifier")
        .def_readwrite("timestamp", &Checkpoint::timestamp,
                      "When checkpoint was created")
        .def_readwrite("workflow_state", &Checkpoint::workflowState,
                      "State of the workflow")
        .def_readwrite("node_states", &Checkpoint::nodeStates,
                      "Per-node state data")
        .def_readwrite("processed_counts", &Checkpoint::processedCounts,
                      "Items processed per node")
        .def_readwrite("metadata", &Checkpoint::metadata, "Optional metadata")
        .def("get_timestamp_str", &Checkpoint::getTimestampStr,
             "Get timestamp as string")
        .def("__repr__", [](const Checkpoint& c) {
            return "<Checkpoint id='" + c.id + "'>";
        });
    
    py::class_<CheckpointManager>(m, "CheckpointManager",
        "Manages workflow checkpointing for fault tolerance")
        .def(py::init<const CheckpointConfig&>(),
             py::arg("config") = CheckpointConfig())
        .def("create_checkpoint", &CheckpointManager::createCheckpoint,
             py::arg("workflow"), "Create a checkpoint of workflow state")
        .def("save_checkpoint", &CheckpointManager::saveCheckpoint,
             py::arg("checkpoint"), py::arg("filepath"),
             "Save checkpoint to file")
        .def("load_checkpoint", &CheckpointManager::loadCheckpoint,
             py::arg("filepath"), "Load checkpoint from file")
        .def("restore_from_checkpoint", &CheckpointManager::restoreFromCheckpoint,
             py::arg("workflow"), py::arg("checkpoint"),
             "Restore workflow from checkpoint")
        .def("get_latest_checkpoint", &CheckpointManager::getLatestCheckpoint,
             "Get the latest checkpoint")
        .def("get_checkpoints", &CheckpointManager::getCheckpoints,
             "Get all checkpoints")
        .def("should_checkpoint", &CheckpointManager::shouldCheckpoint,
             "Check if it's time for a new checkpoint")
        .def("get_checkpoint_count", &CheckpointManager::getCheckpointCount,
             "Get total checkpoints created")
        .def("get_config", &CheckpointManager::getConfig,
             "Get configuration")
        .def("on_checkpoint_created", &CheckpointManager::onCheckpointCreated,
             py::arg("callback"))
        .def("on_checkpoint_restored", &CheckpointManager::onCheckpointRestored,
             py::arg("callback"))
        .def("clear_checkpoints", &CheckpointManager::clearCheckpoints,
             "Clear all checkpoints");

    // ========================================================================
    // Monitor classes
    // ========================================================================
    
    py::class_<Metric>(m, "Metric", "A single metric value")
        .def(py::init<>())
        .def(py::init<const std::string&, MetricType, double>(),
             py::arg("name"), py::arg("type"), py::arg("value"))
        .def_readwrite("name", &Metric::name)
        .def_readwrite("type", &Metric::type)
        .def_readwrite("value", &Metric::value)
        .def_readwrite("timestamp", &Metric::timestamp)
        .def_readwrite("labels", &Metric::labels)
        .def("__repr__", [](const Metric& m) {
            return "<Metric name='" + m.name + 
                   "' value=" + std::to_string(m.value) + ">";
        });
    
    py::class_<Alert>(m, "Alert", "An alert triggered by monitoring conditions")
        .def(py::init<>())
        .def(py::init<const std::string&, const std::string&, AlertSeverity>(),
             py::arg("name"), py::arg("message"), py::arg("severity"))
        .def_readwrite("name", &Alert::name)
        .def_readwrite("message", &Alert::message)
        .def_readwrite("severity", &Alert::severity)
        .def_readwrite("timestamp", &Alert::timestamp)
        .def_readwrite("acknowledged", &Alert::acknowledged)
        .def("__repr__", [](const Alert& a) {
            return "<Alert name='" + a.name + "' message='" + a.message + "'>";
        });
    
    py::class_<AlertThreshold>(m, "AlertThreshold", 
        "Configuration for alert thresholds")
        .def(py::init<>())
        .def(py::init<const std::string&, double, double, double>(),
             py::arg("metric_name"),
             py::arg("warning"),
             py::arg("error"),
             py::arg("critical"))
        .def_readwrite("metric_name", &AlertThreshold::metricName)
        .def_readwrite("warning_threshold", &AlertThreshold::warningThreshold)
        .def_readwrite("error_threshold", &AlertThreshold::errorThreshold)
        .def_readwrite("critical_threshold", &AlertThreshold::criticalThreshold);
    
    py::class_<WorkflowStats>(m, "WorkflowStats", "Workflow execution statistics")
        .def(py::init<>())
        .def_readwrite("total_items_processed", &WorkflowStats::totalItemsProcessed)
        .def_readwrite("total_errors", &WorkflowStats::totalErrors)
        .def_readwrite("avg_latency_ms", &WorkflowStats::avgLatencyMs)
        .def_readwrite("max_latency_ms", &WorkflowStats::maxLatencyMs)
        .def_readwrite("min_latency_ms", &WorkflowStats::minLatencyMs)
        .def_readwrite("throughput_per_sec", &WorkflowStats::throughputPerSec)
        .def_readwrite("start_time", &WorkflowStats::startTime)
        .def_readwrite("last_update_time", &WorkflowStats::lastUpdateTime)
        .def("__repr__", [](const WorkflowStats& s) {
            return "<WorkflowStats processed=" + 
                   std::to_string(s.totalItemsProcessed) +
                   " throughput=" + std::to_string(s.throughputPerSec) + "/s>";
        });
    
    py::class_<Monitor>(m, "Monitor", 
        "Monitors workflow execution and collects metrics")
        .def(py::init<>())
        .def("start", &Monitor::start, "Start monitoring")
        .def("stop", &Monitor::stop, "Stop monitoring")
        .def("is_running", &Monitor::isRunning, "Check if monitoring is active")
        .def("record_metric", &Monitor::recordMetric,
             py::arg("name"), py::arg("value"),
             py::arg("type") = MetricType::GAUGE,
             "Record a metric value")
        .def("increment_counter", &Monitor::incrementCounter,
             py::arg("name"), py::arg("delta") = 1,
             "Increment a counter metric")
        .def("record_item_processed", &Monitor::recordItemProcessed,
             "Record an item processed")
        .def("record_error", &Monitor::recordError,
             py::arg("error_type") = "unknown",
             "Record an error")
        .def("record_latency", &Monitor::recordLatency,
             py::arg("latency_ms"), "Record latency")
        .def("get_metric", &Monitor::getMetric, py::arg("name"),
             "Get a metric value")
        .def("get_all_metrics", &Monitor::getAllMetrics,
             "Get all metrics")
        .def("set_threshold", &Monitor::setThreshold, py::arg("threshold"),
             "Set an alert threshold")
        .def("trigger_alert", &Monitor::triggerAlert,
             py::arg("name"), py::arg("message"),
             py::arg("severity") = AlertSeverity::WARNING,
             "Trigger an alert")
        .def("get_alerts", &Monitor::getAlerts, "Get all alerts")
        .def("get_active_alerts", &Monitor::getActiveAlerts,
             "Get unacknowledged alerts")
        .def("acknowledge_alert", &Monitor::acknowledgeAlert, py::arg("index"),
             "Acknowledge an alert")
        .def("get_stats", &Monitor::getStats, "Get workflow statistics")
        .def("get_total_processed", &Monitor::getTotalProcessed,
             "Get total items processed")
        .def("get_total_errors", &Monitor::getTotalErrors,
             "Get total errors")
        .def("on_start", &Monitor::onStart, py::arg("callback"))
        .def("on_stop", &Monitor::onStop, py::arg("callback"))
        .def("on_metric_recorded", &Monitor::onMetricRecorded, py::arg("callback"))
        .def("on_alert", &Monitor::onAlert, py::arg("callback"))
        .def("reset", &Monitor::reset, "Reset all metrics and stats")
        .def("__repr__", [](const Monitor& m) {
            return "<Monitor running=" + 
                   std::string(m.isRunning() ? "True" : "False") +
                   " processed=" + std::to_string(m.getTotalProcessed()) + ">";
        });

    // ========================================================================
    // TimingMonitor
    // ========================================================================
    
    py::class_<TimingMonitor, std::shared_ptr<TimingMonitor>>(m, "TimingMonitor",
        "Monitors and reports node-level execution timing")
        .def(py::init<>())
        .def("record_node_start", &TimingMonitor::recordNodeStart, py::arg("node_name"),
             "Record node start time")
        .def("record_node_stop", &TimingMonitor::recordNodeStop, py::arg("node_name"),
             "Record node stop time and calculate duration")
        .def("get_node_duration", &TimingMonitor::getNodeDuration, py::arg("node_name"),
             "Get duration for a specific node")
        .def("get_all_durations", &TimingMonitor::getAllDurations,
             "Get all node durations")
        .def("print_report", &TimingMonitor::printReport,
             "Print timing report to stdout")
        .def("set_enabled", &TimingMonitor::setEnabled, py::arg("enabled"),
             "Enable or disable timing")
        .def("is_enabled", &TimingMonitor::isEnabled,
             "Check if timing is enabled")
        .def("reset", &TimingMonitor::reset,
             "Reset all timing data")
        .def("__repr__", [](const TimingMonitor& tm) {
            return "<TimingMonitor enabled=" + 
                   std::string(tm.isEnabled() ? "True" : "False") + ">";
        });

    // ========================================================================
    // Module version
    // ========================================================================
    
    m.attr("__version__") = "1.0.0";
}
