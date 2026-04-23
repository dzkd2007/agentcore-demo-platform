"""AgentCore Runtime entry point for Requirements Agent."""

import os
import logging

from bedrock_agentcore.runtime import app
from strands import Agent
from strands.models.bedrock import BedrockModel

logging.basicConfig(level=logging.INFO)

MODEL_ID = os.environ.get("MODEL_ID", "us.anthropic.claude-sonnet-4-20250514-v1:0")

SYSTEM_PROMPT = (
    "You are a requirements analyst. "
    "You analyze user requirements and output structured JSON specifications."
)

model = BedrockModel(model_id=MODEL_ID)
agent = Agent(model=model, system_prompt=SYSTEM_PROMPT)


@app.entrypoint
def handler(payload, context=None):
    """Second param must be named 'context' for BedrockAgentCoreApp to inject RequestContext."""
    prompt = payload.get("prompt", "") if isinstance(payload, dict) else str(payload)
    response = agent(prompt)
    return {"result": str(response)}
