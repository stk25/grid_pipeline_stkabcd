/**
 * @file edge.hpp
 * @brief Edge classes for GRID Pipeline Framework
 */

#ifndef GRID_PIPELINE_EDGE_HPP
#define GRID_PIPELINE_EDGE_HPP

#include "common.hpp"
#include "node.hpp"
#include <string>
#include <memory>
#include <queue>
#include <mutex>
#include <condition_variable>
#include <future>

namespace grid {
namespace pipeline {

/**
 * @brief Configuration for edge behavior
 */
struct EdgeConfig {
    int batch_size = 1000;
    int buffer_max_size = 10000;
    int timeout_ms = 30000;
    int retry_count = 3;
    float backpressure_threshold = 0.8f;
};

/**
 * @brief Thread-safe data buffer for edge
 */
class DataBuffer {
public:
    explicit DataBuffer(size_t max_size = 10000);
    
    void push(const DataBatch& batch);
    DataBatch pop();
    bool tryPop(DataBatch& batch, int timeout_ms = 0);
    
    bool empty() const;
    bool full() const;
    size_t size() const;
    size_t maxSize() const { return max_size_; }
    
private:
    std::queue<DataBatch> queue_;
    size_t max_size_;
    mutable std::mutex mutex_;
    std::condition_variable not_empty_;
    std::condition_variable not_full_;
};

/**
 * @brief Edge connecting two nodes in the workflow
 */
class Edge {
public:
    Edge(const std::string& id, 
         std::shared_ptr<Node> source,
         std::shared_ptr<Node> target,
         EdgeMode mode = EdgeMode::SYNC,
         const EdgeConfig& config = EdgeConfig());
    
    // Data transfer operations
    void send(const DataBatch& data);
    DataBatch receive();
    std::future<DataBatch> receiveAsync();
    
    // Status checks
    bool isReady() const;
    size_t getBufferSize() const;
    
    // Getters
    const std::string& id() const { return id_; }
    std::shared_ptr<Node> sourceNode() const { return source_node_; }
    std::shared_ptr<Node> targetNode() const { return target_node_; }
    EdgeMode mode() const { return mode_; }
    const EdgeConfig& config() const { return config_; }
    
private:
    std::string id_;
    std::shared_ptr<Node> source_node_;
    std::shared_ptr<Node> target_node_;
    EdgeMode mode_;
    EdgeConfig config_;
    DataBuffer buffer_;
};

} // namespace pipeline
} // namespace grid

#endif // GRID_PIPELINE_EDGE_HPP
