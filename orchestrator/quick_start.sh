#!/bin/bash
# Quick start script for ACI Fabric Orchestrator

set -e

echo "ACI Fabric Validation Orchestrator - Quick Start"
echo "================================================="
echo ""

# Check Python version
if ! command -v python3 &> /dev/null; then
    echo "Error: python3 not found. Please install Python 3.7 or higher."
    exit 1
fi

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
echo "Activating virtual environment..."
source venv/bin/activate

# Install dependencies
echo "Installing dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

# Check if config.yaml exists
if [ ! -f "config.yaml" ]; then
    echo "Warning: config.yaml not found. Please create it from the example."
    echo "You can copy config.yaml and edit it with your APIC hostnames."
fi

# Check if validation script exists
if [ ! -f "../aci-preupgrade-validation-script.py" ]; then
    echo "Warning: aci-preupgrade-validation-script.py not found."
    echo "Please ensure the validation script is available."
fi

echo ""
echo "Setup complete!"
echo ""
echo "Next steps:"
echo "1. Edit config.yaml with your APIC hostnames"
echo "2. Run validation: python orchestrator.py"
echo "3. Start dashboard: python dashboard.py"
echo ""
