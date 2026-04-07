FROM mcr.microsoft.com/devcontainers/python:3.11

RUN apt-get update     && apt-get install -y --no-install-recommends curl jq     && rm -rf /var/lib/apt/lists/*

WORKDIR /workspaces/adk2-a2a-mcp-incident-mesh

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
