"""Custom Resource handler that waits for AOSS policies to propagate."""

import time


def handler(event, context):
    request_type = event.get("RequestType", "")
    if request_type == "Delete":
        return {"PhysicalResourceId": event.get("PhysicalResourceId", "aoss-wait")}

    wait_seconds = int(event.get("ResourceProperties", {}).get("WaitSeconds", "90"))
    print(f"Waiting {wait_seconds}s for AOSS policies to propagate...")
    time.sleep(wait_seconds)
    print("Done waiting.")
    return {"PhysicalResourceId": "aoss-wait"}
