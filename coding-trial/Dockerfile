# Ambiente in cui lavora l'agente: Python + uv per i repo, Node + DeepSeek Harness.
# Versioni bloccate: dsh è un'anteprima e cambia in modo incompatibile.
FROM node:24-slim AS node

# Non slim: git e make ci sono già.
FROM python:3.12-bookworm
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm
RUN pip install --no-cache-dir uv==0.9.18 \
 && npm install -g --no-fund --no-audit @deepseek-ai/dsh@0.4.0-rc.2 \
 && npm cache clean --force
COPY dsh.patch.yml /opt/dsh.patch.yml
ENV HOME=/tmp/home UV_PYTHON=/usr/local/bin/python3 UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
WORKDIR /work
