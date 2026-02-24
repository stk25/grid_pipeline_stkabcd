/**
 * @file test_edge.cpp
 * @brief Unit tests for Edge classes
 */

#include <gtest/gtest.h>
#include <grid_pipeline.hpp>
#include <thread>
#include <chrono>

using namespace grid::pipeline;

// ============================================================================
// DataBuffer Tests
// ============================================================================

TEST(DataBufferTest, Construction) {
    DataBuffer buffer(100);
    EXPECT_TRUE(buffer.empty());
    EXPECT_FALSE(buffer.full());
    EXPECT_EQ(buffer.size(), 0);
    EXPECT_EQ(buffer.maxSize(), 100);
}

TEST(DataBufferTest, PushPop) {
    DataBuffer buffer(10);
    
    std::vector<double> data = {1.0, 2.0, 3.0};
    DataBatch batch(42, data);
    
    buffer.push(batch);
    EXPECT_EQ(buffer.size(), 1);
    EXPECT_FALSE(buffer.empty());
    
    DataBatch retrieved = buffer.pop();
    EXPECT_EQ(retrieved.id(), 42);
    EXPECT_EQ(retrieved.data(), data);
    EXPECT_TRUE(buffer.empty());
}

TEST(DataBufferTest, MultiplePushPop) {
    DataBuffer buffer(10);
    
    for (int i = 0; i < 5; ++i) {
        DataBatch batch(i, {static_cast<double>(i)});
        buffer.push(batch);
    }
    
    EXPECT_EQ(buffer.size(), 5);
    
    for (int i = 0; i < 5; ++i) {
        DataBatch batch = buffer.pop();
        EXPECT_EQ(batch.id(), i);
    }
    
    EXPECT_TRUE(buffer.empty());
}

TEST(DataBufferTest, TryPopWithTimeout) {
    DataBuffer buffer(10);
    
    DataBatch batch;
    // Should fail immediately with no data
    EXPECT_FALSE(buffer.tryPop(batch, 0));
    
    // Push data
    buffer.push(DataBatch(1, {1.0}));
    
    // Should succeed
    EXPECT_TRUE(buffer.tryPop(batch, 100));
    EXPECT_EQ(batch.id(), 1);
}

TEST(DataBufferTest, FullBuffer) {
    DataBuffer buffer(3);
    
    buffer.push(DataBatch(0, {0.0}));
    buffer.push(DataBatch(1, {1.0}));
    buffer.push(DataBatch(2, {2.0}));
    
    EXPECT_TRUE(buffer.full());
    EXPECT_EQ(buffer.size(), 3);
}

// ============================================================================
// EdgeConfig Tests
// ============================================================================

TEST(EdgeConfigTest, DefaultValues) {
    EdgeConfig config;
    
    EXPECT_EQ(config.batch_size, 1000);
    EXPECT_EQ(config.buffer_max_size, 10000);
    EXPECT_EQ(config.timeout_ms, 30000);
    EXPECT_EQ(config.retry_count, 3);
    EXPECT_FLOAT_EQ(config.backpressure_threshold, 0.8f);
}

TEST(EdgeConfigTest, CustomValues) {
    EdgeConfig config;
    config.batch_size = 500;
    config.buffer_max_size = 5000;
    
    EXPECT_EQ(config.batch_size, 500);
    EXPECT_EQ(config.buffer_max_size, 5000);
}

// ============================================================================
// Edge Tests
// ============================================================================

TEST(EdgeTest, Construction) {
    auto source = std::make_shared<ProcessNode>("source", nullptr);
    auto target = std::make_shared<ProcessNode>("target", nullptr);
    
    Edge edge("edge1", source, target, EdgeMode::SYNC);
    
    EXPECT_EQ(edge.id(), "edge1");
    EXPECT_EQ(edge.sourceNode(), source);
    EXPECT_EQ(edge.targetNode(), target);
    EXPECT_EQ(edge.mode(), EdgeMode::SYNC);
}

TEST(EdgeTest, SendReceiveSync) {
    auto source = std::make_shared<ProcessNode>("source", nullptr);
    auto target = std::make_shared<ProcessNode>("target", nullptr);
    
    Edge edge("edge1", source, target, EdgeMode::SYNC);
    
    std::vector<double> data = {1.0, 2.0, 3.0};
    DataBatch sent(100, data);
    
    edge.send(sent);
    EXPECT_TRUE(edge.isReady());
    EXPECT_EQ(edge.getBufferSize(), 1);
    
    DataBatch received = edge.receive();
    EXPECT_EQ(received.id(), 100);
    EXPECT_EQ(received.data(), data);
}

TEST(EdgeTest, MultipleMessages) {
    auto source = std::make_shared<ProcessNode>("source", nullptr);
    auto target = std::make_shared<ProcessNode>("target", nullptr);
    
    Edge edge("edge1", source, target, EdgeMode::ASYNC);
    
    for (int i = 0; i < 5; ++i) {
        edge.send(DataBatch(i, {static_cast<double>(i)}));
    }
    
    EXPECT_EQ(edge.getBufferSize(), 5);
    
    for (int i = 0; i < 5; ++i) {
        DataBatch batch = edge.receive();
        EXPECT_EQ(batch.id(), i);
    }
}

TEST(EdgeTest, ReceiveAsync) {
    auto source = std::make_shared<ProcessNode>("source", nullptr);
    auto target = std::make_shared<ProcessNode>("target", nullptr);
    
    Edge edge("edge1", source, target, EdgeMode::ASYNC);
    
    // Start async receive in background
    auto future = edge.receiveAsync();
    
    // Send data after a small delay
    std::thread sender([&edge]() {
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
        edge.send(DataBatch(999, {999.0}));
    });
    
    DataBatch received = future.get();
    sender.join();
    
    EXPECT_EQ(received.id(), 999);
}

// ============================================================================
// Edge Mode Tests
// ============================================================================

TEST(EdgeModeTest, SyncMode) {
    auto source = std::make_shared<ProcessNode>("source", nullptr);
    auto target = std::make_shared<ProcessNode>("target", nullptr);
    
    Edge edge("edge1", source, target, EdgeMode::SYNC);
    EXPECT_EQ(edge.mode(), EdgeMode::SYNC);
}

TEST(EdgeModeTest, AsyncMode) {
    auto source = std::make_shared<ProcessNode>("source", nullptr);
    auto target = std::make_shared<ProcessNode>("target", nullptr);
    
    Edge edge("edge1", source, target, EdgeMode::ASYNC);
    EXPECT_EQ(edge.mode(), EdgeMode::ASYNC);
}

TEST(EdgeModeTest, BatchMode) {
    auto source = std::make_shared<ProcessNode>("source", nullptr);
    auto target = std::make_shared<ProcessNode>("target", nullptr);
    
    Edge edge("edge1", source, target, EdgeMode::BATCH);
    EXPECT_EQ(edge.mode(), EdgeMode::BATCH);
}

TEST(EdgeModeTest, StreamMode) {
    auto source = std::make_shared<ProcessNode>("source", nullptr);
    auto target = std::make_shared<ProcessNode>("target", nullptr);
    
    Edge edge("edge1", source, target, EdgeMode::STREAM);
    EXPECT_EQ(edge.mode(), EdgeMode::STREAM);
}

TEST(EdgeModeTest, BroadcastMode) {
    auto source = std::make_shared<ProcessNode>("source", nullptr);
    auto target = std::make_shared<ProcessNode>("target", nullptr);
    
    Edge edge("edge1", source, target, EdgeMode::BROADCAST);
    EXPECT_EQ(edge.mode(), EdgeMode::BROADCAST);
}
