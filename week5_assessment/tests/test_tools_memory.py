import asyncio
from app.tools import execute_tool, execute_tool_round, run_tool_loop
from app.memory import Conversation
from app.token_utils import count_tokens, trim_history
from app.costs import estimate_cost

def test_order_found():
    assert execute_tool("get_order_status",{"order_id":"1001"})["status"] == "Shipped"

def test_unknown_order_returns_error():
    assert "error" in execute_tool("get_order_status",{"order_id":"9999"})

def test_customer_invalid_arguments():
    assert "error" in execute_tool("get_customer",{})

def test_unknown_tool_returns_error():
    assert "error" in execute_tool("unknown_tool",{})

def test_discount_calculation():
    result = execute_tool("calculate_discount",{"subtotal":100,"tier":"gold"})
    assert result["final_total"] == 90

def test_parallel_tool_calls_preserve_ids():
    calls = [{"tool_call_id":"a","name":"get_order_status","arguments":{"order_id":"1001"}},
             {"tool_call_id":"b","name":"get_customer","arguments":{"customer_id":"C001"}}]
    result = asyncio.run(execute_tool_round(calls))
    assert {x["tool_call_id"] for x in result} == {"a","b"}

def test_tool_loop_stops_after_answer():
    async def model_step(messages, schemas):
        return {"text":"Finished","tool_calls":[]}
    result = asyncio.run(run_tool_loop([],model_step))
    assert result["answer"] == "Finished"

def test_conversation_retains_summary():
    convo = Conversation()
    convo.add("user","My reference code is ABC-123.")
    for i in range(14):
        convo.add("user",f"Question number {i}")
        convo.add("assistant",f"Answer number {i}")
    summary = convo.summarise_older_turns(keep_last=6)
    context = convo.build_context()
    assert "ABC-123" in summary
    assert context[0]["role"] == "system"

def test_token_count_and_trim():
    messages = [{"role":"user","content":("hello " * 100)} for _ in range(8)]
    assert count_tokens(messages) > 0
    assert len(trim_history(messages,100)) < len(messages)

def test_cost_estimate():
    assert estimate_cost(1_000_000,1_000_000,1,2) == 3
