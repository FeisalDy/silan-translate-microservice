#!/bin/bash

echo "Installing dependencies..."

pip install -r requirements.txt
pip install groq==0.9.0
pip install cerebras_cloud_sdk==1.5.0

pip install httpx==0.28.1 --force-reinstall # Must be last to avoid conflicts with other dependencies

python string_ops/build.py

echo "Installation completed successfully!"