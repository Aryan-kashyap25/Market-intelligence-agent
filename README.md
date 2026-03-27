# Agentic Market Research Squad 📈🤖

An intelligent, autonomous market research application powered by AI agents. This platform leverages specialized AI crews to conduct deep market intelligence gathering, sentiment analysis, and competitor analysis, providing rich, data-driven insights.

## Features ✨
- **Multi-Agent Architecture**: Under the hood, this uses an agentic workflow (via tools like CrewAI) to coordinate research tasks across different AI personas.
- **Dynamic Research Pipeline**: Analyzes companies, industries, and market trends using LLMs (Groq / Gemini).
- **Sentiment Analysis endpoint**: Fast and reliable sentiment classification of ongoing market news.
- **Supabase Integration**: Stores and retrieves generated market intelligence reports persistently.
- **Modern Full-Stack**: 
  - **Backend**: FastAPI (Python) serving REST APIs and managing the AI agent orchestration.
  - **Frontend**: Modern web interface (Next.js/React) for initiating research tasks and visualizing reports.

## Getting Started 🚀

### Prerequisites
- Python 3.10+
- Node.js & npm
- Supabase account (for database)
- Groq / Gemini API keys

### Setup
1. **Clone the repository**
   ```bash
   git clone https://github.com/Aryan-kashyap25/Market-intelligence-agent.git
   cd Market-intelligence-agent
   ```
2. **Backend Setup**
   ```bash
   cd backend
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```
   Add your `.env` variables (e.g., `GROQ_API_KEY`, `SUPABASE_URL`, `SUPABASE_KEY`).
   Start the FastAPI server:
   ```bash
   uvicorn main:app --reload --port 8001
   ```

3. **Frontend Setup**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

## License
MIT
