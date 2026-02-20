# CAD AI Project

## Overview
This project is an AI-powered CAD generation tool that allows users to create and modify 3D models using natural language prompts. It leverages OpenAI's GPT-4o for planning and FreeCAD for geometry generation.

![CAD AI Piston Model](img/piston.png)

## Tech Stack
- **Backend**: FastAPI, Python, FreeCAD
- **Frontend**: Next.js, React, Three.js (for visualization)
- **AI**: OpenAI GPT-4o

## Prerequisites
- **FreeCAD 1.0**: Must be installed and accessible.
- **Python 3.10+**
- **Node.js 18+**
- **OpenAI API Key**

## Setup & Installation

### Backend
1. Navigate to the backend directory:
   ```bash
   cd backend
   ```
2. Create virtual environment and install dependencies:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. Configure environment variables:
   - Create a `.env` file (see `.env.example`).
   - Set `FREECADCMD_PATH` to your FreeCAD executable.
   - Set `OPENAI_API_KEY`.

4. Run the server:
   ```bash
   python main.py
   ```
   The API will be available at `http://localhost:8000`.

### Frontend
1. Navigate to the frontend directory:
   ```bash
   cd frontend
   ```
2. Install dependencies:
   ```bash
   npm install
   ```
3. Run the development server:
   ```bash
   npm run dev
   ```
   The application will be running at `http://localhost:3000`.

## Features
- **Text-to-CAD**: Generate 3D models from text descriptions.
- **Interactive Viewer**: View generated STL/STEP models in real-time.
- **Conversational Editing**: Modify existing models using natural language commands.
