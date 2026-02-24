/**
 * @file common.hpp
 * @brief Common types and utilities for GRID Pipeline Framework
 */

#ifndef GRID_PIPELINE_COMMON_HPP
#define GRID_PIPELINE_COMMON_HPP

#include <string>
#include <vector>
#include <memory>
#include <functional>
#include <map>
#include <queue>
#include <mutex>
#include <condition_variable>
#include <future>
#include <stdexcept>
#include <any>

namespace grid {
namespace pipeline {

/**
 * @brief Edge transfer modes
 */
enum class EdgeMode {
    SYNC,       ///< Synchronous, blocking transfer
    ASYNC,      ///< Asynchronous, non-blocking transfer
    BATCH,      ///< Collect N items before transfer
    STREAM,     ///< Continuous real-time transfer
    BROADCAST   ///< Send to all connected nodes
};

/**
 * @brief Workflow execution state
 */
enum class WorkflowState {
    CREATED,
    COMPILED,
    RUNNING,
    PAUSED,
    STOPPED,
    FAILED
};

/**
 * @brief Backend types for processing
 */
enum class BackendType {
    CPU,
    GPU,
    DISTRIBUTED
};

/**
 * @brief Data batch - container for chunk of data
 * 
 * Supports flexible data types through std::any to enable
 * Python dictionaries, lists, and other complex structures.
 */
class DataBatch {
public:
    DataBatch() : id_(0), size_(0) {}
    
    // Constructor for numeric data (backward compatibility)
    DataBatch(size_t id, const std::vector<double>& data) 
        : id_(id), data_(data), size_(data.size()) {}
    
    // Constructor for flexible data (Python objects via std::any)
    DataBatch(size_t id, std::any data, size_t size = 0) 
        : id_(id), data_(std::move(data)), size_(size) {}
    
    size_t id() const { return id_; }
    
    // Get data as std::any (for flexible Python objects)
    const std::any& dataAny() const { return data_; }
    std::any& dataAny() { return data_; }
    
    // Get data as vector<double> (backward compatibility)
    const std::vector<double>& data() const {
        try {
            return std::any_cast<const std::vector<double>&>(data_);
        } catch (const std::bad_any_cast&) {
            static std::vector<double> empty;
            return empty;
        }
    }
    
    std::vector<double>& data() {
        try {
            return std::any_cast<std::vector<double>&>(data_);
        } catch (const std::bad_any_cast&) {
            static std::vector<double> empty;
            return empty;
        }
    }
    
    size_t size() const { return size_; }
    bool empty() const { 
        if (data_.has_value()) {
            if (data_.type() == typeid(std::vector<double>)) {
                return std::any_cast<const std::vector<double>&>(data_).empty();
            }
            return false;
        }
        return true;
    }
    
    void setData(const std::vector<double>& data) {
        data_ = data;
        size_ = data.size();
    }
    
    void setDataAny(std::any data, size_t size = 0) {
        data_ = std::move(data);
        size_ = size;
    }
    
private:
    size_t id_;
    std::any data_;  // Changed from std::vector<double> to std::any
    size_t size_;
};

/**
 * @brief Result of workflow validation
 */
struct ValidationResult {
    bool valid;
    std::string message;
    std::vector<std::string> warnings;
};

/**
 * @brief Result of workflow execution
 */
struct WorkflowResult {
    bool success;
    std::string message;
    size_t total_processed;
    double duration_seconds;
};

/**
 * @brief Exception for workflow errors
 */
class WorkflowException : public std::runtime_error {
public:
    explicit WorkflowException(const std::string& message) 
        : std::runtime_error(message) {}
};

} // namespace pipeline
} // namespace grid

#endif // GRID_PIPELINE_COMMON_HPP
