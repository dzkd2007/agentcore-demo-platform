"""Check the working agentcalculator runtimes for comparison."""

import boto3

REGION = "us-east-1"
ac = boto3.client("bedrock-agentcore-control", region_name=REGION)

# List all runtimes
print("All runtimes:")
resp = ac.list_agent_runtimes()
for rt in resp.get("agentRuntimeSummaries", []):
    name = rt.get("agentRuntimeName", "?")
    rid = rt.get("agentRuntimeId", "?")
    status = rt.get("status", "?")
    print(f"  {name} ({rid}): {status}")

print()

# Get details of working calculator
for rid in ["agentcalculator-pBLlKL2j2k", "agentcalculator2-48WYuc2ZVF"]:
    print(f"Details for {rid}:")
    try:
        r = ac.get_agent_runtime(agentRuntimeId=rid)
        print(f"  status: {r['status']}")
        print(f"  version: {r.get('agentRuntimeVersion')}")
        artifact = r.get("agentRuntimeArtifact", {})
        print(f"  artifact: {artifact}")
        net = r.get("networkConfiguration", {})
        print(f"  network: {net}")
    except Exception as e:
        print(f"  Error: {e}")
    print()
