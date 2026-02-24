/**
 * @file test_middleware.cpp
 * @brief Unit tests for CheckpointManager and Monitor middleware classes
 */

#include <gtest/gtest.h>
#include <grid_pipeline.hpp>
#include <thread>
#include <chrono>

using namespace grid::pipeline;

// ============================================================================
// CheckpointConfig Tests
// ============================================================================

TEST(CheckpointConfigTest, DefaultValues) {
    CheckpointConfig config;
    
    EXPECT_EQ(config.checkpointDir, "./checkpoints");
    EXPECT_EQ(config.intervalMs, 60000);
    EXPECT_EQ(config.maxCheckpoints, 5);
    EXPECT_TRUE(config.enabled);
}

TEST(CheckpointConfigTest, FluentConfiguration) {
    CheckpointConfig config;
    config.setCheckpointDir("/tmp/checkpoints")
          .setInterval(30000)
          .setMaxCheckpoints(10)
          .setEnabled(false);
    
    EXPECT_EQ(config.checkpointDir, "/tmp/checkpoints");
    EXPECT_EQ(config.intervalMs, 30000);
    EXPECT_EQ(config.maxCheckpoints, 10);
    EXPECT_FALSE(config.enabled);
}

// ============================================================================
// CheckpointManager Tests
// ============================================================================

TEST(CheckpointManagerTest, CreateCheckpoint) {
    CheckpointManager manager;
    
    Workflow workflow("test-workflow");
    auto node1 = std::make_shared<LoadNode>("loader", "file", "/path/to/data");
    auto node2 = std::make_shared<ProcessNode>("processor", [](const DataBatch& b) { return b; });
    workflow.addNode(node1);
    workflow.addNode(node2);
    
    Checkpoint cp = manager.createCheckpoint(workflow);
    
    EXPECT_FALSE(cp.id.empty());
    EXPECT_EQ(cp.nodeStates.size(), 2);
    EXPECT_EQ(manager.getCheckpointCount(), 1);
}

TEST(CheckpointManagerTest, GetLatestCheckpoint) {
    CheckpointManager manager;
    Workflow workflow("test");
    
    // Initially no checkpoints
    Checkpoint empty = manager.getLatestCheckpoint();
    EXPECT_TRUE(empty.id.empty());
    
    // Create some checkpoints
    manager.createCheckpoint(workflow);
    manager.createCheckpoint(workflow);
    Checkpoint cp3 = manager.createCheckpoint(workflow);
    
    Checkpoint latest = manager.getLatestCheckpoint();
    EXPECT_EQ(latest.id, cp3.id);
}

TEST(CheckpointManagerTest, CheckpointRotation) {
    CheckpointConfig config;
    config.setMaxCheckpoints(3);
    CheckpointManager manager(config);
    Workflow workflow("test");
    
    // Create 5 checkpoints
    for (int i = 0; i < 5; i++) {
        manager.createCheckpoint(workflow);
    }
    
    // Should only keep 3
    EXPECT_EQ(manager.getCheckpoints().size(), 3);
}

TEST(CheckpointManagerTest, SaveAndLoad) {
    CheckpointManager manager;
    Workflow workflow("test");
    workflow.addNode(std::make_shared<LoadNode>("n1", "file", "/data"));
    
    Checkpoint cp = manager.createCheckpoint(workflow);
    
    // Save checkpoint
    std::string filepath = "/tmp/test_checkpoint.txt";
    bool saved = manager.saveCheckpoint(cp, filepath);
    EXPECT_TRUE(saved);
    
    // Load checkpoint
    Checkpoint loaded = manager.loadCheckpoint(filepath);
    EXPECT_FALSE(loaded.id.empty());
}

TEST(CheckpointManagerTest, ShouldCheckpoint) {
    CheckpointConfig config;
    config.setInterval(100);  // 100ms interval
    config.setEnabled(true);
    CheckpointManager manager(config);
    Workflow workflow("test");
    
    // Initially should checkpoint
    EXPECT_TRUE(manager.shouldCheckpoint());
    
    // After creating a checkpoint, shouldn't immediately checkpoint again
    manager.createCheckpoint(workflow);
    EXPECT_FALSE(manager.shouldCheckpoint());
    
    // After waiting, should checkpoint again
    std::this_thread::sleep_for(std::chrono::milliseconds(150));
    EXPECT_TRUE(manager.shouldCheckpoint());
}

TEST(CheckpointManagerTest, Callback) {
    CheckpointManager manager;
    Workflow workflow("test");
    
    bool callbackCalled = false;
    std::string capturedId;
    
    manager.onCheckpointCreated([&](const Checkpoint& cp) {
        callbackCalled = true;
        capturedId = cp.id;
    });
    
    Checkpoint cp = manager.createCheckpoint(workflow);
    
    EXPECT_TRUE(callbackCalled);
    EXPECT_EQ(capturedId, cp.id);
}

TEST(CheckpointManagerTest, DisabledCheckpointing) {
    CheckpointConfig config;
    config.setEnabled(false);
    CheckpointManager manager(config);
    
    EXPECT_FALSE(manager.shouldCheckpoint());
}

TEST(CheckpointManagerTest, ClearCheckpoints) {
    CheckpointManager manager;
    Workflow workflow("test");
    
    manager.createCheckpoint(workflow);
    manager.createCheckpoint(workflow);
    EXPECT_EQ(manager.getCheckpoints().size(), 2);
    
    manager.clearCheckpoints();
    EXPECT_EQ(manager.getCheckpoints().size(), 0);
}

// ============================================================================
// Monitor Tests
// ============================================================================

TEST(MonitorTest, StartStop) {
    Monitor monitor;
    
    EXPECT_FALSE(monitor.isRunning());
    
    monitor.start();
    EXPECT_TRUE(monitor.isRunning());
    
    monitor.stop();
    EXPECT_FALSE(monitor.isRunning());
}

TEST(MonitorTest, RecordMetric) {
    Monitor monitor;
    
    monitor.recordMetric("cpu_usage", 75.5);
    monitor.recordMetric("memory_mb", 1024.0);
    
    EXPECT_DOUBLE_EQ(monitor.getMetric("cpu_usage"), 75.5);
    EXPECT_DOUBLE_EQ(monitor.getMetric("memory_mb"), 1024.0);
    EXPECT_DOUBLE_EQ(monitor.getMetric("nonexistent"), 0.0);
}

TEST(MonitorTest, IncrementCounter) {
    Monitor monitor;
    
    monitor.incrementCounter("requests");
    monitor.incrementCounter("requests");
    monitor.incrementCounter("requests", 5);
    
    EXPECT_DOUBLE_EQ(monitor.getMetric("requests"), 7.0);
}

TEST(MonitorTest, RecordItemProcessed) {
    Monitor monitor;
    
    for (int i = 0; i < 100; i++) {
        monitor.recordItemProcessed();
    }
    
    EXPECT_EQ(monitor.getTotalProcessed(), 100);
    EXPECT_DOUBLE_EQ(monitor.getMetric("items_processed"), 100.0);
}

TEST(MonitorTest, ErrorTracking) {
    Monitor monitor;
    
    monitor.recordError("timeout");
    monitor.recordError("timeout");
    monitor.recordError("connection");
    
    EXPECT_EQ(monitor.getTotalErrors(), 3);
    EXPECT_DOUBLE_EQ(monitor.getMetric("errors_total"), 3.0);
    EXPECT_DOUBLE_EQ(monitor.getMetric("errors_timeout"), 2.0);
    EXPECT_DOUBLE_EQ(monitor.getMetric("errors_connection"), 1.0);
}

TEST(MonitorTest, LatencyRecording) {
    Monitor monitor;
    
    monitor.recordLatency(10.0);
    monitor.recordLatency(20.0);
    monitor.recordLatency(30.0);
    
    WorkflowStats stats = monitor.getStats();
    EXPECT_DOUBLE_EQ(stats.minLatencyMs, 10.0);
    EXPECT_DOUBLE_EQ(stats.maxLatencyMs, 30.0);
    EXPECT_DOUBLE_EQ(stats.avgLatencyMs, 20.0);
}

TEST(MonitorTest, AlertTriggering) {
    Monitor monitor;
    
    monitor.triggerAlert("test_alert", "This is a test", AlertSeverity::WARNING);
    monitor.triggerAlert("error_alert", "An error occurred", AlertSeverity::ERROR);
    
    auto alerts = monitor.getAlerts();
    EXPECT_EQ(alerts.size(), 2);
    EXPECT_EQ(alerts[0].name, "test_alert");
    EXPECT_EQ(alerts[0].severity, AlertSeverity::WARNING);
    EXPECT_EQ(alerts[1].severity, AlertSeverity::ERROR);
}

TEST(MonitorTest, AlertAcknowledgment) {
    Monitor monitor;
    
    monitor.triggerAlert("alert1", "Test 1", AlertSeverity::INFO);
    monitor.triggerAlert("alert2", "Test 2", AlertSeverity::WARNING);
    
    auto active = monitor.getActiveAlerts();
    EXPECT_EQ(active.size(), 2);
    
    monitor.acknowledgeAlert(0);
    
    active = monitor.getActiveAlerts();
    EXPECT_EQ(active.size(), 1);
    EXPECT_EQ(active[0].name, "alert2");
}

TEST(MonitorTest, Thresholds) {
    Monitor monitor;
    
    AlertThreshold threshold("queue_depth", 100, 500, 1000);
    monitor.setThreshold(threshold);
    
    // Below threshold - no alert
    monitor.recordMetric("queue_depth", 50);
    EXPECT_TRUE(monitor.getAlerts().empty());
    
    // Warning threshold
    monitor.recordMetric("queue_depth", 150);
    auto alerts = monitor.getAlerts();
    EXPECT_EQ(alerts.size(), 1);
    EXPECT_EQ(alerts[0].severity, AlertSeverity::WARNING);
}

TEST(MonitorTest, Callbacks) {
    Monitor monitor;
    
    bool startCalled = false;
    bool stopCalled = false;
    bool metricCalled = false;
    bool alertCalled = false;
    
    monitor.onStart([&]() { startCalled = true; });
    monitor.onStop([&]() { stopCalled = true; });
    monitor.onMetricRecorded([&](const Metric&) { metricCalled = true; });
    monitor.onAlert([&](const Alert&) { alertCalled = true; });
    
    monitor.start();
    EXPECT_TRUE(startCalled);
    
    monitor.recordMetric("test", 1.0);
    EXPECT_TRUE(metricCalled);
    
    monitor.triggerAlert("test", "msg", AlertSeverity::INFO);
    EXPECT_TRUE(alertCalled);
    
    monitor.stop();
    EXPECT_TRUE(stopCalled);
}

TEST(MonitorTest, Reset) {
    Monitor monitor;
    
    monitor.recordMetric("test", 100);
    monitor.recordItemProcessed();
    monitor.recordError();
    monitor.triggerAlert("alert", "msg", AlertSeverity::INFO);
    
    monitor.reset();
    
    EXPECT_DOUBLE_EQ(monitor.getMetric("test"), 0.0);
    EXPECT_EQ(monitor.getTotalProcessed(), 0);
    EXPECT_EQ(monitor.getTotalErrors(), 0);
    EXPECT_TRUE(monitor.getAlerts().empty());
}

TEST(MonitorTest, WorkflowStats) {
    Monitor monitor;
    monitor.start();
    
    for (int i = 0; i < 50; i++) {
        monitor.recordItemProcessed();
    }
    for (int i = 0; i < 5; i++) {
        monitor.recordError();
    }
    
    WorkflowStats stats = monitor.getStats();
    EXPECT_EQ(stats.totalItemsProcessed, 50);
    EXPECT_EQ(stats.totalErrors, 5);
}

TEST(MonitorTest, GetAllMetrics) {
    Monitor monitor;
    
    monitor.recordMetric("metric1", 10.0);
    monitor.recordMetric("metric2", 20.0);
    monitor.recordMetric("metric3", 30.0);
    
    auto allMetrics = monitor.getAllMetrics();
    EXPECT_EQ(allMetrics.size(), 3);
    EXPECT_DOUBLE_EQ(allMetrics["metric1"].value, 10.0);
    EXPECT_DOUBLE_EQ(allMetrics["metric2"].value, 20.0);
    EXPECT_DOUBLE_EQ(allMetrics["metric3"].value, 30.0);
}
