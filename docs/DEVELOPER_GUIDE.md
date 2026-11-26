# EKIP Developer & Contributing Guide

## 1. Development Principles & Code Standards

EKIP is built to enterprise standards:
- **Python 3.11+ Type Safety:** Strict type annotations, Pydantic v2 schemas, and zero untyped API routes.
- **Modular Monolith Architecture:** Modules are decoupled and interact via clean repository, service, and interface boundaries.
- **Zero-Hallucination Mandate:** All citations must be strictly verified against retrieval chunk metadata.
- **Frontend Reactive Paradigm:** Angular 21.2 with Standalone Components, Angular Signals, and RxJS where appropriate.

---

## 2. Local Environment Setup

### 1. Python Virtual Environment (`uv`)
```bash
cd backend
uv venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
uv pip install -r pyproject.toml
```

### 2. Frontend Development Setup
```bash
cd frontend
npm install
npm start
```
Proxy configuration in `frontend/proxy.conf.json` maps all `/api` calls to `http://localhost:8000`.

---

## 3. Running Test Suites

Every pull request must maintain at least **75% test coverage** and pass all unit and integration tests.

### Backend Tests
```bash
cd backend

# Run complete test suite with coverage
uv run pytest

# Run specific module tests
uv run pytest tests/unit/test_agent_crag.py -v
```

### Frontend Tests (Vitest)
```bash
cd frontend

# Run single test execution
npm test -- --watch=false

# Run in watch mode for development
npm test
```

---

## 4. Creating a New Enterprise Agent Tool

To register a new tool in Phase 10's Agentic RAG framework:
1. Inherit from `BaseTool` in `backend/app/modules/agents/tools/base.py`:
   ```python
   from app.modules.agents.tools.base import BaseTool
   from app.modules.agents.schemas import ToolDefinition, ToolExecutionResult, ToolParameter

   class CustomTool(BaseTool):
       @property
       def name(self) -> str:
           return "custom_tool"

       @property
       def description(self) -> str:
           return "Description of tool behavior."

       def get_definition(self) -> ToolDefinition:
           return ToolDefinition(
               name=self.name,
               description=self.description,
               parameters=[ToolParameter(name="param1", type="string", description="Explanation")]
           )

       async def execute(self, params: dict, context: dict) -> ToolExecutionResult:
           # Tool logic here
           return ToolExecutionResult(tool_name=self.name, success=True, output={})
   ```
2. Register the tool in `backend/app/api/v1/dependencies/agents.py`:
   ```python
   registry.register(CustomTool())
   ```
3. Add unit test in `backend/tests/unit/test_agent_tools.py`.
