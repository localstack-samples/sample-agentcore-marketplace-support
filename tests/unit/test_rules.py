from decimal import Decimal

import boto3

from stacklift.rules import BusinessRules, default_parameters, load_rules


def test_loads_rules_from_ssm_and_keeps_defaults_for_missing_ones(aws):
    ssm = boto3.client("ssm")
    ssm.put_parameter(Name="/app/rules/auto_refund_limit_usd", Value="50", Type="String")
    ssm.put_parameter(
        Name="/app/rules/non_returnable_categories", Value='["digital"]', Type="String"
    )
    rules = load_rules(ssm, "/app/rules")
    assert rules.auto_refund_limit_usd == Decimal("50")
    assert rules.non_returnable_categories == ("digital",)
    assert rules.return_window_days_default == BusinessRules().return_window_days_default


def test_default_parameters_round_trip(aws):
    ssm = boto3.client("ssm")
    for name, value in default_parameters().items():
        ssm.put_parameter(Name=f"/r/{name}", Value=value, Type="String")
    assert load_rules(ssm, "/r/") == BusinessRules()
