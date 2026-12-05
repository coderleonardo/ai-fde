from backend.main import app

OPERATIONS = {
    "adopt_proposal",
    "answer_proposal",
    "create_round_evaluation",
    "get_agent_api",
    "get_improver_instructions",
    "get_proposal_diff",
    "get_round",
    "give_verdict",
    "list_first_evaluations",
    "list_rounds",
    "read_round_results",
    "record_change_proposal",
    "record_improver_usage",
    "record_recipe_proposal",
    "record_round_stage",
    "start_round",
    "stop_round",
    "change_settings",
    "get_configuration_diff",
    "get_configuration_version",
    "get_current_configuration",
    "get_recipe_diff",
    "get_settings",
    "list_configuration_versions",
    "list_models",
    "list_recipes",
    "list_setting_changes",
    "calculate_payout",
    "add_run_claim",
    "get_claim",
    "get_customer",
    "get_evaluation",
    "get_latest_dispatch",
    "get_run",
    "get_signed_in_handler",
    "get_policy",
    "health",
    "hold_payment",
    "list_claims",
    "list_evaluations",
    "list_steps",
    "pay_claim",
    "record_decision",
    "record_step",
    "record_usage",
    "record_work",
    "release_claim",
    "run_agent",
    "sign_off_claim",
    "start_claim",
    "start_dispatch",
    "start_evaluation",
    "finish_run",
    "fail_run",
    "send_back_claim",
    "take_claim",
    "heartbeat_claim",
    "find_customers",
    "count_payouts_over_limit",
    "start_conversation",
    "list_conversations",
    "get_conversation",
    "send_message",
    "answer_confirmation",
    "record_copilot_step",
    "finish_copilot_step",
    "record_copilot_usage",
    "finish_turn",
    "pause_turn",
    "fail_turn",
    "heartbeat_run",
    "heartbeat_round",
    "fail_round",
    "record_run_model",
}


def test_the_api_keeps_its_operations():
    paths = app.openapi()["paths"].values()
    assert {op["operationId"] for ops in paths for op in ops.values()} == OPERATIONS


def test_every_operation_has_a_summary_and_no_optional_inputs():
    spec = app.openapi()
    for ops in spec["paths"].values():
        for op in ops.values():
            assert op["summary"], op["operationId"]
            assert all(p["required"] for p in op.get("parameters", []))
    for name, schema in spec["components"]["schemas"].items():
        if name.endswith("In") or name == "Line":
            assert set(schema.get("required", [])) == set(schema["properties"]), name
