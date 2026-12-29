set windows-shell := ["powershell.exe", "-NoProfile", "-Command"]

default: serve

serve:
    uv run python -m classroom_mcp

serve-rest:
    uv run python -m classroom_mcp.api

lint:
    uv run ruff check src/

fmt:
    uv run ruff format src/

test:
    uv run pytest tests/ -q -v

ci:
    uv run ruff check src/
    uv run ruff format src/ --check
    uv run pyright src/
    uv run pytest tests/ -q

mcpb-pack:
    powershell.exe -NoProfile -File scripts/mcpb-pack.ps1

deps:
    uv sync

# Bootstrap: install dev deps + pre-commit hook
bootstrap:
    uv sync --group dev
    uv run pre-commit install
    Write-Host "Pre-commit hooks installed." -ForegroundColor Green