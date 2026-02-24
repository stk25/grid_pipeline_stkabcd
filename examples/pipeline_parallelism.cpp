/**
 * @file pipeline_parallelism.cpp
 * @brief Example demonstrating pipeline parallelism (chunk-by-chunk processing)
 * 
 * This example shows:
 * - Configuring chunk-based processing
 * - Using PipelineExecutor for overlapped execution
 * - Processing large datasets efficiently
 */

#include <grid_pipeline.hpp>
#include <iostream>
#include <random>
#include <chrono>

using namespace grid::pipeline;

// Generate sample data
std::vector<double> generateData(size_t count) {
    std::vector<double> data(count);
    std::random_device rd;
    std::mt19937 gen(rd());
    std::uniform_real_distribution<> dis(0.0, 100.0);
    
    for (size_t i = 0; i < count; ++i) {
        data[i] = dis(gen);
    }
    return data;
}

int main() {
    std::cout << "=== GRID Pipeline Parallelism Example ===" << std::endl;
    
    // Create workflow with chunk configuration
    WorkflowConfig config;
    config.execution_mode = "parallel";
    config.chunk_config.chunk_size = 10000;
    config.chunk_config.max_in_flight = 4;
    config.chunk_config.adaptive = true;
    
    Workflow workflow("parallel-example", config);
    
    // Stage 1: Extract - simulates data extraction
    auto extract = std::make_shared<ProcessNode>("extract",
        [](const DataBatch& batch) {
            // Simulate extraction work
            DataBatch result(batch.id(), batch.data());
            std::cout << "  [Extract] Processing chunk " << batch.id() << std::endl;
            return result;
        });
    
    // Stage 2: Transform - applies calibration
    auto calibrate = std::make_shared<ProcessNode>("calibrate",
        [](const DataBatch& batch) {
            DataBatch result(batch.id(), batch.data());
            // Apply calibration: y = 2.5x + 10
            for (auto& val : result.data()) {
                val = 2.5 * val + 10.0;
            }
            std::cout << "  [Calibrate] Processing chunk " << batch.id() << std::endl;
            return result;
        });
    
    // Stage 3: Filter - quality filtering
    auto filter = std::make_shared<ProcessNode>("filter",
        [](const DataBatch& batch) {
            std::vector<double> filtered;
            for (const auto& val : batch.data()) {
                if (val >= 20.0 && val <= 250.0) {
                    filtered.push_back(val);
                }
            }
            std::cout << "  [Filter] Chunk " << batch.id() 
                      << ": kept " << filtered.size() << "/" << batch.size() << std::endl;
            return DataBatch(batch.id(), filtered);
        });
    
    // Stage 4: Output - write results
    auto output = std::make_shared<ExportNode>("output", "memory", "");
    
    // Build workflow
    workflow.addNode(extract);
    workflow.addNode(calibrate);
    workflow.addNode(filter);
    workflow.addNode(output);
    
    workflow.connect("extract", "calibrate", EdgeMode::STREAM);
    workflow.connect("calibrate", "filter", EdgeMode::STREAM);
    workflow.connect("filter", "output", EdgeMode::STREAM);
    
    // Validate
    auto validation = workflow.validate();
    if (!validation.valid) {
        std::cerr << "Validation failed: " << validation.message << std::endl;
        return 1;
    }
    
    // Generate large dataset
    const size_t DATA_SIZE = 100000;
    std::cout << "\nGenerating " << DATA_SIZE << " data points..." << std::endl;
    auto data = generateData(DATA_SIZE);
    
    // Create executor with chunking (pipeline parallelism)
    PipelineExecutor executor(config.chunk_config.chunk_size, 
                              config.chunk_config.max_in_flight);
    
    std::cout << "\nExecuting workflow with pipeline parallelism:" << std::endl;
    std::cout << "  Chunk size: " << executor.chunkSize() << std::endl;
    std::cout << "  Max in-flight: " << executor.maxInFlight() << std::endl;
    
    // Execute with timing
    auto start = std::chrono::high_resolution_clock::now();
    auto result = executor.execute(workflow, data);
    auto end = std::chrono::high_resolution_clock::now();
    
    double duration = std::chrono::duration<double>(end - start).count();
    
    // Results
    std::cout << "\n=== Execution Results ===" << std::endl;
    std::cout << "Success: " << (result.success ? "Yes" : "No") << std::endl;
    std::cout << "Message: " << result.message << std::endl;
    std::cout << "Total processed: " << result.total_processed << std::endl;
    std::cout << "Duration: " << duration << " seconds" << std::endl;
    std::cout << "Throughput: " << (DATA_SIZE / duration) << " items/second" << std::endl;
    
    return result.success ? 0 : 1;
}
