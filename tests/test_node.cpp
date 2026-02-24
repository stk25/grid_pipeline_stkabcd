/**
 * @file test_node.cpp
 * @brief Unit tests for Node classes
 */

#include <gtest/gtest.h>
#include <grid_pipeline.hpp>

using namespace grid::pipeline;

// ============================================================================
// DataBatch Tests
// ============================================================================

TEST(DataBatchTest, DefaultConstruction) {
    DataBatch batch;
    EXPECT_EQ(batch.id(), 0);
    EXPECT_TRUE(batch.empty());
    EXPECT_EQ(batch.size(), 0);
}

TEST(DataBatchTest, ConstructionWithData) {
    std::vector<double> data = {1.0, 2.0, 3.0, 4.0, 5.0};
    DataBatch batch(42, data);
    
    EXPECT_EQ(batch.id(), 42);
    EXPECT_FALSE(batch.empty());
    EXPECT_EQ(batch.size(), 5);
    EXPECT_EQ(batch.data(), data);
}

TEST(DataBatchTest, SetData) {
    DataBatch batch;
    std::vector<double> data = {10.0, 20.0};
    batch.setData(data);
    
    EXPECT_EQ(batch.size(), 2);
    EXPECT_EQ(batch.data()[0], 10.0);
    EXPECT_EQ(batch.data()[1], 20.0);
}

// ============================================================================
// LoadNode Tests
// ============================================================================

TEST(LoadNodeTest, Construction) {
    LoadNode node("test_source", "file", "/path/to/data");
    
    EXPECT_EQ(node.name(), "test_source");
    EXPECT_EQ(node.sourceType(), "file");
    EXPECT_EQ(node.pathPattern(), "/path/to/data");
}

TEST(LoadNodeTest, ReadGeneratesData) {
    LoadNode node("test_source", "file");
    node.open();
    
    DataBatch batch = node.read();
    EXPECT_FALSE(batch.empty());
    EXPECT_GT(batch.size(), 0);
}

TEST(LoadNodeTest, OpenClose) {
    LoadNode node("test_source", "file");
    
    // Should not throw
    EXPECT_NO_THROW(node.open());
    EXPECT_NO_THROW(node.close());
}

// ============================================================================
// ProcessNode Tests
// ============================================================================

TEST(ProcessNodeTest, Construction) {
    auto process_func = [](const DataBatch& batch) { return batch; };
    ProcessNode node("test_process", process_func, 500);
    
    EXPECT_EQ(node.name(), "test_process");
    EXPECT_EQ(node.batchSize(), 500);
}

TEST(ProcessNodeTest, ProcessAppliesFunction) {
    // Double all values
    auto double_func = [](const DataBatch& batch) {
        DataBatch result(batch.id(), batch.data());
        for (auto& val : result.data()) {
            val *= 2.0;
        }
        return result;
    };
    
    ProcessNode node("doubler", double_func);
    
    std::vector<double> input = {1.0, 2.0, 3.0};
    DataBatch input_batch(0, input);
    DataBatch output = node.process(input_batch);
    
    EXPECT_EQ(output.data()[0], 2.0);
    EXPECT_EQ(output.data()[1], 4.0);
    EXPECT_EQ(output.data()[2], 6.0);
}

TEST(ProcessNodeTest, PassThroughWithoutFunction) {
    ProcessNode node("passthrough", nullptr);
    
    std::vector<double> input = {1.0, 2.0, 3.0};
    DataBatch input_batch(0, input);
    DataBatch output = node.process(input_batch);
    
    EXPECT_EQ(output.data(), input_batch.data());
}

// ============================================================================
// FilterNode Tests
// ============================================================================

TEST(FilterNodeTest, Construction) {
    auto filter_func = [](const DataBatch&) { return true; };
    FilterNode node("test_filter", filter_func);
    
    EXPECT_EQ(node.name(), "test_filter");
}

TEST(FilterNodeTest, FilterAccepts) {
    // Accept batches with positive average
    auto positive_filter = [](const DataBatch& batch) {
        double sum = 0;
        for (const auto& val : batch.data()) sum += val;
        return (sum / batch.size()) > 0;
    };
    
    FilterNode node("positive_filter", positive_filter);
    
    std::vector<double> positive_data = {1.0, 2.0, 3.0};
    DataBatch input(0, positive_data);
    DataBatch output = node.process(input);
    
    EXPECT_FALSE(output.empty());
    EXPECT_EQ(output.data(), positive_data);
}

TEST(FilterNodeTest, FilterRejects) {
    // Accept only large batches
    auto large_filter = [](const DataBatch& batch) {
        return batch.size() > 100;
    };
    
    FilterNode node("large_filter", large_filter);
    
    std::vector<double> small_data = {1.0, 2.0};
    DataBatch input(0, small_data);
    DataBatch output = node.process(input);
    
    EXPECT_TRUE(output.empty());
}

// ============================================================================
// ExportNode Tests
// ============================================================================

TEST(ExportNodeTest, Construction) {
    ExportNode node("test_sink", "file", "/output/result.dat");
    
    EXPECT_EQ(node.name(), "test_sink");
    EXPECT_EQ(node.sinkType(), "file");
    EXPECT_EQ(node.outputPath(), "/output/result.dat");
}

TEST(ExportNodeTest, WriteAndFlush) {
    ExportNode node("test_sink", "memory");
    
    std::vector<double> data = {1.0, 2.0, 3.0};
    DataBatch batch(0, data);
    
    EXPECT_NO_THROW(node.write(batch));
    EXPECT_NO_THROW(node.flush());
}

TEST(ExportNodeTest, ProcessReturnsData) {
    ExportNode node("test_sink", "memory");
    
    std::vector<double> data = {1.0, 2.0, 3.0};
    DataBatch input(0, data);
    DataBatch output = node.process(input);
    
    EXPECT_EQ(output.data(), data);
}

// ============================================================================
// Node Validation Tests
// ============================================================================

TEST(NodeValidationTest, ValidateInputAcceptsNonEmpty) {
    ProcessNode node("test", nullptr);
    
    std::vector<double> data = {1.0};
    DataBatch batch(0, data);
    
    EXPECT_TRUE(node.validateInput(batch));
}

TEST(NodeValidationTest, ValidateInputRejectsEmpty) {
    ProcessNode node("test", nullptr);
    
    DataBatch empty_batch;
    EXPECT_FALSE(node.validateInput(empty_batch));
}
