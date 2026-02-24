/**
 * @file basic_workflow.cpp
 * @brief Basic example showing how to create and run a simple workflow
 * 
 * This example demonstrates:
 * - Creating nodes (Load, Process, Export)
 * - Connecting nodes with edges
 * - Running the workflow
 */

#include <grid_pipeline.hpp>
#include <iostream>
#include <cmath>

using namespace grid::pipeline;

int main() {
    std::cout << "=== GRID Workflow Basic Example ===" << std::endl;
    
    // Create a workflow
    Workflow workflow("basic-example");
    
    // Create nodes
    // 1. Load node - reads/loads data
    auto source = std::make_shared<LoadNode>("data_source", "file", "input/*.dat");
    
    // 2. Process node - doubles each value
    auto transform = std::make_shared<ProcessNode>("doubler", 
        [](const DataBatch& batch) {
            DataBatch result(batch.id(), batch.data());
            for (auto& val : result.data()) {
                val *= 2.0;
            }
            return result;
        });
    
    // 3. Filter node - keeps only positive values
    auto filter = std::make_shared<FilterNode>("positive_filter",
        [](const DataBatch& batch) {
            // Keep batch if average is positive
            if (batch.empty()) return false;
            double sum = 0;
            for (const auto& val : batch.data()) {
                sum += val;
            }
            return (sum / batch.size()) > 0;
        });
    
    // 4. Export node - writes/exports results
    auto sink = std::make_shared<ExportNode>("output_sink", "file", "output/result.dat");
    
    // Add nodes to workflow
    workflow.addNode(source);
    workflow.addNode(transform);
    workflow.addNode(filter);
    workflow.addNode(sink);
    
    // Connect nodes with edges
    workflow.connect("data_source", "doubler", EdgeMode::SYNC);
    workflow.connect("doubler", "positive_filter", EdgeMode::SYNC);
    workflow.connect("positive_filter", "output_sink", EdgeMode::SYNC);
    
    // Validate workflow
    auto validation = workflow.validate();
    if (!validation.valid) {
        std::cerr << "Workflow validation failed: " << validation.message << std::endl;
        return 1;
    }
    std::cout << "Workflow validation: " << validation.message << std::endl;
    
    // Compile workflow
    auto plan = workflow.compile(1);
    std::cout << "Compiled workflow with " << plan.numStages() << " stages" << std::endl;
    
    // Run workflow
    auto result = workflow.run();
    
    // Print results
    std::cout << "\n=== Results ===" << std::endl;
    std::cout << "Success: " << (result.success ? "Yes" : "No") << std::endl;
    std::cout << "Message: " << result.message << std::endl;
    std::cout << "Total processed: " << result.total_processed << std::endl;
    std::cout << "Duration: " << result.duration_seconds << " seconds" << std::endl;
    
    return result.success ? 0 : 1;
}
