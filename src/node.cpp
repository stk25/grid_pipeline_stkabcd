/**
 * @file node.cpp
 * @brief Implementation of Node classes
 */

#include "grid_pipeline/node.hpp"
#include "grid_pipeline/edge.hpp"
#include <iostream>
#include <algorithm>

namespace grid {
namespace pipeline {

// ============================================================================
// Node base class
// ============================================================================

Node::Node(const std::string& name, int parallelism, BackendType backend)
    : name_(name), parallelism_(parallelism), backend_(backend) {}

bool Node::validateInput(const DataBatch& data) {
    // Default implementation - accept all non-empty data
    return !data.empty();
}

bool Node::validateOutput(const DataBatch& data) {
    // Default implementation - accept all non-empty data
    return !data.empty();
}

void Node::onStart() {
    // Default implementation - placeholder
    // Override in subclasses for initialization logic
    if (on_start_callback_) {
        on_start_callback_(name_);
    }
}

void Node::onStop() {
    // Default implementation - placeholder
    // Override in subclasses for cleanup logic
    if (on_stop_callback_) {
        on_stop_callback_(name_);
    }
}

void Node::setOnStartCallback(NodeCallback callback) {
    on_start_callback_ = callback;
}

void Node::setOnStopCallback(NodeCallback callback) {
    on_stop_callback_ = callback;
}

void Node::addInputEdge(std::shared_ptr<Edge> edge) {
    input_edges_.push_back(edge);
}

void Node::addOutputEdge(std::shared_ptr<Edge> edge) {
    output_edges_.push_back(edge);
}

// ============================================================================
// LoadNode
// ============================================================================

LoadNode::LoadNode(const std::string& name, const std::string& source_type,
                   const std::string& path_pattern)
    : Node(name, 1, BackendType::CPU),
      source_type_(source_type),
      path_pattern_(path_pattern),
      is_open_(false) {}

DataBatch LoadNode::process(const DataBatch& /*data*/) {
    // Load nodes generate data, they don't process input
    return read();
}

DataBatch LoadNode::read() {
    // Placeholder implementation - generates sample data
    // In real implementation, this would read from file/stream
    if (!is_open_) {
        open();
    }
    
    std::vector<double> sample_data;
    for (int i = 0; i < 1000; ++i) {
        sample_data.push_back(static_cast<double>(i));
    }
    
    static size_t batch_id = 0;
    return DataBatch(batch_id++, sample_data);
}

void LoadNode::open() {
    // Placeholder - would open file/connection
    is_open_ = true;
    std::cout << "[LoadNode:" << name_ << "] Opened source: " 
              << source_type_ << std::endl;
}

void LoadNode::close() {
    // Placeholder - would close file/connection
    is_open_ = false;
    std::cout << "[LoadNode:" << name_ << "] Closed source" << std::endl;
}

// ============================================================================
// ProcessNode
// ============================================================================

ProcessNode::ProcessNode(const std::string& name, ProcessFunc process_func,
                         int batch_size)
    : Node(name, 1, BackendType::CPU),
      process_func_(process_func),
      batch_size_(batch_size) {}

DataBatch ProcessNode::process(const DataBatch& data) {
    return transform(data);
}

DataBatch ProcessNode::transform(const DataBatch& data) {
    if (process_func_) {
        return process_func_(data);
    }
    
    // Default pass-through behavior
    return data;
}

// ============================================================================
// FilterNode
// ============================================================================

FilterNode::FilterNode(const std::string& name, FilterFunc filter_func)
    : Node(name, 1, BackendType::CPU),
      filter_func_(filter_func) {}

DataBatch FilterNode::process(const DataBatch& data) {
    if (filter(data)) {
        return data;
    }
    // Return empty batch if filtered out
    return DataBatch();
}

bool FilterNode::filter(const DataBatch& data) {
    if (filter_func_) {
        return filter_func_(data);
    }
    // Default: accept all
    return true;
}

// ============================================================================
// ExportNode
// ============================================================================

ExportNode::ExportNode(const std::string& name, const std::string& sink_type,
                       const std::string& output_path)
    : Node(name, 1, BackendType::CPU),
      sink_type_(sink_type),
      output_path_(output_path),
      is_open_(false) {}

DataBatch ExportNode::process(const DataBatch& data) {
    write(data);
    return data;
}

void ExportNode::write(const DataBatch& data) {
    // Placeholder implementation - would write to file/database
    buffer_.push_back(data);
    std::cout << "[ExportNode:" << name_ << "] Wrote batch " << data.id() 
              << " with " << data.size() << " items" << std::endl;
}

void ExportNode::flush() {
    // Placeholder - would flush buffered data
    std::cout << "[ExportNode:" << name_ << "] Flushed " << buffer_.size() 
              << " batches" << std::endl;
    buffer_.clear();
}

void ExportNode::close() {
    flush();
    is_open_ = false;
    std::cout << "[ExportNode:" << name_ << "] Closed sink" << std::endl;
}

} // namespace pipeline
} // namespace grid
