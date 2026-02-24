/**
 * @file test_executor.cpp
 * @brief Unit tests for PipelineExecutor class
 */

#include <gtest/gtest.h>
#include <grid_pipeline.hpp>
#include <chrono>

using namespace grid::pipeline;

// ============================================================================
// InterStageQueue Tests
// ============================================================================

TEST(InterStageQueueTest, Construction) {
    InterStageQueue queue(10);
    EXPECT_TRUE(queue.isEmpty());
    EXPECT_FALSE(queue.isFull());
    EXPECT_EQ(queue.size(), 0);
    EXPECT_FALSE(queue.isClosed());
}

TEST(InterStageQueueTest, PutGet) {
    InterStageQueue queue(10);
    
    DataBatch batch(42, {1.0, 2.0, 3.0});
    queue.put({42, batch});
    
    EXPECT_EQ(queue.size(), 1);
    EXPECT_FALSE(queue.isEmpty());
    
    auto [id, retrieved] = queue.get();
    EXPECT_EQ(id, 42);
    EXPECT_EQ(retrieved.id(), 42);
    EXPECT_TRUE(queue.isEmpty());
}

TEST(InterStageQueueTest, MultiplePutGet) {
    InterStageQueue queue(10);
    
    for (size_t i = 0; i < 5; ++i) {
        DataBatch batch(i, {static_cast<double>(i)});
        queue.put({i, batch});
    }
    
    EXPECT_EQ(queue.size(), 5);
    
    for (size_t i = 0; i < 5; ++i) {
        auto [id, batch] = queue.get();
        EXPECT_EQ(id, i);
    }
    
    EXPECT_TRUE(queue.isEmpty());
}

TEST(InterStageQueueTest, TryGetSuccess) {
    InterStageQueue queue(10);
    
    DataBatch batch(1, {1.0});
    queue.put({1, batch});
    
    std::pair<size_t, DataBatch> item;
    EXPECT_TRUE(queue.tryGet(item, 100));
    EXPECT_EQ(item.first, 1);
}

TEST(InterStageQueueTest, TryGetTimeout) {
    InterStageQueue queue(10);
    
    std::pair<size_t, DataBatch> item;
    auto start = std::chrono::high_resolution_clock::now();
    bool got = queue.tryGet(item, 100);
    auto end = std::chrono::high_resolution_clock::now();
    
    EXPECT_FALSE(got);
    // Should have waited at least ~100ms
    auto duration = std::chrono::duration_cast<std::chrono::milliseconds>(end - start);
    EXPECT_GE(duration.count(), 90);  // Allow some tolerance
}

TEST(InterStageQueueTest, Close) {
    InterStageQueue queue(10);
    
    EXPECT_FALSE(queue.isClosed());
    queue.close();
    EXPECT_TRUE(queue.isClosed());
}

TEST(InterStageQueueTest, FullQueue) {
    InterStageQueue queue(3);
    
    for (int i = 0; i < 3; ++i) {
        queue.put({static_cast<size_t>(i), DataBatch(i, {})});
    }
    
    EXPECT_TRUE(queue.isFull());
}

// ============================================================================
// PipelineExecutor Construction Tests
// ============================================================================

TEST(PipelineExecutorTest, Construction) {
    PipelineExecutor executor(10000, 4);
    
    EXPECT_EQ(executor.chunkSize(), 10000);
    EXPECT_EQ(executor.maxInFlight(), 4);
    EXPECT_FALSE(executor.isRunning());
}

TEST(PipelineExecutorTest, DefaultConstruction) {
    PipelineExecutor executor;
    
    EXPECT_EQ(executor.chunkSize(), 10000);  // Default
    EXPECT_EQ(executor.maxInFlight(), 4);     // Default
}

TEST(PipelineExecutorTest, SetConfiguration) {
    PipelineExecutor executor;
    
    executor.setChunkSize(5000);
    executor.setMaxInFlight(8);
    
    EXPECT_EQ(executor.chunkSize(), 5000);
    EXPECT_EQ(executor.maxInFlight(), 8);
}

// ============================================================================
// Chunk Creation Tests
// ============================================================================

TEST(PipelineExecutorTest, CreateChunksExact) {
    PipelineExecutor executor(100, 4);
    
    std::vector<double> data(300);
    for (size_t i = 0; i < 300; ++i) data[i] = static_cast<double>(i);
    
    auto chunks = executor.createChunks(data);
    
    EXPECT_EQ(chunks.size(), 3);
    EXPECT_EQ(chunks[0].size(), 100);
    EXPECT_EQ(chunks[1].size(), 100);
    EXPECT_EQ(chunks[2].size(), 100);
}

TEST(PipelineExecutorTest, CreateChunksPartial) {
    PipelineExecutor executor(100, 4);
    
    std::vector<double> data(250);
    for (size_t i = 0; i < 250; ++i) data[i] = static_cast<double>(i);
    
    auto chunks = executor.createChunks(data);
    
    EXPECT_EQ(chunks.size(), 3);
    EXPECT_EQ(chunks[0].size(), 100);
    EXPECT_EQ(chunks[1].size(), 100);
    EXPECT_EQ(chunks[2].size(), 50);  // Partial chunk
}

TEST(PipelineExecutorTest, CreateChunksSmallerThanChunkSize) {
    PipelineExecutor executor(1000, 4);
    
    std::vector<double> data(500);
    auto chunks = executor.createChunks(data);
    
    EXPECT_EQ(chunks.size(), 1);
    EXPECT_EQ(chunks[0].size(), 500);
}

TEST(PipelineExecutorTest, CreateChunksEmpty) {
    PipelineExecutor executor(100, 4);
    
    std::vector<double> data;
    auto chunks = executor.createChunks(data);
    
    EXPECT_TRUE(chunks.empty());
}

// ============================================================================
// Workflow Execution Tests
// ============================================================================

TEST(PipelineExecutorTest, ExecuteSimpleWorkflow) {
    Workflow workflow("test");
    
    // Create simple pass-through workflow
    workflow.addNode(std::make_shared<ProcessNode>("transform", 
        [](const DataBatch& b) { return b; }));
    workflow.addNode(std::make_shared<ExportNode>("sink", "memory"));
    
    workflow.connect("transform", "sink", EdgeMode::STREAM);
    
    // Small test data
    std::vector<double> data = {1.0, 2.0, 3.0, 4.0, 5.0};
    
    PipelineExecutor executor(2, 2);  // Small chunks
    auto result = executor.execute(workflow, data);
    
    EXPECT_TRUE(result.success);
    EXPECT_GT(result.total_processed, 0);
}

TEST(PipelineExecutorTest, ExecuteWithTransformation) {
    Workflow workflow("test");
    
    // Double all values
    workflow.addNode(std::make_shared<ProcessNode>("doubler",
        [](const DataBatch& batch) {
            DataBatch result(batch.id(), batch.data());
            for (auto& val : result.data()) {
                val *= 2.0;
            }
            return result;
        }));
    workflow.addNode(std::make_shared<ExportNode>("sink", "memory"));
    
    workflow.connect("doubler", "sink", EdgeMode::STREAM);
    
    std::vector<double> data(100);
    for (size_t i = 0; i < 100; ++i) data[i] = static_cast<double>(i);
    
    PipelineExecutor executor(25, 2);
    auto result = executor.execute(workflow, data);
    
    EXPECT_TRUE(result.success);
    EXPECT_EQ(result.total_processed, 100);
}

TEST(PipelineExecutorTest, StopExecution) {
    Workflow workflow("test");
    
    workflow.addNode(std::make_shared<ProcessNode>("transform", nullptr));
    workflow.addNode(std::make_shared<ExportNode>("sink", "memory"));
    workflow.connect("transform", "sink", EdgeMode::STREAM);
    
    PipelineExecutor executor(100, 4);
    
    // Stop should not throw
    EXPECT_NO_THROW(executor.stop());
    EXPECT_FALSE(executor.isRunning());
}

// ============================================================================
// Executor Base Class Tests
// ============================================================================

TEST(ExecutorTest, PipelineExecutorName) {
    PipelineExecutor executor;
    EXPECT_EQ(executor.name(), "PipelineExecutor");
}

TEST(ExecutorTest, ProducerConsumerExecutorName) {
    ProducerConsumerExecutor executor;
    EXPECT_EQ(executor.name(), "ProducerConsumerExecutor");
}

TEST(ExecutorTest, StepByStepExecutorName) {
    StepByStepExecutor executor;
    EXPECT_EQ(executor.name(), "StepByStepExecutor");
}

// ============================================================================
// ProducerConsumerExecutor Tests
// ============================================================================

TEST(ProducerConsumerExecutorTest, Construction) {
    ProducerConsumerExecutor executor(500, 2);
    
    EXPECT_EQ(executor.bufferSize(), 500);
    EXPECT_EQ(executor.numConsumers(), 2);
    EXPECT_FALSE(executor.isRunning());
}

TEST(ProducerConsumerExecutorTest, DefaultConstruction) {
    ProducerConsumerExecutor executor;
    
    EXPECT_EQ(executor.bufferSize(), 1000);
    EXPECT_EQ(executor.numConsumers(), 4);
}

TEST(ProducerConsumerExecutorTest, SetConfiguration) {
    ProducerConsumerExecutor executor;
    
    executor.setBufferSize(2000);
    executor.setNumConsumers(8);
    
    EXPECT_EQ(executor.bufferSize(), 2000);
    EXPECT_EQ(executor.numConsumers(), 8);
}

TEST(ProducerConsumerExecutorTest, ExecuteSimpleWorkflow) {
    Workflow workflow("test");
    
    workflow.addNode(std::make_shared<ProcessNode>("transform", 
        [](const DataBatch& b) { return b; }));
    workflow.addNode(std::make_shared<ExportNode>("sink", "memory"));
    workflow.connect("transform", "sink", EdgeMode::STREAM);
    
    std::vector<double> data = {1.0, 2.0, 3.0, 4.0, 5.0};
    
    ProducerConsumerExecutor executor(10, 2);
    auto result = executor.execute(workflow, data);
    
    EXPECT_TRUE(result.success);
    EXPECT_EQ(result.total_processed, 5);
}

TEST(ProducerConsumerExecutorTest, StopExecution) {
    ProducerConsumerExecutor executor;
    
    EXPECT_NO_THROW(executor.stop());
    EXPECT_FALSE(executor.isRunning());
}

// ============================================================================
// StepByStepExecutor Tests
// ============================================================================

TEST(StepByStepExecutorTest, Construction) {
    StepByStepExecutor executor;
    EXPECT_FALSE(executor.isRunning());
}

TEST(StepByStepExecutorTest, ExecuteSimpleWorkflow) {
    Workflow workflow("test");
    
    workflow.addNode(std::make_shared<ProcessNode>("transform", 
        [](const DataBatch& b) { return b; }));
    workflow.addNode(std::make_shared<ExportNode>("sink", "memory"));
    workflow.connect("transform", "sink", EdgeMode::STREAM);
    
    std::vector<double> data = {1.0, 2.0, 3.0, 4.0, 5.0};
    
    StepByStepExecutor executor;
    auto result = executor.execute(workflow, data);
    
    EXPECT_TRUE(result.success);
    EXPECT_EQ(result.total_processed, 5);
}

TEST(StepByStepExecutorTest, ExecuteWithTransformation) {
    Workflow workflow("test");
    
    // Double all values
    workflow.addNode(std::make_shared<ProcessNode>("doubler",
        [](const DataBatch& batch) {
            DataBatch result(batch.id(), batch.data());
            for (auto& val : result.data()) {
                val *= 2.0;
            }
            return result;
        }));
    workflow.addNode(std::make_shared<ExportNode>("sink", "memory"));
    workflow.connect("doubler", "sink", EdgeMode::STREAM);
    
    std::vector<double> data(100);
    for (size_t i = 0; i < 100; ++i) data[i] = static_cast<double>(i);
    
    StepByStepExecutor executor;
    auto result = executor.execute(workflow, data);
    
    EXPECT_TRUE(result.success);
    EXPECT_EQ(result.total_processed, 100);
}

TEST(StepByStepExecutorTest, StopExecution) {
    StepByStepExecutor executor;
    
    EXPECT_NO_THROW(executor.stop());
    EXPECT_FALSE(executor.isRunning());
}

// ============================================================================
// Performance Tests
// ============================================================================

TEST(PipelineExecutorTest, LargerDataset) {
    Workflow workflow("test");
    
    workflow.addNode(std::make_shared<ProcessNode>("transform",
        [](const DataBatch& b) { return b; }));
    workflow.addNode(std::make_shared<ExportNode>("sink", "memory"));
    workflow.connect("transform", "sink", EdgeMode::STREAM);
    
    // 10000 items
    std::vector<double> data(10000);
    for (size_t i = 0; i < 10000; ++i) data[i] = static_cast<double>(i);
    
    PipelineExecutor executor(1000, 4);
    
    auto start = std::chrono::high_resolution_clock::now();
    auto result = executor.execute(workflow, data);
    auto end = std::chrono::high_resolution_clock::now();
    
    EXPECT_TRUE(result.success);
    EXPECT_EQ(result.total_processed, 10000);
    
    auto duration = std::chrono::duration<double>(end - start).count();
    // Should complete in reasonable time (< 5 seconds)
    EXPECT_LT(duration, 5.0);
}
