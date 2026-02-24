/**
 * @file monitor.hpp
 * @brief Monitoring and metrics collection for workflow execution
 */

#pragma once

#include "common.hpp"
#include <string>
#include <map>
#include <chrono>
#include <functional>
#include <vector>
#include <atomic>
#include <mutex>
#include <iomanip>
#include <iostream>

namespace grid {
namespace pipeline {

// Forward declaration
class Workflow;

/**
 * @brief Types of metrics that can be collected
 */
enum class MetricType {
    COUNTER,      ///< Incrementing counter (e.g., items processed)
    GAUGE,        ///< Point-in-time value (e.g., queue depth)
    HISTOGRAM,    ///< Distribution of values (e.g., latencies)
    TIMER         ///< Duration measurements
};

/**
 * @brief A single metric value
 */
struct Metric {
    std::string name;
    MetricType type;
    double value;
    std::chrono::system_clock::time_point timestamp;
    std::map<std::string, std::string> labels;
    
    Metric() : type(MetricType::COUNTER), value(0) {}
    
    Metric(const std::string& n, MetricType t, double v)
        : name(n), type(t), value(v), timestamp(std::chrono::system_clock::now()) {}
};

/**
 * @brief Alert severity levels
 */
enum class AlertSeverity {
    INFO,
    WARNING,
    ERROR,
    CRITICAL
};

/**
 * @brief An alert triggered by monitoring conditions
 */
struct Alert {
    std::string name;
    std::string message;
    AlertSeverity severity;
    std::chrono::system_clock::time_point timestamp;
    bool acknowledged = false;
    
    Alert() : severity(AlertSeverity::INFO) {}
    
    Alert(const std::string& n, const std::string& msg, AlertSeverity sev)
        : name(n), message(msg), severity(sev), 
          timestamp(std::chrono::system_clock::now()) {}
};

/**
 * @brief Configuration for alert thresholds
 */
struct AlertThreshold {
    std::string metricName;
    double warningThreshold;
    double errorThreshold;
    double criticalThreshold;
    
    AlertThreshold() : warningThreshold(0), errorThreshold(0), criticalThreshold(0) {}
    
    AlertThreshold(const std::string& name, double warn, double err, double crit)
        : metricName(name), warningThreshold(warn), 
          errorThreshold(err), criticalThreshold(crit) {}
};

/**
 * @brief Workflow execution statistics
 */
struct WorkflowStats {
    size_t totalItemsProcessed = 0;
    size_t totalErrors = 0;
    double avgLatencyMs = 0.0;
    double maxLatencyMs = 0.0;
    double minLatencyMs = 0.0;
    double throughputPerSec = 0.0;
    std::chrono::system_clock::time_point startTime;
    std::chrono::system_clock::time_point lastUpdateTime;
    
    WorkflowStats() {
        startTime = std::chrono::system_clock::now();
        lastUpdateTime = startTime;
    }
};

/**
 * @brief Monitors workflow execution and collects metrics
 * 
 * The Monitor class provides:
 * - Real-time metrics collection
 * - Alert generation based on thresholds
 * - Workflow lifecycle tracking
 * - Performance statistics
 */
class Monitor {
public:
    /**
     * @brief Construct a Monitor
     */
    Monitor() : running_(false), totalProcessed_(0), totalErrors_(0) {}
    
    /**
     * @brief Start monitoring
     */
    void start() {
        running_ = true;
        stats_.startTime = std::chrono::system_clock::now();
        
        if (onStart_) {
            onStart_();
        }
    }
    
    /**
     * @brief Stop monitoring
     */
    void stop() {
        running_ = false;
        
        if (onStop_) {
            onStop_();
        }
    }
    
    /**
     * @brief Check if monitoring is active
     */
    bool isRunning() const {
        return running_;
    }
    
    /**
     * @brief Record a metric value
     */
    void recordMetric(const std::string& name, double value, MetricType type = MetricType::GAUGE) {
        std::lock_guard<std::recursive_mutex> lock(mutex_);
        
        Metric metric(name, type, value);
        metrics_[name] = metric;
        
        // Check thresholds
        checkThresholds(name, value);
        
        if (onMetricRecorded_) {
            onMetricRecorded_(metric);
        }
    }
    
    /**
     * @brief Increment a counter metric
     */
    void incrementCounter(const std::string& name, size_t delta = 1) {
        std::lock_guard<std::recursive_mutex> lock(mutex_);
        
        if (metrics_.find(name) == metrics_.end()) {
            metrics_[name] = Metric(name, MetricType::COUNTER, 0);
        }
        metrics_[name].value += delta;
        metrics_[name].timestamp = std::chrono::system_clock::now();
    }
    
    /**
     * @brief Record an item processed
     */
    void recordItemProcessed() {
        totalProcessed_++;
        incrementCounter("items_processed");
        updateThroughput();
    }
    
    /**
     * @brief Record an error
     */
    void recordError(const std::string& errorType = "unknown") {
        totalErrors_++;
        incrementCounter("errors_total");
        incrementCounter("errors_" + errorType);
        
        // Check error rate threshold
        double errorRate = static_cast<double>(totalErrors_) / 
                          std::max(size_t(1), totalProcessed_.load());
        if (errorRate > 0.1) {  // >10% error rate
            triggerAlert("high_error_rate", 
                        "Error rate exceeded 10%: " + std::to_string(errorRate * 100) + "%",
                        AlertSeverity::WARNING);
        }
    }
    
    /**
     * @brief Record latency for an operation
     */
    void recordLatency(double latencyMs) {
        {
            std::lock_guard<std::recursive_mutex> lock(mutex_);
            
            latencies_.push_back(latencyMs);
            
            // Update stats
            stats_.lastUpdateTime = std::chrono::system_clock::now();
            if (stats_.minLatencyMs == 0 || latencyMs < stats_.minLatencyMs) {
                stats_.minLatencyMs = latencyMs;
            }
            if (latencyMs > stats_.maxLatencyMs) {
                stats_.maxLatencyMs = latencyMs;
            }
            
            // Calculate average
            double sum = 0;
            for (double l : latencies_) {
                sum += l;
            }
            stats_.avgLatencyMs = sum / latencies_.size();
            
            // Record metric without calling recordMetric to avoid deadlock
            Metric metric("latency_ms", MetricType::HISTOGRAM, latencyMs);
            metrics_["latency_ms"] = metric;
        }
    }
    
    /**
     * @brief Get a metric value
     */
    double getMetric(const std::string& name) const {
        std::lock_guard<std::recursive_mutex> lock(mutex_);
        auto it = metrics_.find(name);
        if (it != metrics_.end()) {
            return it->second.value;
        }
        return 0.0;
    }
    
    /**
     * @brief Get all metrics
     */
    std::map<std::string, Metric> getAllMetrics() const {
        std::lock_guard<std::recursive_mutex> lock(mutex_);
        return metrics_;
    }
    
    /**
     * @brief Set an alert threshold
     */
    void setThreshold(const AlertThreshold& threshold) {
        std::lock_guard<std::recursive_mutex> lock(mutex_);
        thresholds_[threshold.metricName] = threshold;
    }
    
    /**
     * @brief Trigger an alert manually
     */
    void triggerAlert(const std::string& name, const std::string& message, 
                     AlertSeverity severity = AlertSeverity::WARNING) {
        std::lock_guard<std::recursive_mutex> lock(mutex_);
        
        Alert alert(name, message, severity);
        alerts_.push_back(alert);
        
        if (onAlert_) {
            onAlert_(alert);
        }
    }
    
    /**
     * @brief Get all alerts
     */
    std::vector<Alert> getAlerts() const {
        std::lock_guard<std::recursive_mutex> lock(mutex_);
        return alerts_;
    }
    
    /**
     * @brief Get unacknowledged alerts
     */
    std::vector<Alert> getActiveAlerts() const {
        std::lock_guard<std::recursive_mutex> lock(mutex_);
        std::vector<Alert> active;
        for (const auto& alert : alerts_) {
            if (!alert.acknowledged) {
                active.push_back(alert);
            }
        }
        return active;
    }
    
    /**
     * @brief Acknowledge an alert
     */
    void acknowledgeAlert(size_t index) {
        std::lock_guard<std::recursive_mutex> lock(mutex_);
        if (index < alerts_.size()) {
            alerts_[index].acknowledged = true;
        }
    }
    
    /**
     * @brief Get workflow statistics
     */
    WorkflowStats getStats() const {
        std::lock_guard<std::recursive_mutex> lock(mutex_);
        WorkflowStats s = stats_;
        s.totalItemsProcessed = totalProcessed_;
        s.totalErrors = totalErrors_;
        return s;
    }
    
    /**
     * @brief Get total items processed
     */
    size_t getTotalProcessed() const {
        return totalProcessed_;
    }
    
    /**
     * @brief Get total errors
     */
    size_t getTotalErrors() const {
        return totalErrors_;
    }
    
    /**
     * @brief Set callback for when monitoring starts
     */
    void onStart(std::function<void()> callback) {
        onStart_ = callback;
    }
    
    /**
     * @brief Set callback for when monitoring stops
     */
    void onStop(std::function<void()> callback) {
        onStop_ = callback;
    }
    
    /**
     * @brief Set callback for when a metric is recorded
     */
    void onMetricRecorded(std::function<void(const Metric&)> callback) {
        onMetricRecorded_ = callback;
    }
    
    /**
     * @brief Set callback for when an alert is triggered
     */
    void onAlert(std::function<void(const Alert&)> callback) {
        onAlert_ = callback;
    }
    
    /**
     * @brief Reset all metrics and stats
     */
    void reset() {
        std::lock_guard<std::recursive_mutex> lock(mutex_);
        metrics_.clear();
        alerts_.clear();
        latencies_.clear();
        totalProcessed_ = 0;
        totalErrors_ = 0;
        stats_ = WorkflowStats();
    }

private:
    std::atomic<bool> running_;
    std::atomic<size_t> totalProcessed_;
    std::atomic<size_t> totalErrors_;
    
    mutable std::recursive_mutex mutex_;
    std::map<std::string, Metric> metrics_;
    std::map<std::string, AlertThreshold> thresholds_;
    std::vector<Alert> alerts_;
    std::vector<double> latencies_;
    WorkflowStats stats_;
    
    std::function<void()> onStart_;
    std::function<void()> onStop_;
    std::function<void(const Metric&)> onMetricRecorded_;
    std::function<void(const Alert&)> onAlert_;
    
    void checkThresholds(const std::string& name, double value) {
        auto it = thresholds_.find(name);
        if (it == thresholds_.end()) {
            return;
        }
        
        const auto& threshold = it->second;
        
        if (value >= threshold.criticalThreshold && threshold.criticalThreshold > 0) {
            triggerAlert(name + "_critical", 
                        name + " exceeded critical threshold: " + std::to_string(value),
                        AlertSeverity::CRITICAL);
        } else if (value >= threshold.errorThreshold && threshold.errorThreshold > 0) {
            triggerAlert(name + "_error",
                        name + " exceeded error threshold: " + std::to_string(value),
                        AlertSeverity::ERROR);
        } else if (value >= threshold.warningThreshold && threshold.warningThreshold > 0) {
            triggerAlert(name + "_warning",
                        name + " exceeded warning threshold: " + std::to_string(value),
                        AlertSeverity::WARNING);
        }
    }
    
    void updateThroughput() {
        auto now = std::chrono::system_clock::now();
        auto elapsed = std::chrono::duration_cast<std::chrono::seconds>(
            now - stats_.startTime).count();
        
        if (elapsed > 0) {
            stats_.throughputPerSec = static_cast<double>(totalProcessed_) / elapsed;
        }
    }
};

/**
 * @brief Monitors and reports node-level execution timing
 * 
 * The TimingMonitor class tracks execution time for each node in a workflow.
 * It uses node lifecycle callbacks to capture start and end timestamps,
 * then computes and reports per-node durations.
 */
class TimingMonitor {
public:
    /**
     * @brief Construct a TimingMonitor
     */
    TimingMonitor() : enabled_(true) {}
    
    /**
     * @brief Record node start time
     */
    void recordNodeStart(const std::string& node_name) {
        if (!enabled_) return;
        
        std::lock_guard<std::mutex> lock(mutex_);
        node_start_times_[node_name] = std::chrono::high_resolution_clock::now();
    }
    
    /**
     * @brief Record node stop time and calculate duration
     */
    void recordNodeStop(const std::string& node_name) {
        if (!enabled_) return;
        
        auto end_time = std::chrono::high_resolution_clock::now();
        
        std::lock_guard<std::mutex> lock(mutex_);
        auto it = node_start_times_.find(node_name);
        if (it != node_start_times_.end()) {
            auto duration = std::chrono::duration<double>(end_time - it->second).count();
            node_durations_[node_name] = duration;
        }
    }
    
    /**
     * @brief Get duration for a specific node
     */
    double getNodeDuration(const std::string& node_name) const {
        std::lock_guard<std::mutex> lock(mutex_);
        auto it = node_durations_.find(node_name);
        if (it != node_durations_.end()) {
            return it->second;
        }
        return 0.0;
    }
    
    /**
     * @brief Get all node durations
     */
    std::map<std::string, double> getAllDurations() const {
        std::lock_guard<std::mutex> lock(mutex_);
        return node_durations_;
    }
    
    /**
     * @brief Print timing report to stdout
     * 
     * Note: The "Total" row sums all individual node durations.
     * For sequential execution, this represents total processing time.
     * For parallel execution, this sum may exceed wall-clock time
     * since nodes may overlap in time.
     */
    void printReport() const {
        std::lock_guard<std::mutex> lock(mutex_);
        
        if (node_durations_.empty()) {
            std::cout << "\n=== Node Timing Report ===\n";
            std::cout << "No timing data available.\n";
            return;
        }
        
        std::cout << "\n=== Node Timing Report ===\n";
        std::cout << std::left << std::setw(30) << "Node Name" 
                  << std::right << std::setw(15) << "Duration (s)" << std::endl;
        std::cout << std::string(45, '-') << std::endl;
        
        double total_time = 0.0;
        for (const auto& pair : node_durations_) {
            std::cout << std::left << std::setw(30) << pair.first
                      << std::right << std::setw(15) << std::fixed 
                      << std::setprecision(6) << pair.second << std::endl;
            total_time += pair.second;
        }
        
        std::cout << std::string(45, '-') << std::endl;
        std::cout << std::left << std::setw(30) << "Total (sum)"
                  << std::right << std::setw(15) << std::fixed 
                  << std::setprecision(6) << total_time << std::endl;
        std::cout << std::endl;
    }
    
    /**
     * @brief Enable or disable timing
     */
    void setEnabled(bool enabled) {
        enabled_ = enabled;
    }
    
    /**
     * @brief Check if timing is enabled
     */
    bool isEnabled() const {
        return enabled_;
    }
    
    /**
     * @brief Reset all timing data
     */
    void reset() {
        std::lock_guard<std::mutex> lock(mutex_);
        node_start_times_.clear();
        node_durations_.clear();
    }

private:
    bool enabled_;
    mutable std::mutex mutex_;
    std::map<std::string, std::chrono::high_resolution_clock::time_point> node_start_times_;
    std::map<std::string, double> node_durations_;
};

} // namespace pipeline
} // namespace grid
