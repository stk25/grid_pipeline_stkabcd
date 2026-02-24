/**
 * @file test_workflow.cpp
 * @brief Unit tests for Workflow class
 */

#include <gtest/gtest.h>
#include <grid_pipeline.hpp>

using namespace grid::pipeline;

// ============================================================================
// ChunkConfig Tests
// ============================================================================

TEST(ChunkConfigTest, DefaultValues) {
    ChunkConfig config;
    
    EXPECT_EQ(config.chunk_size, 50000);
    EXPECT_EQ(config.max_in_flight, 4);
    EXPECT_FLOAT_EQ(config.backpressure_threshold, 0.8f);
    EXPECT_TRUE(config.adaptive);
}

TEST(ChunkConfigTest, Validation) {
    ChunkConfig config;
    EXPECT_TRUE(config.validate());
    
    config.chunk_size = 0;
    EXPECT_FALSE(config.validate());
    
    config.chunk_size = 1000;
    config.max_in_flight = 0;
    EXPECT_FALSE(config.validate());
    
    config.max_in_flight = 4;
    config.backpressure_threshold = 1.5f;
    EXPECT_FALSE(config.validate());
}

// ============================================================================
// WorkflowConfig Tests
// ============================================================================

TEST(WorkflowConfigTest, DefaultValues) {
    WorkflowConfig config;
    
    EXPECT_EQ(config.execution_mode, "parallel");
    EXPECT_EQ(config.optimization_level, 1);
    EXPECT_FALSE(config.checkpoint_enabled);
    EXPECT_TRUE(config.metrics_enabled);
}

// ============================================================================
// ExecutionPlan Tests
// ============================================================================

TEST(ExecutionPlanTest, AddStages) {
    ExecutionPlan plan;
    EXPECT_EQ(plan.numStages(), 0);
    
    auto node1 = std::make_shared<ProcessNode>("node1", nullptr);
    auto node2 = std::make_shared<ProcessNode>("node2", nullptr);
    
    plan.addStage({node1});
    EXPECT_EQ(plan.numStages(), 1);
    
    plan.addStage({node2});
    EXPECT_EQ(plan.numStages(), 2);
}

// ============================================================================
// Workflow Construction Tests
// ============================================================================

TEST(WorkflowTest, Construction) {
    Workflow workflow("test-workflow");
    
    EXPECT_EQ(workflow.name(), "test-workflow");
    EXPECT_EQ(workflow.state(), WorkflowState::CREATED);
    EXPECT_TRUE(workflow.nodes().empty());
    EXPECT_TRUE(workflow.edges().empty());
}

TEST(WorkflowTest, ConstructionWithConfig) {
    WorkflowConfig config;
    config.execution_mode = "sequential";
    config.optimization_level = 2;
    
    Workflow workflow("test-workflow", config);
    
    EXPECT_EQ(workflow.config().execution_mode, "sequential");
    EXPECT_EQ(workflow.config().optimization_level, 2);
}

// ============================================================================
// Node Management Tests
// ============================================================================

TEST(WorkflowTest, AddNode) {
    Workflow workflow("test");
    
    auto node = std::make_shared<ProcessNode>("transform1", nullptr);
    workflow.addNode(node);
    
    EXPECT_EQ(workflow.nodes().size(), 1);
    EXPECT_NE(workflow.getNode("transform1"), nullptr);
}

TEST(WorkflowTest, AddMultipleNodes) {
    Workflow workflow("test");
    
    workflow.addNode(std::make_shared<LoadNode>("source", "file"));
    workflow.addNode(std::make_shared<ProcessNode>("transform", nullptr));
    workflow.addNode(std::make_shared<ExportNode>("sink", "file"));
    
    EXPECT_EQ(workflow.nodes().size(), 3);
}

TEST(WorkflowTest, AddDuplicateNodeThrows) {
    Workflow workflow("test");
    
    workflow.addNode(std::make_shared<ProcessNode>("node1", nullptr));
    
    EXPECT_THROW(
        workflow.addNode(std::make_shared<ProcessNode>("node1", nullptr)),
        WorkflowException
    );
}

TEST(WorkflowTest, AddNullNodeThrows) {
    Workflow workflow("test");
    
    EXPECT_THROW(workflow.addNode(nullptr), WorkflowException);
}

TEST(WorkflowTest, GetNodeNotFound) {
    Workflow workflow("test");
    
    EXPECT_EQ(workflow.getNode("nonexistent"), nullptr);
}

// ============================================================================
// Edge Management Tests
// ============================================================================

TEST(WorkflowTest, ConnectNodes) {
    Workflow workflow("test");
    
    workflow.addNode(std::make_shared<ProcessNode>("source", nullptr));
    workflow.addNode(std::make_shared<ProcessNode>("target", nullptr));
    
    auto edge = workflow.connect("source", "target", EdgeMode::SYNC);
    
    EXPECT_EQ(workflow.edges().size(), 1);
    EXPECT_EQ(edge->id(), "source_to_target");
}

TEST(WorkflowTest, ConnectNonExistentSourceThrows) {
    Workflow workflow("test");
    
    workflow.addNode(std::make_shared<ProcessNode>("target", nullptr));
    
    EXPECT_THROW(
        workflow.connect("nonexistent", "target", EdgeMode::SYNC),
        WorkflowException
    );
}

TEST(WorkflowTest, ConnectNonExistentTargetThrows) {
    Workflow workflow("test");
    
    workflow.addNode(std::make_shared<ProcessNode>("source", nullptr));
    
    EXPECT_THROW(
        workflow.connect("source", "nonexistent", EdgeMode::SYNC),
        WorkflowException
    );
}

// ============================================================================
// Validation Tests
// ============================================================================

TEST(WorkflowTest, ValidateEmptyWorkflow) {
    Workflow workflow("empty");
    
    auto result = workflow.validate();
    EXPECT_FALSE(result.valid);
    EXPECT_NE(result.message.find("no nodes"), std::string::npos);
}

TEST(WorkflowTest, ValidateSimpleWorkflow) {
    Workflow workflow("test");
    
    workflow.addNode(std::make_shared<LoadNode>("source", "file"));
    workflow.addNode(std::make_shared<ProcessNode>("transform", nullptr));
    workflow.addNode(std::make_shared<ExportNode>("sink", "file"));
    
    workflow.connect("source", "transform", EdgeMode::SYNC);
    workflow.connect("transform", "sink", EdgeMode::SYNC);
    
    auto result = workflow.validate();
    EXPECT_TRUE(result.valid);
}

TEST(WorkflowTest, ValidateDisconnectedNodeWarning) {
    Workflow workflow("test");
    
    workflow.addNode(std::make_shared<ProcessNode>("connected1", nullptr));
    workflow.addNode(std::make_shared<ProcessNode>("connected2", nullptr));
    workflow.addNode(std::make_shared<ProcessNode>("disconnected", nullptr));
    
    workflow.connect("connected1", "connected2", EdgeMode::SYNC);
    
    auto result = workflow.validate();
    EXPECT_TRUE(result.valid);  // Should pass but with warning
    EXPECT_FALSE(result.warnings.empty());
}

// ============================================================================
// Compilation Tests
// ============================================================================

TEST(WorkflowTest, CompileWorkflow) {
    Workflow workflow("test");
    
    workflow.addNode(std::make_shared<LoadNode>("source", "file"));
    workflow.addNode(std::make_shared<ProcessNode>("transform", nullptr));
    workflow.addNode(std::make_shared<ExportNode>("sink", "file"));
    
    workflow.connect("source", "transform", EdgeMode::SYNC);
    workflow.connect("transform", "sink", EdgeMode::SYNC);
    
    auto plan = workflow.compile(1);
    
    EXPECT_GT(plan.numStages(), 0);
    EXPECT_EQ(workflow.state(), WorkflowState::COMPILED);
}

TEST(WorkflowTest, CompileInvalidWorkflowThrows) {
    Workflow workflow("empty");
    
    EXPECT_THROW(workflow.compile(), WorkflowException);
}

// ============================================================================
// Execution Tests
// ============================================================================

TEST(WorkflowTest, RunSimpleWorkflow) {
    Workflow workflow("test");
    
    // Simple pass-through workflow
    workflow.addNode(std::make_shared<LoadNode>("source", "memory"));
    workflow.addNode(std::make_shared<ProcessNode>("transform", 
        [](const DataBatch& b) { return b; }));
    workflow.addNode(std::make_shared<ExportNode>("sink", "memory"));
    
    workflow.connect("source", "transform", EdgeMode::SYNC);
    workflow.connect("transform", "sink", EdgeMode::SYNC);
    
    auto result = workflow.run();
    
    EXPECT_TRUE(result.success);
    EXPECT_EQ(workflow.state(), WorkflowState::STOPPED);
}

TEST(WorkflowTest, StopWorkflow) {
    Workflow workflow("test");
    
    workflow.addNode(std::make_shared<ProcessNode>("node", nullptr));
    
    // Just test stop doesn't crash
    EXPECT_NO_THROW(workflow.stop());
}

// ============================================================================
// Configuration Tests
// ============================================================================

TEST(WorkflowTest, Configure) {
    Workflow workflow("test");
    
    WorkflowConfig config;
    config.execution_mode = "sequential";
    
    workflow.configure(config);
    EXPECT_EQ(workflow.config().execution_mode, "sequential");
}

TEST(WorkflowTest, SetChunkConfig) {
    Workflow workflow("test");
    
    ChunkConfig chunk_config;
    chunk_config.chunk_size = 10000;
    
    workflow.setChunkConfig(chunk_config);
    EXPECT_EQ(workflow.config().chunk_config.chunk_size, 10000);
}
