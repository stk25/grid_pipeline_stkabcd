/**
 * @file node.hpp
 * @brief Node classes for GRID Pipeline Framework
 */

#ifndef GRID_PIPELINE_NODE_HPP
#define GRID_PIPELINE_NODE_HPP

#include "common.hpp"
#include <string>
#include <vector>
#include <functional>
#include <memory>

namespace grid {
namespace pipeline {

// Forward declarations
class Edge;

/**
 * @brief Abstract base class for all workflow nodes
 */
class Node {
public:
    using ProcessFunc = std::function<DataBatch(const DataBatch&)>;
    using NodeCallback = std::function<void(const std::string&)>;
    
    Node(const std::string& name, int parallelism = 1, 
         BackendType backend = BackendType::CPU);
    virtual ~Node() = default;
    
    // Core operations
    virtual DataBatch process(const DataBatch& data) = 0;
    virtual bool validateInput(const DataBatch& data);
    virtual bool validateOutput(const DataBatch& data);
    
    // Lifecycle hooks
    virtual void onStart();
    virtual void onStop();
    
    // Callback registration
    void setOnStartCallback(NodeCallback callback);
    void setOnStopCallback(NodeCallback callback);
    
    // Getters
    const std::string& name() const { return name_; }
    int parallelism() const { return parallelism_; }
    BackendType backend() const { return backend_; }
    
    // Edge management
    void addInputEdge(std::shared_ptr<Edge> edge);
    void addOutputEdge(std::shared_ptr<Edge> edge);
    const std::vector<std::shared_ptr<Edge>>& inputEdges() const { return input_edges_; }
    const std::vector<std::shared_ptr<Edge>>& outputEdges() const { return output_edges_; }

protected:
    std::string name_;
    int parallelism_;
    BackendType backend_;
    std::vector<std::shared_ptr<Edge>> input_edges_;
    std::vector<std::shared_ptr<Edge>> output_edges_;
    NodeCallback on_start_callback_;
    NodeCallback on_stop_callback_;
};

/**
 * @brief Load node - reads/loads data from external sources
 */
class LoadNode : public Node {
public:
    LoadNode(const std::string& name, const std::string& source_type,
             const std::string& path_pattern = "");
    
    DataBatch process(const DataBatch& data) override;
    
    // Load-specific operations
    DataBatch read();
    void open();
    void close();
    
    const std::string& sourceType() const { return source_type_; }
    const std::string& pathPattern() const { return path_pattern_; }
    
private:
    std::string source_type_;
    std::string path_pattern_;
    bool is_open_;
};

/**
 * @brief Process node - applies processing/transformation to data
 */
class ProcessNode : public Node {
public:
    using ProcessFunc = std::function<DataBatch(const DataBatch&)>;
    
    ProcessNode(const std::string& name, ProcessFunc process_func,
                int batch_size = 1000);
    
    DataBatch process(const DataBatch& data) override;
    DataBatch transform(const DataBatch& data);
    
    void setProcessFunc(ProcessFunc func) { process_func_ = func; }
    int batchSize() const { return batch_size_; }
    
private:
    ProcessFunc process_func_;
    int batch_size_;
};

/**
 * @brief Filter node - filters data based on condition
 */
class FilterNode : public Node {
public:
    using FilterFunc = std::function<bool(const DataBatch&)>;
    
    FilterNode(const std::string& name, FilterFunc filter_func);
    
    DataBatch process(const DataBatch& data) override;
    bool filter(const DataBatch& data);
    
    void setFilterFunc(FilterFunc func) { filter_func_ = func; }
    
private:
    FilterFunc filter_func_;
};

/**
 * @brief Export node - writes/exports data to external destinations
 */
class ExportNode : public Node {
public:
    ExportNode(const std::string& name, const std::string& sink_type,
               const std::string& output_path = "");
    
    DataBatch process(const DataBatch& data) override;
    
    // Export-specific operations
    void write(const DataBatch& data);
    void flush();
    void close();
    
    const std::string& sinkType() const { return sink_type_; }
    const std::string& outputPath() const { return output_path_; }
    
private:
    std::string sink_type_;
    std::string output_path_;
    bool is_open_;
    std::vector<DataBatch> buffer_;
};

} // namespace pipeline
} // namespace grid

#endif // GRID_PIPELINE_NODE_HPP
