/**
 * @file executor.hpp
 * @brief Workflow executors with different execution strategies
 * 
 * Provides an abstract Executor base class and multiple implementations:
 * - PipelineExecutor: chunk-by-chunk pipeline processing for high throughput
 * - ProducerConsumerExecutor: producer-consumer pattern with backpressure
 * - StepByStepExecutor: sequential stage-by-stage execution
 */

#ifndef GRID_PIPELINE_EXECUTOR_HPP
#define GRID_PIPELINE_EXECUTOR_HPP

#include "common.hpp"
#include "workflow.hpp"
#include <queue>
#include <mutex>
#include <condition_variable>
#include <thread>
#include <atomic>

namespace grid {
namespace pipeline {

/**
 * @brief Thread-safe queue for inter-stage communication
 */
class InterStageQueue {
public:
    explicit InterStageQueue(size_t max_size = 100);
    
    void put(const std::pair<size_t, DataBatch>& item);
    std::pair<size_t, DataBatch> get();
    bool tryGet(std::pair<size_t, DataBatch>& item, int timeout_ms = 0);
    
    bool isFull() const;
    bool isEmpty() const;
    size_t size() const;
    
    void close();
    bool isClosed() const;
    
private:
    std::queue<std::pair<size_t, DataBatch>> items_;
    size_t max_size_;
    mutable std::mutex mutex_;
    std::condition_variable not_empty_;
    std::condition_variable not_full_;
    std::atomic<bool> closed_;
};

/**
 * @brief Abstract base class for workflow executors
 * 
 * Defines the interface for all executor types. Different executors
 * implement different execution strategies for workflows.
 */
class Executor {
public:
    virtual ~Executor() = default;
    
    /**
     * @brief Execute workflow with input data
     * @param workflow The compiled workflow to execute
     * @param input_data Input data to process (std::any for flexible types)
     * @return Result of execution
     */
    virtual WorkflowResult execute(Workflow& workflow, 
                                   const std::any& input_data) = 0;
    
    /**
     * @brief Stop execution
     */
    virtual void stop() = 0;
    
    /**
     * @brief Check if executor is running
     */
    virtual bool isRunning() const = 0;
    
    /**
     * @brief Get executor name/type
     */
    virtual std::string name() const = 0;
    
protected:
    /**
     * @brief Helper to create data chunks from input
     * @param data Input data (can be std::vector<double> or other types via std::any)
     * @param chunk_size Size of each chunk
     * @return Vector of DataBatch chunks
     */
    std::vector<DataBatch> createChunks(const std::any& data, 
                                         size_t chunk_size);
};

/**
 * @brief Executor that runs workflow with chunk-by-chunk pipeline processing
 * 
 * Implements pipeline parallelism where multiple stages process
 * different chunks concurrently, enabling overlapped execution.
 * Best for: high-throughput data processing with many stages.
 */
class PipelineExecutor : public Executor {
public:
    PipelineExecutor(size_t chunk_size = 10000, int max_in_flight = 4);
    ~PipelineExecutor() override;
    
    WorkflowResult execute(Workflow& workflow, 
                           const std::any& input_data) override;
    void stop() override;
    bool isRunning() const override { return running_; }
    std::string name() const override { return "PipelineExecutor"; }
    
    // Configuration
    void setChunkSize(size_t size) { chunk_size_ = size; }
    void setMaxInFlight(int max) { max_in_flight_ = max; }
    size_t chunkSize() const { return chunk_size_; }
    int maxInFlight() const { return max_in_flight_; }
    
    // Make createChunks public for testing
    std::vector<DataBatch> createChunks(const std::any& data);

private:
    size_t chunk_size_;
    int max_in_flight_;
    std::atomic<bool> running_;
    std::atomic<bool> stop_requested_;
    
    std::map<std::string, std::unique_ptr<InterStageQueue>> stage_queues_;
    std::vector<std::thread> stage_threads_;
    
    // Internal methods
    void runStage(std::shared_ptr<Node> node, 
                  InterStageQueue* input_queue,
                  InterStageQueue* output_queue);
    void emitResults(size_t chunk_id, const DataBatch& result);
};

/**
 * @brief Executor using producer-consumer pattern with backpressure
 * 
 * Implements classic producer-consumer pattern where producers feed data
 * and consumers process it with automatic backpressure control.
 * Best for: variable-rate data sources and asynchronous processing.
 */
class ProducerConsumerExecutor : public Executor {
public:
    ProducerConsumerExecutor(size_t buffer_size = 1000, int num_consumers = 4);
    ~ProducerConsumerExecutor() override;
    
    WorkflowResult execute(Workflow& workflow, 
                           const std::any& input_data) override;
    void stop() override;
    bool isRunning() const override { return running_; }
    std::string name() const override { return "ProducerConsumerExecutor"; }
    
    // Configuration
    void setBufferSize(size_t size) { buffer_size_ = size; }
    void setNumConsumers(int num) { num_consumers_ = num; }
    size_t bufferSize() const { return buffer_size_; }
    int numConsumers() const { return num_consumers_; }

private:
    size_t buffer_size_;
    int num_consumers_;
    std::atomic<bool> running_;
    std::atomic<bool> stop_requested_;
    
    std::unique_ptr<InterStageQueue> work_queue_;
    std::vector<std::thread> consumer_threads_;
    std::mutex result_mutex_;
    std::vector<DataBatch> results_;
    
    void consumerLoop(Workflow& workflow);
};

/**
 * @brief Executor that processes workflow step-by-step
 * 
 * Executes workflow stages sequentially, completing all data processing
 * at one stage before moving to the next. Simple but predictable execution.
 * Best for: debugging, small datasets, or when ordering matters.
 */
class StepByStepExecutor : public Executor {
public:
    StepByStepExecutor();
    ~StepByStepExecutor() override;
    
    WorkflowResult execute(Workflow& workflow, 
                           const std::any& input_data) override;
    void stop() override;
    bool isRunning() const override { return running_; }
    std::string name() const override { return "StepByStepExecutor"; }

private:
    std::atomic<bool> running_;
    std::atomic<bool> stop_requested_;
};

} // namespace pipeline
} // namespace grid

#endif // GRID_PIPELINE_EXECUTOR_HPP
