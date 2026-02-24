/**
 * @file data_processing.cpp
 * @brief Real-world data processing example (GRID-style processing)
 * 
 * This example demonstrates a realistic data processing workflow similar to
 * GRID satellite data processing:
 * - Packet extraction
 * - Data unpacking
 * - Energy calibration
 * - Event filtering
 * - Output formatting
 */

#include <grid_pipeline.hpp>
#include <iostream>
#include <fstream>
#include <random>
#include <cmath>

using namespace grid::pipeline;

// Simulate raw packet data
struct RawPacket {
    uint32_t timestamp;
    uint16_t channel;
    uint16_t adc_value;
};

// Generate simulated GRID-style data
std::vector<double> generateGridData(size_t num_events) {
    std::vector<double> data;
    std::random_device rd;
    std::mt19937 gen(rd());
    
    // ADC values typically 0-4095 (12-bit)
    std::uniform_int_distribution<> adc_dist(0, 4095);
    // Channels 0-3
    std::uniform_int_distribution<> channel_dist(0, 3);
    
    for (size_t i = 0; i < num_events; ++i) {
        // Pack: [timestamp, channel, adc_value] as doubles
        data.push_back(static_cast<double>(i));  // timestamp
        data.push_back(static_cast<double>(channel_dist(gen)));  // channel
        data.push_back(static_cast<double>(adc_dist(gen)));  // adc
    }
    
    return data;
}

// Energy calibration coefficients (per channel)
const double EC_COEF_A[] = {0.5, 0.48, 0.52, 0.49};  // Linear term
const double EC_COEF_B[] = {10.0, 9.5, 10.5, 9.8};   // Offset

// ADC to Energy conversion
double adcToEnergy(double adc, int channel) {
    return EC_COEF_A[channel] * adc + EC_COEF_B[channel];
}

int main() {
    std::cout << "=== GRID Data Processing Workflow Example ===" << std::endl;
    
    // Workflow configuration
    WorkflowConfig config;
    config.execution_mode = "parallel";
    config.chunk_config.chunk_size = 5000;  // 5000 events per chunk
    config.chunk_config.max_in_flight = 4;
    
    Workflow workflow("grid-processing", config);
    
    // Stage 1: Packet Extractor
    // Extracts packets from raw data stream
    auto extractor = std::make_shared<ProcessNode>("packet_extractor",
        [](const DataBatch& batch) {
            std::cout << "[Extractor] Processing " << batch.size() / 3 << " packets" << std::endl;
            return batch;  // Pass through (real impl would parse binary)
        });
    
    // Stage 2: Data Unpacker  
    // Unpacks packet fields
    auto unpacker = std::make_shared<ProcessNode>("data_unpacker",
        [](const DataBatch& batch) {
            // Data is already "unpacked" as doubles
            std::cout << "[Unpacker] Unpacked " << batch.size() / 3 << " events" << std::endl;
            return batch;
        });
    
    // Stage 3: Energy Calibrator
    // Converts ADC values to energy (keV)
    auto calibrator = std::make_shared<ProcessNode>("energy_calibrator",
        [](const DataBatch& batch) {
            std::vector<double> calibrated;
            const auto& data = batch.data();
            
            for (size_t i = 0; i + 2 < data.size(); i += 3) {
                double timestamp = data[i];
                int channel = static_cast<int>(data[i + 1]);
                double adc = data[i + 2];
                
                // Apply energy calibration
                double energy = adcToEnergy(adc, channel);
                
                // Store calibrated data
                calibrated.push_back(timestamp);
                calibrated.push_back(static_cast<double>(channel));
                calibrated.push_back(energy);  // Now in keV
            }
            
            std::cout << "[Calibrator] Calibrated " << calibrated.size() / 3 << " events" << std::endl;
            return DataBatch(batch.id(), calibrated);
        });
    
    // Stage 4: Quality Filter
    // Filters events by energy range (10-2000 keV typical for GRID)
    auto filter = std::make_shared<ProcessNode>("quality_filter",
        [](const DataBatch& batch) {
            std::vector<double> filtered;
            const auto& data = batch.data();
            
            size_t total_events = 0;
            size_t passed_events = 0;
            
            for (size_t i = 0; i + 2 < data.size(); i += 3) {
                double energy = data[i + 2];
                total_events++;
                
                // Energy filter: 10-2000 keV
                if (energy >= 10.0 && energy <= 2000.0) {
                    filtered.push_back(data[i]);      // timestamp
                    filtered.push_back(data[i + 1]);  // channel
                    filtered.push_back(energy);        // energy
                    passed_events++;
                }
            }
            
            std::cout << "[Filter] Passed " << passed_events << "/" << total_events 
                      << " events (" << (100.0 * passed_events / total_events) << "%)" << std::endl;
            return DataBatch(batch.id(), filtered);
        });
    
    // Stage 5: Output Formatter
    // Formats data for output (e.g., FITS file)
    auto formatter = std::make_shared<ExportNode>("output_formatter", "fits", "output.fits");
    
    // Build workflow
    workflow.addNode(extractor);
    workflow.addNode(unpacker);
    workflow.addNode(calibrator);
    workflow.addNode(filter);
    workflow.addNode(formatter);
    
    workflow.connect("packet_extractor", "data_unpacker", EdgeMode::STREAM);
    workflow.connect("data_unpacker", "energy_calibrator", EdgeMode::BATCH);
    workflow.connect("energy_calibrator", "quality_filter", EdgeMode::STREAM);
    workflow.connect("quality_filter", "output_formatter", EdgeMode::BATCH);
    
    // Validate
    auto validation = workflow.validate();
    if (!validation.valid) {
        std::cerr << "Workflow validation failed: " << validation.message << std::endl;
        return 1;
    }
    
    // Generate test data
    const size_t NUM_EVENTS = 50000;
    std::cout << "\nGenerating " << NUM_EVENTS << " simulated GRID events..." << std::endl;
    auto data = generateGridData(NUM_EVENTS);
    
    // Execute with PipelineExecutor for chunk-by-chunk processing
    PipelineExecutor executor(config.chunk_config.chunk_size * 3,  // 3 doubles per event
                              config.chunk_config.max_in_flight);
    
    std::cout << "\nExecuting GRID processing workflow with pipeline parallelism..." << std::endl;
    std::cout << "================================================" << std::endl;
    
    auto result = executor.execute(workflow, data);
    
    // Results
    std::cout << "\n================================================" << std::endl;
    std::cout << "=== Processing Results ===" << std::endl;
    std::cout << "Success: " << (result.success ? "Yes" : "No") << std::endl;
    std::cout << "Message: " << result.message << std::endl;
    std::cout << "Duration: " << result.duration_seconds << " seconds" << std::endl;
    std::cout << "Events processed: " << NUM_EVENTS << std::endl;
    std::cout << "Throughput: " << (NUM_EVENTS / result.duration_seconds) << " events/sec" << std::endl;
    
    return result.success ? 0 : 1;
}
