FROM python:3.12-slim

WORKDIR /workspace

# Candidate image: instruction, task declaration, and environment
# only. Tests, solutions, evidence, and milestones are not copied in.
COPY instruction.md task.yaml ./
COPY environment/ ./environment/

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

CMD ["python3", "environment/seed_search_data.py"]
