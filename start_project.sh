#!/bin/bash

# Psychology Agent Startup Script (Native)

PROJECT_ROOT=$(pwd)

echo "🚀 Starting Psychology Agent Services..."

# 1. Start Agent (Port 8001)
echo "🧠 [1/3] Starting AI Agent..."
cd "$PROJECT_ROOT/agent"
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt > /dev/null 2>&1
python3 main.py > agent.log 2>&1 &
AGENT_PID=$!
echo "Agent started with PID $AGENT_PID"

# 2. Start Backend (Port 8000)
echo "🔌 [2/3] Starting Backend API..."
cd "$PROJECT_ROOT/backend"
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt > /dev/null 2>&1
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 > backend.log 2>&1 &
BACKEND_PID=$!
echo "Backend started with PID $BACKEND_PID"

# 3. Start Frontend (Port 3000)
echo "💻 [3/3] Starting Frontend..."
cd "$PROJECT_ROOT/frontend"
# Check if node_modules exists
if [ ! -d "node_modules" ]; then
    echo "Installing frontend dependencies (this may take a minute)..."
    npm install > /dev/null 2>&1
fi
npm run dev > frontend.log 2>&1 &
FRONTEND_PID=$!
echo "Frontend started with PID $FRONTEND_PID"

echo "✅ All services are launching in the background."
echo "Wait a few seconds for them to initialize..."
sleep 5

# Check if ports are listening
echo "🔍 Service Status:"
nc -zv localhost 8001 2>&1 | grep -q "succeeded" && echo "  - Agent (8001): UP" || echo "  - Agent (8001): DOWN (Initializing...)"
nc -zv localhost 8000 2>&1 | grep -q "succeeded" && echo "  - Backend (8000): UP" || echo "  - Backend (8000): DOWN (Initializing...)"
nc -zv localhost 3000 2>&1 | grep -q "succeeded" && echo "  - Frontend (3000): UP" || echo "  - Frontend (3000): DOWN (Initializing...)"

echo "------------------------------------------------"
echo "Public URL (Tunnel) will be established next."
