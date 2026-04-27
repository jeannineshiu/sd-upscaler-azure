# Contributing to sd-upscaler-azure

Thank you for your interest in contributing! This document explains how to get involved.

## Ways to Contribute

- **Bug reports** — open a [bug report issue](.github/ISSUE_TEMPLATE/bug_report.md)
- **Feature requests** — open a [feature request issue](.github/ISSUE_TEMPLATE/feature_request.md)
- **Code contributions** — submit a pull request (see workflow below)
- **Documentation** — improve the README or add to `docs/`

## Development Setup

### Prerequisites

- Python 3.10+
- Docker Desktop
- A Hugging Face token ([get one here](https://huggingface.co/settings/tokens))

### 1. Fork and clone

```bash
git clone https://github.com/<your-username>/sd-upscaler-azure
cd sd-upscaler-azure
```

### 2. Create a virtual environment

```bash
python -m venv .venv
source .venv/bin/activate        # macOS/Linux
# .venv\Scripts\activate          # Windows
pip install -r requirements.txt
```

### 3. Set up environment variables

```bash
cp .env.example .env
# Edit .env and fill in your HF_TOKEN
```

### 4. Install pre-commit hooks

```bash
pip install pre-commit
pre-commit install
```

Ruff (lint + format) and basic safety checks will now run automatically before every commit.

### 5. Run locally (without Docker)

```bash
HF_TOKEN=your_token uvicorn app:app --reload --port 8000
```

### 6. Run with Docker

```bash
docker build -t sd-upscaler .
docker run -p 8000:8000 \
  --env-file .env \
  -v ~/.cache/huggingface:/root/.cache/huggingface \
  sd-upscaler
```

## Pull Request Workflow

1. **Create a branch** from `main`:
   ```bash
   git checkout -b feat/your-feature-name
   ```

2. **Make your changes** — keep commits focused and atomic.

3. **Verify the Docker build passes** before pushing:
   ```bash
   docker buildx build --platform linux/amd64 -t sd-upscaler-test .
   ```

4. **Open a PR** against `main`. Fill in the PR template and link any related issues.

5. A maintainer will review your PR. Please be responsive to feedback.

## Code Style

- Follow [PEP 8](https://peps.python.org/pep-0008/) for Python code.
- Keep functions small and focused.
- Do not commit secrets, `.env` files, or model weights.

## Commit Message Convention

Use the [Conventional Commits](https://www.conventionalcommits.org/) format:

```
feat: add GPU support via CUDA pipeline
fix: handle corrupt image bytes gracefully
docs: add architecture diagram to README
chore: bump diffusers to 0.25.0
```

## Reporting Security Vulnerabilities

Please **do not** open a public issue for security vulnerabilities. Email the maintainer directly or use GitHub's private vulnerability reporting feature.

## License

By contributing, you agree that your contributions will be licensed under the [MIT License](LICENSE).
