#!/usr/bin/env python3
"""Local debug test for ecommerce_order_agent runtime package.

Tests that the agent can:
1. Import and initialize at module level (P0 fix validation)
2. Handle a simple prompt without Gateway (graceful degradation)
3. Return {"result": "..."} format

Usage:
    OAUTH_SECRET_NAME="" uv run python tests/test_ecommerce_local.py
"""

import json
import os
import sys
import time

# Ensure no Gateway/OAuth env vars are set (local mode)
os.environ.pop("AGENTCORE_GATEWAY_ENDPOINT", None)
os.environ["OAUTH_SECRET_NAME"] = ""
os.environ.setdefault("AWS_REGION", "us-east-1")

# Add runtime_packages to path so we can import main.py directly
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "runtime_packages", "ecommerce_order_agent"))


def test_module_import():
    """Test that module-level initialization completes without error."""
    print("=" * 60)
    print("TEST 1: Module-level import and initialization")
    print("=" * 60)

    start = time.time()
    import main
    elapsed = time.time() - start

    print(f"  Import time: {elapsed:.2f}s")
    print(f"  app type: {type(main.app)}")
    print(f"  model type: {type(main.model)}")
    print(f"  agent type: {type(main.agent)}")
    print(f"  tools_loaded flag: {main._tools_loaded}")

    assert hasattr(main, "model"), "model not at module level"
    assert hasattr(main, "agent"), "agent not at module level"
    assert hasattr(main, "handler"), "handler not defined"
    assert elapsed < 30, f"Module init took {elapsed:.2f}s — exceeds 30s timeout"

    print(f"  PASS — module init in {elapsed:.2f}s (< 30s)")
    return main


def test_no_tools_graceful():
    """Verify agent runs without tools when Gateway is not configured."""
    print("\n" + "=" * 60)
    print("TEST 2: Graceful degradation without Gateway")
    print("=" * 60)

    import main
    print(f"  Gateway endpoint: '{os.environ.get('AGENTCORE_GATEWAY_ENDPOINT', '')}'")
    print(f"  OAuth secret: '{os.environ.get('OAUTH_SECRET_NAME', '')}'")
    print(f"  Tools loaded: {main._tools_loaded}")

    assert not main._tools_loaded, "Tools should not be loaded yet (lazy)"
    print("  PASS — tools not loaded yet (lazy loading)")


def test_handler_invocation(main_module):
    """Test that handler returns correct format with a simple prompt."""
    print("\n" + "=" * 60)
    print("TEST 3: Handler invocation with simple prompt")
    print("=" * 60)

    payload = {"prompt": "你好，请用一句话介绍你自己"}

    start = time.time()
    result = main_module.handler(payload)
    elapsed = time.time() - start

    print(f"  Response time: {elapsed:.2f}s")
    print(f"  Result type: {type(result)}")
    print(f"  Result keys: {list(result.keys()) if isinstance(result, dict) else 'N/A'}")

    assert isinstance(result, dict), f"Expected dict, got {type(result)}"
    assert "result" in result, f"Missing 'result' key, got keys: {list(result.keys())}"
    assert result["result"], "Empty result string"

    snippet = str(result["result"])[:200]
    print(f"  Response: {snippet}...")
    print(f"  PASS — handler returned valid response in {elapsed:.2f}s")
    return result


def main():
    print("E-Commerce Order Agent — Local Debug Test")
    print("No Gateway, no OAuth — testing basic init + response\n")

    try:
        mod = test_module_import()
        test_no_tools_graceful()
        result = test_handler_invocation(mod)

        print("\n" + "=" * 60)
        print("ALL TESTS PASSED")
        print("=" * 60)
        return True
    except Exception as e:
        print(f"\nFAILED: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    passed = main()
    sys.exit(0 if passed else 1)
