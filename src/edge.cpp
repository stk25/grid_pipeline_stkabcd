/**
 * @file edge.cpp
 * @brief Implementation of Edge classes
 */

#include "grid_pipeline/edge.hpp"
#include <chrono>
#include <iostream>

namespace grid {
namespace pipeline {

// ============================================================================
// DataBuffer
// ============================================================================

DataBuffer::DataBuffer(size_t max_size) : max_size_(max_size) {}

void DataBuffer::push(const DataBatch& batch) {
    std::unique_lock<std::mutex> lock(mutex_);
    not_full_.wait(lock, [this]() { return queue_.size() < max_size_; });
    queue_.push(batch);
    lock.unlock();
    not_empty_.notify_one();
}

DataBatch DataBuffer::pop() {
    std::unique_lock<std::mutex> lock(mutex_);
    not_empty_.wait(lock, [this]() { return !queue_.empty(); });
    DataBatch batch = queue_.front();
    queue_.pop();
    lock.unlock();
    not_full_.notify_one();
    return batch;
}

bool DataBuffer::tryPop(DataBatch& batch, int timeout_ms) {
    std::unique_lock<std::mutex> lock(mutex_);
    if (timeout_ms > 0) {
        if (!not_empty_.wait_for(lock, std::chrono::milliseconds(timeout_ms),
                                  [this]() { return !queue_.empty(); })) {
            return false;
        }
    } else {
        if (queue_.empty()) {
            return false;
        }
    }
    batch = queue_.front();
    queue_.pop();
    lock.unlock();
    not_full_.notify_one();
    return true;
}

bool DataBuffer::empty() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return queue_.empty();
}

bool DataBuffer::full() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return queue_.size() >= max_size_;
}

size_t DataBuffer::size() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return queue_.size();
}

// ============================================================================
// Edge
// ============================================================================

Edge::Edge(const std::string& id,
           std::shared_ptr<Node> source,
           std::shared_ptr<Node> target,
           EdgeMode mode,
           const EdgeConfig& config)
    : id_(id),
      source_node_(source),
      target_node_(target),
      mode_(mode),
      config_(config),
      buffer_(config.buffer_max_size) {
    
    // Note: Edge registration with nodes is done by the caller (Workflow::connect)
    // to avoid shared_from_this complications in the constructor.
}

void Edge::send(const DataBatch& data) {
    switch (mode_) {
        case EdgeMode::SYNC:
            // Blocking send
            buffer_.push(data);
            break;
            
        case EdgeMode::ASYNC:
            // Non-blocking send with backpressure check
            if (!buffer_.full()) {
                buffer_.push(data);
            } else {
                // Apply backpressure - wait for space
                buffer_.push(data);
            }
            break;
            
        case EdgeMode::BATCH:
        case EdgeMode::STREAM:
        case EdgeMode::BROADCAST:
            // Placeholder - would implement specific logic
            buffer_.push(data);
            break;
    }
}

DataBatch Edge::receive() {
    return buffer_.pop();
}

std::future<DataBatch> Edge::receiveAsync() {
    return std::async(std::launch::async, [this]() {
        return buffer_.pop();
    });
}

bool Edge::isReady() const {
    return !buffer_.empty();
}

size_t Edge::getBufferSize() const {
    return buffer_.size();
}

} // namespace pipeline
} // namespace grid
