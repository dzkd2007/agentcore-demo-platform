"""AgentCore Runtime entry point for Knowledge Chat Agent."""

import os
import logging

from bedrock_agentcore.runtime import app
from strands import Agent
from strands.models.bedrock import BedrockModel

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

MODEL_ID = os.environ.get("MODEL_ID", "us.anthropic.claude-sonnet-4-20250514-v1:0")

SYSTEM_PROMPT = (
    "You are a helpful knowledge assistant. "
    "Respond in the same language the user uses."
)

model = BedrockModel(model_id=MODEL_ID)
agent = Agent(model=model, system_prompt=SYSTEM_PROMPT)


@app.entrypoint
def handler(payload, context=None):
    """Handle invocation. The second param MUST be named 'context' so that
    BedrockAgentCoreApp._takes_context() detects it and passes RequestContext
    (which carries session_id from the X-Amzn-Bedrock-AgentCore-Runtime-Session-Id header).
    """
    prompt = payload.get("prompt", "") if isinstance(payload, dict) else str(payload)

    session_id = None
    if context is not None:
        session_id = getattr(context, "session_id", None)
    logger.info("Handler called: session_id=%s", session_id)

    response = agent(prompt)
    return {"result": str(response)}
