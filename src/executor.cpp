/**
 * @file executor.cpp
 * @brief Implementation of workflow executors
 */

#include "grid_pipeline/executor.hpp"
#include <iostream>
#include <chrono>

namespace grid {
namespace pipeline {

// ============================================================================
// Executor (base class)
// ============================================================================

std::vector<DataBatch> Executor::createChunks(const std::any& data, 
                                               size_t chunk_size) {
    std::vector<DataBatch> chunks;
    size_t chunk_id = 0;
    
    // Try to handle as vector<double> for backward compatibility
    try {
        const auto& vec = std::any_cast<const std::vector<double>&>(data);
        for (size_t i = 0; i < vec.size(); i += chunk_size) {
            size_t end = std::min(i + chunk_size, vec.size());
            std::vector<double> chunk_data(vec.begin() + i, vec.begin() + end);
            chunks.emplace_back(chunk_id++, chunk_data);
        }
        return chunks;
    } catch (const std::bad_any_cast&) {
        // Not a vector<double>, treat as single item
    }
    
    // For Python objects or other types, just create a single batch
    chunks.emplace_back(chunk_id++, data, 1);
    return chunks;
}

// ============================================================================
// InterStageQueue
// ============================================================================

InterStageQueue::InterStageQueue(size_t max_size) 
    : max_size_(max_size), closed_(false) {}

void InterStageQueue::put(const std::pair<size_t, DataBatch>& item) {
    std::unique_lock<std::mutex> lock(mutex_);
    not_full_.wait(lock, [this]() { return items_.size() < max_size_ || closed_; });
    
    if (closed_) return;
    
    items_.push(item);
    lock.unlock();
    not_empty_.notify_one();
}

std::pair<size_t, DataBatch> InterStageQueue::get() {
    std::unique_lock<std::mutex> lock(mutex_);
    not_empty_.wait(lock, [this]() { return !items_.empty() || closed_; });
    
    if (items_.empty()) {
        return {0, DataBatch()};  // Return empty if closed and empty
    }
    
    auto item = items_.front();
    items_.pop();
    lock.unlock();
    not_full_.notify_one();
    return item;
}

bool InterStageQueue::tryGet(std::pair<size_t, DataBatch>& item, int timeout_ms) {
    std::unique_lock<std::mutex> lock(mutex_);
    
    if (timeout_ms > 0) {
        if (!not_empty_.wait_for(lock, std::chrono::milliseconds(timeout_ms),
                                  [this]() { return !items_.empty() || closed_; })) {
            return false;
        }
    }
    
    if (items_.empty()) {
        return false;
    }
    
    item = items_.front();
    items_.pop();
    lock.unlock();
    not_full_.notify_one();
    return true;
}

bool InterStageQueue::isFull() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return items_.size() >= max_size_;
}

bool InterStageQueue::isEmpty() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return items_.empty();
}

size_t InterStageQueue::size() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return items_.size();
}

void InterStageQueue::close() {
    {
        std::lock_guard<std::mutex> lock(mutex_);
        closed_ = true;
    }
    not_empty_.notify_all();
    not_full_.notify_all();
}

bool InterStageQueue::isClosed() const {
    return closed_.load();
}

// ============================================================================
// PipelineExecutor
// ============================================================================

PipelineExecutor::PipelineExecutor(size_t chunk_size, int max_in_flight)
    : chunk_size_(chunk_size),
      max_in_flight_(max_in_flight),
      running_(false),
      stop_requested_(false) {}

PipelineExecutor::~PipelineExecutor() {
    stop();
}

std::vector<DataBatch> PipelineExecutor::createChunks(const std::any& data) {
    return Executor::createChunks(data, chunk_size_);
}

void PipelineExecutor::runStage(std::shared_ptr<Node> node,
                                 InterStageQueue* input_queue,
                                 InterStageQueue* output_queue) {
    std::cout << "[PipelineExecutor] Stage '" << node->name() << "' started" << std::endl;
    
    while (!stop_requested_) {
        std::pair<size_t, DataBatch> item;
        
        // Try to get item with timeout
        if (!input_queue->tryGet(item, 100)) {
            if (input_queue->isClosed() && input_queue->isEmpty()) {
                break;  // No more items to process
            }
            continue;
        }
        
        // Process the chunk
        DataBatch result = node->process(item.second);
        
        // Send to next stage
        if (output_queue && !result.empty()) {
            output_queue->put({item.first, result});
        }
    }
    
    // Close output queue when done
    if (output_queue) {
        output_queue->close();
    }
    
    std::cout << "[PipelineExecutor] Stage '" << node->name() << "' completed" << std::endl;
}

void PipelineExecutor::emitResults(size_t chunk_id, const DataBatch& result) {
    std::cout << "[PipelineExecutor] Emitting result for chunk " << chunk_id 
              << " with " << result.size() << " items" << std::endl;
}

WorkflowResult PipelineExecutor::execute(Workflow& workflow,
                                          const std::any& input_data) {
    WorkflowResult result;
    result.success = false;
    result.total_processed = 0;
    
    auto start_time = std::chrono::high_resolution_clock::now();
    running_ = true;
    stop_requested_ = false;
    
    try {
        // Compile workflow if not already compiled
        auto plan = workflow.compile();
        
        // Create chunks from input data
        auto chunks = createChunks(input_data);
        
        // Get sorted nodes for execution
        auto stages = plan.stages();
        if (stages.empty()) {
            throw WorkflowException("No stages in execution plan");
        }
        
        // Create inter-stage queues
        stage_queues_.clear();
        for (size_t i = 0; i < stages.size(); ++i) {
            std::string queue_name = "queue_" + std::to_string(i);
            stage_queues_[queue_name] = std::make_unique<InterStageQueue>(max_in_flight_);
        }
        
        // Start stage threads
        stage_threads_.clear();
        for (size_t i = 0; i < stages.size(); ++i) {
            auto node = stages[i][0];  // Assuming one node per stage for simplicity
            
            InterStageQueue* input_q = stage_queues_["queue_" + std::to_string(i)].get();
            InterStageQueue* output_q = (i + 1 < stages.size()) 
                ? stage_queues_["queue_" + std::to_string(i + 1)].get() 
                : nullptr;
            
            stage_threads_.emplace_back(&PipelineExecutor::runStage, this, 
                                        node, input_q, output_q);
        }
        
        // Feed chunks into first stage
        auto* first_queue = stage_queues_["queue_0"].get();
        for (size_t i = 0; i < chunks.size(); ++i) {
            first_queue->put({chunks[i].id(), chunks[i]});
            result.total_processed += chunks[i].size();
        }
        first_queue->close();
        
        // Wait for all stages to complete
        for (auto& thread : stage_threads_) {
            if (thread.joinable()) {
                thread.join();
            }
        }
        
        result.success = true;
        result.message = "Pipeline execution completed";
        
    } catch (const std::exception& e) {
        result.message = std::string("Execution failed: ") + e.what();
        stop();
    }
    
    auto end_time = std::chrono::high_resolution_clock::now();
    result.duration_seconds = std::chrono::duration<double>(end_time - start_time).count();
    
    running_ = false;
    return result;
}

void PipelineExecutor::stop() {
    stop_requested_ = true;
    
    // Close all queues
    for (auto& pair : stage_queues_) {
        pair.second->close();
    }
    
    // Wait for threads
    for (auto& thread : stage_threads_) {
        if (thread.joinable()) {
            thread.join();
        }
    }
    
    running_ = false;
}

// ============================================================================
// ProducerConsumerExecutor
// ============================================================================

ProducerConsumerExecutor::ProducerConsumerExecutor(size_t buffer_size, int num_consumers)
    : buffer_size_(buffer_size),
      num_consumers_(num_consumers),
      running_(false),
      stop_requested_(false) {}

ProducerConsumerExecutor::~ProducerConsumerExecutor() {
    stop();
}

void ProducerConsumerExecutor::consumerLoop(Workflow& workflow) {
    auto plan = workflow.compile();
    auto stages = plan.stages();
    
    while (!stop_requested_) {
        std::pair<size_t, DataBatch> item;
        
        if (!work_queue_->tryGet(item, 100)) {
            if (work_queue_->isClosed() && work_queue_->isEmpty()) {
                break;
            }
            continue;
        }
        
        // Process through all stages sequentially
        DataBatch current = item.second;
        for (const auto& stage : stages) {
            if (stage.empty()) continue;
            auto node = stage[0];
            current = node->process(current);
        }
        
        // Store result
        {
            std::lock_guard<std::mutex> lock(result_mutex_);
            results_.push_back(current);
        }
    }
}

WorkflowResult ProducerConsumerExecutor::execute(Workflow& workflow,
                                                  const std::any& input_data) {
    WorkflowResult result;
    result.success = false;
    result.total_processed = 0;
    
    auto start_time = std::chrono::high_resolution_clock::now();
    running_ = true;
    stop_requested_ = false;
    results_.clear();
    
    try {
        // Create work queue
        work_queue_ = std::make_unique<InterStageQueue>(buffer_size_);
        
        // Start consumer threads
        consumer_threads_.clear();
        for (int i = 0; i < num_consumers_; ++i) {
            consumer_threads_.emplace_back(&ProducerConsumerExecutor::consumerLoop, 
                                           this, std::ref(workflow));
        }
        
        // Producer: feed data items
        size_t batch_id = 0;
        
        // Try to handle as vector<double> for backward compatibility
        try {
            const auto& vec = std::any_cast<const std::vector<double>&>(input_data);
            for (size_t i = 0; i < vec.size(); ++i) {
                std::vector<double> single_item = {vec[i]};
                DataBatch batch(batch_id++, single_item);
                work_queue_->put({batch_id, batch});
                result.total_processed++;
            }
        } catch (const std::bad_any_cast&) {
            // For Python objects or other types, treat as single item
            DataBatch batch(batch_id++, input_data, 1);
            work_queue_->put({batch_id, batch});
            result.total_processed = 1;
        }
        
        work_queue_->close();
        
        std::cout << "[ProducerConsumerExecutor] Producer finished, waiting for consumers" 
                  << std::endl;
        
        // Wait for consumers
        for (auto& thread : consumer_threads_) {
            if (thread.joinable()) {
                thread.join();
            }
        }
        
        result.success = true;
        result.message = "Producer-consumer execution completed";
        
    } catch (const std::exception& e) {
        result.message = std::string("Execution failed: ") + e.what();
        stop();
    }
    
    auto end_time = std::chrono::high_resolution_clock::now();
    result.duration_seconds = std::chrono::duration<double>(end_time - start_time).count();
    
    running_ = false;
    return result;
}

void ProducerConsumerExecutor::stop() {
    stop_requested_ = true;
    
    if (work_queue_) {
        work_queue_->close();
    }
    
    for (auto& thread : consumer_threads_) {
        if (thread.joinable()) {
            thread.join();
        }
    }
    
    running_ = false;
}

// ============================================================================
// StepByStepExecutor
// ============================================================================

StepByStepExecutor::StepByStepExecutor()
    : running_(false), stop_requested_(false) {}

StepByStepExecutor::~StepByStepExecutor() {
    stop();
}

WorkflowResult StepByStepExecutor::execute(Workflow& workflow,
                                            const std::any& input_data) {
    WorkflowResult result;
    result.success = false;
    result.total_processed = 0;
    
    auto start_time = std::chrono::high_resolution_clock::now();
    running_ = true;
    stop_requested_ = false;
    
    try {
        auto plan = workflow.compile();
        auto stages = plan.stages();
        
        // Start with input as single batch
        DataBatch current(0, input_data, 1);
        result.total_processed = 1;  // Count as 1 item for flexible data
        
        std::cout << "[StepByStepExecutor] Starting execution with " << stages.size() 
                  << " stages" << std::endl;
        
        // Process each stage in sequence
        for (size_t i = 0; i < stages.size() && !stop_requested_; ++i) {
            const auto& stage = stages[i];
            if (stage.empty()) continue;
            
            auto node = stage[0];
            std::cout << "[StepByStepExecutor] Executing stage " << i << ": " 
                      << node->name() << std::endl;
            
            // Call lifecycle hooks around node processing
            node->onStart();
            current = node->process(current);
            node->onStop();
        }
        
        result.success = !stop_requested_;
        result.message = stop_requested_ ? "Execution stopped" : "Step-by-step execution completed";
        
    } catch (const std::exception& e) {
        result.message = std::string("Execution failed: ") + e.what();
    }
    
    auto end_time = std::chrono::high_resolution_clock::now();
    result.duration_seconds = std::chrono::duration<double>(end_time - start_time).count();
    
    running_ = false;
    return result;
}

void StepByStepExecutor::stop() {
    stop_requested_ = true;
    running_ = false;
}

} // namespace pipeline
} // namespace grid
