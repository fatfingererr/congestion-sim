#!/bin/bash
# CongestionSim Environment Setup Script for Linux/CentOS
# 
# This script sets up the complete environment for running the CongestionSim
# benchmark system on Linux (CentOS 7/8/Stream).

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

# Check if running as root
check_root() {
    if [[ $EUID -eq 0 ]]; then
        log_warning "Running as root. Some operations will be performed with elevated privileges."
        return 0
    else
        return 1
    fi
}

# Detect OS and version
detect_os() {
    if [ -f /etc/centos-release ]; then
        OS="centos"
        VERSION=$(cat /etc/centos-release | grep -oE '[0-9]+\.[0-9]+' | head -1)
        log_info "Detected CentOS $VERSION"
    elif [ -f /etc/redhat-release ]; then
        OS="rhel"
        VERSION=$(cat /etc/redhat-release | grep -oE '[0-9]+\.[0-9]+' | head -1)
        log_info "Detected RHEL $VERSION"
    else
        log_warning "OS detection failed. Assuming CentOS-compatible system."
        OS="centos"
        VERSION="unknown"
    fi
}

# Check Python version
check_python() {
    log_info "Checking Python installation..."
    
    if command -v python3 &> /dev/null; then
        PYTHON_VERSION=$(python3 --version | grep -oE '[0-9]+\.[0-9]+')
        log_info "Found Python $PYTHON_VERSION"
        
        # Check if version is >= 3.10
        if python3 -c "import sys; exit(0 if sys.version_info >= (3, 10) else 1)"; then
            PYTHON_CMD="python3"
            log_success "Python version is compatible"
        else
            log_error "Python 3.10+ is required. Current version: $PYTHON_VERSION"
            log_info "Please install Python 3.10+ or use pyenv/conda"
            exit 1
        fi
    else
        log_error "Python 3 not found. Please install Python 3.10+"
        exit 1
    fi
}

# Install system dependencies
install_system_deps() {
    log_info "Installing system dependencies..."
    
    if check_root; then
        # Install packages as root
        if [[ "$OS" == "centos" ]]; then
            yum update -y
            yum groupinstall -y "Development Tools"
            yum install -y libpcap-devel tcpdump gcc make python3-devel python3-pip
            
            # Install EPEL if needed for newer Python
            if ! rpm -qa | grep -q epel-release; then
                yum install -y epel-release
            fi
        else
            log_warning "Non-CentOS system detected. Please install manually:"
            log_info "  - libpcap-devel"
            log_info "  - tcpdump"
            log_info "  - gcc, make"
            log_info "  - python3-devel"
        fi
    else
        log_warning "Not running as root. Please install these packages manually:"
        log_info "  sudo yum install -y libpcap-devel tcpdump gcc make python3-devel python3-pip"
        read -p "Press Enter when dependencies are installed..."
    fi
}

# Set up Python virtual environment
setup_virtualenv() {
    log_info "Setting up Python virtual environment..."
    
    if [ ! -d "venv" ]; then
        $PYTHON_CMD -m venv venv
        log_success "Virtual environment created"
    else
        log_info "Virtual environment already exists"
    fi
    
    # Activate virtual environment
    source venv/bin/activate
    
    # Upgrade pip
    pip install --upgrade pip
    
    log_success "Virtual environment activated"
}

# Install Python dependencies
install_python_deps() {
    log_info "Installing Python dependencies..."
    
    if [ ! -f "requirements.txt" ]; then
        log_error "requirements.txt not found. Please run this script from the project root."
        exit 1
    fi
    
    # Install requirements
    pip install -r requirements.txt
    
    log_success "Python dependencies installed"
}

# Test uvloop availability
test_uvloop() {
    log_info "Testing uvloop availability..."
    
    if python3 -c "import uvloop; print('uvloop version:', uvloop.__version__)" 2>/dev/null; then
        log_success "uvloop is available and working"
    else
        log_error "uvloop is not available. This is required for optimal performance."
        log_info "Trying to install uvloop..."
        pip install uvloop
        
        if python3 -c "import uvloop" 2>/dev/null; then
            log_success "uvloop installed successfully"
        else
            log_error "Failed to install uvloop. Please check compilation dependencies."
            exit 1
        fi
    fi
}

# Set up packet capture permissions
setup_pcap_permissions() {
    log_info "Setting up packet capture permissions..."
    
    # Method 1: Try setcap (recommended)
    PYTHON_EXEC=$(which python3)
    
    if check_root; then
        log_info "Setting CAP_NET_RAW capability on Python executable..."
        if setcap cap_net_raw,cap_net_admin+eip "$PYTHON_EXEC" 2>/dev/null; then
            log_success "Capabilities set successfully"
            return 0
        else
            log_warning "Failed to set capabilities"
        fi
    else
        log_info "To enable packet capture, run as root:"
        log_info "  sudo setcap cap_net_raw,cap_net_admin+eip $(which python3)"
    fi
    
    # Method 2: Check for wireshark group
    if getent group wireshark >/dev/null 2>&1; then
        if groups | grep -q wireshark; then
            log_success "User is in wireshark group"
        else
            log_info "To enable packet capture via wireshark group:"
            log_info "  sudo usermod -a -G wireshark $USER"
            log_info "  Then log out and log back in"
        fi
    else
        log_info "Wireshark group not found. Install wireshark to create it:"
        log_info "  sudo yum install -y wireshark"
    fi
    
    # Method 3: Suggest sudo usage
    log_info "Alternative: Run the benchmark with sudo for packet capture"
}

# Test network interface availability
test_network_interfaces() {
    log_info "Testing network interfaces..."
    
    # Test loopback interface (always available)
    if ip addr show lo >/dev/null 2>&1; then
        log_success "Loopback interface (lo) available"
    else
        log_warning "Loopback interface not found"
    fi
    
    # List available interfaces
    log_info "Available network interfaces:"
    ip addr show | grep -E '^[0-9]+:' | awk '{print "  " $2}' | sed 's/:$//'
}

# Configure firewall
configure_firewall() {
    log_info "Configuring firewall..."
    
    if systemctl is-active --quiet firewalld; then
        log_info "Firewalld is active"
        
        if check_root; then
            # Open test ports (9000-9100)
            firewall-cmd --zone=public --add-port=9000-9100/tcp --permanent >/dev/null 2>&1 || true
            firewall-cmd --zone=public --add-port=9000-9100/udp --permanent >/dev/null 2>&1 || true
            firewall-cmd --reload >/dev/null 2>&1 || true
            log_success "Test ports (9000-9100) opened in firewall"
        else
            log_info "To open test ports manually:"
            log_info "  sudo firewall-cmd --zone=public --add-port=9000-9100/tcp --permanent"
            log_info "  sudo firewall-cmd --zone=public --add-port=9000-9100/udp --permanent"
            log_info "  sudo firewall-cmd --reload"
        fi
    else
        log_info "Firewalld not active - no firewall configuration needed"
    fi
}

# Check SELinux status
check_selinux() {
    log_info "Checking SELinux status..."
    
    if command -v getenforce &> /dev/null; then
        SELINUX_STATUS=$(getenforce)
        log_info "SELinux status: $SELINUX_STATUS"
        
        if [ "$SELINUX_STATUS" = "Enforcing" ]; then
            log_warning "SELinux is enforcing. This may cause issues with packet capture."
            log_info "For testing, you can temporarily set to permissive:"
            log_info "  sudo setenforce 0"
            log_info "For production, configure appropriate SELinux policies."
        fi
    else
        log_info "SELinux not detected"
    fi
}

# Test the installation
test_installation() {
    log_info "Testing installation..."
    
    # Test basic imports
    if python3 -c "
import bench
from bench.models import TestConfig
from bench.utils import load_config
from bench.orchestrator import TestOrchestrator
print('✓ All imports successful')
" 2>/dev/null; then
        log_success "Basic imports working"
    else
        log_error "Import test failed"
        return 1
    fi
    
    # Test configuration loading
    if python3 -c "
from bench.utils import load_config
config = load_config('config.yml')
print('✓ Configuration loaded successfully')
" 2>/dev/null; then
        log_success "Configuration loading working"
    else
        log_error "Configuration test failed"
        return 1
    fi
    
    # Test packet capture permissions
    python3 -c "
from bench.utils import check_pcap_permissions
has_permission, msg = check_pcap_permissions()
print(f'Packet capture: {msg}')
if not has_permission:
    print('⚠️  Packet capture may not work without elevated privileges')
else:
    print('✓ Packet capture permissions OK')
"
}

# Main setup function
main() {
    log_info "CongestionSim Environment Setup Starting..."
    echo
    
    # Change to script directory
    cd "$(dirname "$0")/.."
    
    # Detect environment
    detect_os
    check_python
    echo
    
    # Install dependencies
    install_system_deps
    echo
    
    # Set up Python environment
    setup_virtualenv
    install_python_deps
    test_uvloop
    echo
    
    # Configure system
    setup_pcap_permissions
    test_network_interfaces
    configure_firewall
    check_selinux
    echo
    
    # Test installation
    test_installation
    echo
    
    log_success "Environment setup completed!"
    echo
    log_info "Next steps:"
    log_info "1. Activate virtual environment: source venv/bin/activate"
    log_info "2. Review configuration: config.yml"
    log_info "3. Run tests: python -m pytest tests/"
    log_info "4. Run benchmark: python -m bench.orchestrator --config config.yml"
    echo
    
    if [ ! -f "venv/bin/activate" ]; then
        log_warning "Virtual environment not found. Please check for errors above."
    fi
}

# Run main function
main "$@"