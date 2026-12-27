import asyncio
from typing import Any

ORDERS = {
    "1001": {"status": "Shipped", "eta": "2026-12-29"},
    "1002": {"status": "Processing", "eta": "2026-12-31"},
}
CUSTOMERS = {
    "C001": {"name": "Alex Morgan", "tier": "gold"},
    "C002": {"name": "Sam Lee", "tier": "standard"},
}

TOOL_SCHEMAS = [
    {"name": "get_order_status", "description": "Get shipping status and estimated delivery for an order.",
     "parameters": {"type": "object", "properties": {"order_id": {"type": "string"}},
                    "required": ["order_id"], "additionalProperties": False}},
    {"name": "get_customer", "description": "Get a customer profile using the customer ID.",
     "parameters": {"type": "object", "properties": {"customer_id": {"type": "string"}},
                    "required": ["customer_id"], "additionalProperties": False}},
    {"name": "calculate_discount", "description": "Calculate a discount for a valid order subtotal and customer tier.",
     "parameters": {"type": "object", "properties": {
         "subtotal": {"type": "number", "minimum": 0},
         "tier": {"type": "string", "enum": ["standard", "gold"]}},
         "required": ["subtotal", "tier"], "additionalProperties": False}},
]

def execute_tool(name: str, arguments: dict[str, Any]) -> dict:
    try:
        if not isinstance(arguments, dict):
            return {"error": "Arguments must be a JSON object"}
        if name == "get_order_status":
            order_id = str(arguments["order_id"])
            result = ORDERS.get(order_id)
            return result or {"error": f"Order {order_id} not found"}
        if name == "get_customer":
            customer_id = str(arguments["customer_id"])
            result = CUSTOMERS.get(customer_id)
            return result or {"error": f"Customer {customer_id} not found"}
        if name == "calculate_discount":
            subtotal = float(arguments["subtotal"])
            tier = arguments["tier"]
            if subtotal < 0 or tier not in {"standard", "gold"}:
                return {"error": "Invalid subtotal or customer tier"}
            rate = 0.10 if tier == "gold" else 0.03
            discount = round(subtotal * rate, 2)
            return {"discount_rate": rate, "discount_amount": discount,
                    "final_total": round(subtotal - discount, 2)}
        return {"error": f"Unknown tool: {name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"error": f"Invalid arguments: {exc}"}

async def execute_tool_round(calls: list[dict]) -> list[dict]:
    """Execute independent calls concurrently and preserve each tool_call_id."""
    async def run(call):
        result = await asyncio.to_thread(execute_tool, call.get("name", ""), call.get("arguments", {}))
        return {"tool_call_id": call.get("tool_call_id"), "name": call.get("name"), "result": result}
    return await asyncio.gather(*(run(call) for call in calls))

async def run_tool_loop(messages: list[dict], model_step, max_rounds: int = 5) -> dict:
    """Provider-neutral tool loop. model_step(messages, schemas) returns {text, tool_calls}."""
    for round_number in range(1, max_rounds + 1):
        response = await model_step(messages, TOOL_SCHEMAS)
        calls = response.get("tool_calls", [])
        if not calls:
            return {"answer": response.get("text", ""), "rounds": round_number, "messages": messages}
        results = await execute_tool_round(calls)
        messages.append({"role": "assistant", "tool_calls": calls})
        messages.append({"role": "tool", "results": results})
    return {"answer": "Tool loop stopped after maximum rounds.", "rounds": max_rounds, "messages": messages}
