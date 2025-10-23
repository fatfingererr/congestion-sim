#!/bin/bash
# CongestionSim Complete Test Execution Script
# 
# This script runs the complete test matrix and generates all output formats.

set -e  # Exit on any error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Logging functions
log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Default configuration
CONFIG_FILE="config.yml"
OUTPUT_DIR="results"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
RUN_ID="run_${TIMESTAMP}"

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        -c|--config)
            CONFIG_FILE="$2"
            shift 2
            ;;
        -o|--output)
            OUTPUT_DIR="$2"
            shift 2
            ;;
        --only-protos)
            ONLY_PROTOS="$2"
            shift 2
            ;;
        --only-delays)
            ONLY_DELAYS="$2"
            shift 2
            ;;
        --only-losses)
            ONLY_LOSSES="$2"
            shift 2
            ;;
        --repeat)
            REPEAT="$2"
            shift 2
            ;;
        --dry-run)
            DRY_RUN=1
            shift
            ;;
        -y|--yes)
            AUTO_YES=1
            shift
            ;;
        -h|--help)
            echo "Usage: $0 [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  -c, --config FILE     Configuration file (default: config.yml)"
            echo "  -o, --output DIR      Output directory (default: results)"
            echo "  --only-protos LIST    Only test specified protocols (e.g., 'TCP KCP_FAST')"
            echo "  --only-delays LIST    Only test specified delays (e.g., '10 100')"
            echo "  --only-losses LIST    Only test specified loss rates (e.g., '0.0 0.05')"
            echo "  --repeat N            Repeat each test N times"
            echo "  --dry-run             Show what would be run without executing"
            echo "  -y, --yes             Auto-confirm execution (non-interactive mode)"
            echo "  -h, --help            Show this help message"
            exit 0
            ;;
        *)
            log_error "Unknown option: $1"
            exit 1
            ;;
    esac
done

# Check prerequisites
check_prerequisites() {
    log_info "Checking prerequisites..."
    
    # Check if in project root
    if [ ! -f "$CONFIG_FILE" ]; then
        log_error "Configuration file '$CONFIG_FILE' not found"
        log_info "Please run this script from the project root or specify config with -c"
        exit 1
    fi
    
    # Check if virtual environment is activated
    if [ -z "$VIRTUAL_ENV" ]; then
        log_warning "Virtual environment not detected"
        if [ -f "venv/bin/activate" ]; then
            log_info "Activating virtual environment..."
            source venv/bin/activate
        else
            log_error "Virtual environment not found. Please run setup_env.sh first"
            exit 1
        fi
    fi
    
    # Check if Python packages are available
    if ! python3 -c "import bench" 2>/dev/null; then
        log_error "CongestionSim package not found. Please run setup_env.sh first"
        exit 1
    fi
    
    # Check packet capture permissions
    python3 -c "
from bench.utils import check_pcap_permissions
has_permission, msg = check_pcap_permissions()
if not has_permission:
    print('WARNING: ' + msg)
    print('Packet capture may not work properly')
else:
    print('✓ Packet capture permissions OK')
"
    
    log_success "Prerequisites check completed"
}

# Prepare output directories
prepare_output() {
    log_info "Preparing output directories..."
    
    # Create timestamped run directory
    RUN_DIR="${OUTPUT_DIR}/${RUN_ID}"
    mkdir -p "$RUN_DIR"/{csv,logs,raw_pcaps}
    
    # Note: Global output directories are no longer created
    # All outputs should go to run-specific directories
    
    log_info "Output directory: $RUN_DIR"
}

# Generate file paths
generate_paths() {
    CSV_FILE="${RUN_DIR}/csv/benchmark_results_${TIMESTAMP}.csv"
    MD_FILE="${RUN_DIR}/benchmark_report_${TIMESTAMP}.md"
    EXCEL_FILE="${RUN_DIR}/benchmark_results_${TIMESTAMP}.xlsx"
    LOG_FILE="${RUN_DIR}/logs/orchestrator_${TIMESTAMP}.log"
}

# Build orchestrator command
build_command() {
    local cmd="python3 -m bench.orchestrator"
    cmd="$cmd --config $CONFIG_FILE"
    cmd="$cmd --log-file $LOG_FILE"
    cmd="$cmd --out-csv $CSV_FILE"
    cmd="$cmd --out-md $MD_FILE"
    cmd="$cmd --out-excel $EXCEL_FILE"
    cmd="$cmd --pcap-dir ${RUN_DIR}/raw_pcaps"

    # Add filtering options if specified
    if [ -n "$ONLY_PROTOS" ]; then
        cmd="$cmd --only-protos $ONLY_PROTOS"
    fi

    if [ -n "$ONLY_DELAYS" ]; then
        cmd="$cmd --only-delays $ONLY_DELAYS"
    fi

    if [ -n "$ONLY_LOSSES" ]; then
        cmd="$cmd --only-losses $ONLY_LOSSES"
    fi

    if [ -n "$REPEAT" ]; then
        cmd="$cmd --repeat $REPEAT"
    fi

    echo "$cmd"
}

# Show test configuration
show_config() {
    log_info "Test Configuration:"
    echo "  Config file: $CONFIG_FILE"
    echo "  Output directory: $RUN_DIR"
    echo "  Run ID: $RUN_ID"
    
    if [ -n "$ONLY_PROTOS" ]; then
        echo "  Protocols: $ONLY_PROTOS"
    fi
    
    if [ -n "$ONLY_DELAYS" ]; then
        echo "  Delays: $ONLY_DELAYS"
    fi
    
    if [ -n "$ONLY_LOSSES" ]; then
        echo "  Loss rates: $ONLY_LOSSES"
    fi
    
    if [ -n "$REPEAT" ]; then
        echo "  Repetitions: $REPEAT"
    fi
    
    echo "  Output files:"
    echo "    CSV: $CSV_FILE"
    echo "    Markdown: $MD_FILE"
    echo "    Excel: $EXCEL_FILE"
    echo "    Log: $LOG_FILE"
}

# Run the benchmark
run_benchmark() {
    local cmd=$(build_command)
    
    log_info "Starting benchmark execution..."
    log_info "Command: $cmd"
    
    if [ -n "$DRY_RUN" ]; then
        log_info "DRY RUN: Would execute the above command"
        return 0
    fi
    
    # Record start time
    local start_time=$(date +%s)
    
    # Execute the benchmark
    if eval "$cmd"; then
        local end_time=$(date +%s)
        local duration=$((end_time - start_time))
        log_success "Benchmark completed successfully in ${duration} seconds"
        return 0
    else
        log_error "Benchmark execution failed"
        return 1
    fi
}

# Generate summary
generate_summary() {
    log_info "Generating execution summary..."
    
    local summary_file="${RUN_DIR}/execution_summary.txt"
    
    cat > "$summary_file" << EOF
CongestionSim Benchmark Execution Summary
=========================================

Run ID: $RUN_ID
Timestamp: $(date)
Configuration: $CONFIG_FILE
Output Directory: $RUN_DIR

Command executed:
$(build_command)

Output Files:
- CSV Results: $CSV_FILE
- Markdown Report: $MD_FILE
- Excel Report: $EXCEL_FILE
- Execution Log: $LOG_FILE

System Information:
- Hostname: $(hostname)
- OS: $(cat /etc/redhat-release 2>/dev/null || echo "Unknown")
- Python: $(python3 --version)
- Working Directory: $(pwd)

Network Interfaces:
$(ip addr show | grep -E '^[0-9]+:' | awk '{print $2}' | sed 's/:$//' | sed 's/^/- /')

EOF
    
    if [ -f "$CSV_FILE" ]; then
        echo "" >> "$summary_file"
        echo "Test Results Summary:" >> "$summary_file"
        echo "- Total tests: $(tail -n +2 "$CSV_FILE" | wc -l)" >> "$summary_file"
        echo "- Results file size: $(ls -lh "$CSV_FILE" | awk '{print $5}')" >> "$summary_file"
    fi
    
    log_success "Summary saved to: $summary_file"
}

# Cleanup function
cleanup() {
    log_info "Cleaning up..."
    
    # Kill any remaining processes
    pkill -f "bench.orchestrator" 2>/dev/null || true
    pkill -f "bench.server" 2>/dev/null || true
    pkill -f "bench.client" 2>/dev/null || true
    
    # Remove any temporary files
    rm -f /tmp/congestion-sim-* 2>/dev/null || true
}

# Signal handlers
trap cleanup EXIT
trap 'log_error "Interrupted by user"; exit 130' INT TERM

# Main execution
main() {
    log_info "CongestionSim Complete Test Execution"
    echo "======================================"
    echo
    
    # Run all setup and execution steps
    check_prerequisites
    prepare_output
    generate_paths
    show_config
    echo
    
    # Confirm execution unless dry run or auto-yes
    if [ -z "$DRY_RUN" ] && [ -z "$AUTO_YES" ]; then
        read -p "Proceed with benchmark execution? [y/N] " -n 1 -r
        echo
        if [[ ! $REPLY =~ ^[Yy]$ ]]; then
            log_info "Execution cancelled by user"
            exit 0
        fi
    elif [ -n "$AUTO_YES" ]; then
        log_info "Auto-confirm enabled, proceeding with execution..."
    fi
    
    # Execute benchmark
    if run_benchmark; then
        echo
        generate_summary
        echo
        log_success "All tasks completed successfully!"
        echo
        log_info "Results available in: $RUN_DIR"
        
        # Show quick results if CSV exists
        if [ -f "$CSV_FILE" ] && [ -z "$DRY_RUN" ]; then
            echo
            log_info "Quick Results Preview:"
            echo "协定,模擬延遲(ms),網路丟包率(%),P50延遲(ms),P99延遲(ms),應用吞吐率(Mbps)"
            head -6 "$CSV_FILE" | tail -5 | cut -d',' -f1-6
        fi
    else
        log_error "Benchmark execution failed. Check logs for details: $LOG_FILE"
        exit 1
    fi
}

# Execute main function
main "$@"