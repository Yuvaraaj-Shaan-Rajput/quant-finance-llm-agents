FROM finance-bench-sandbox:latest

RUN pip install --no-cache-dir openai==1.40.0

# Copy the full adri-deliverables tree so traj_logging is importable
COPY ../  /agent/adri-deliverables/

LABEL qfbench2.interface_version="2.0"
LABEL qfbench2.agent_modes="a0,a1,a2"
LABEL qfbench2.author="Adri Katyayan"

WORKDIR /agent

ENV PYTHONPATH=/agent/adri-deliverables

ENTRYPOINT ["python", "/agent/adri-deliverables/agent/agent.py"]
CMD ["solve", "--task-dir", "/input", "--out", "/app/output", "--mode", "a1", "--max-attempts", "3"]
