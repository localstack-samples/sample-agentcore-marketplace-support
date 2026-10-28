from typing import Any

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError


class RecordNotFound(LookupError):
    pass


class StaleWrite(RuntimeError):
    """A conditional write lost because the record changed first."""


def get_item(table, key: dict[str, Any]) -> dict[str, Any]:
    item = table.get_item(Key=key).get("Item")
    if item is None:
        raise RecordNotFound(f"{table.name}: {key}")
    return item


def query_all(table, **kwargs) -> list[dict[str, Any]]:
    items, page = [], table.query(**kwargs)
    items.extend(page["Items"])
    while "LastEvaluatedKey" in page:
        page = table.query(ExclusiveStartKey=page["LastEvaluatedKey"], **kwargs)
        items.extend(page["Items"])
    return items


def query_index(table, index: str, name: str, value: str, **kwargs) -> list[dict[str, Any]]:
    return query_all(table, IndexName=index, KeyConditionExpression=Key(name).eq(value), **kwargs)


def conditional(write, *args, **kwargs):
    try:
        return write(*args, **kwargs)
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            raise StaleWrite(str(error)) from error
        raise


def set_expression(fields: dict[str, Any]) -> tuple[str, dict[str, str], dict[str, Any]]:
    names = {f"#{name}": name for name in fields}
    values = {f":{name}": value for name, value in fields.items()}
    clause = ", ".join(f"#{name} = :{name}" for name in fields)
    return f"SET {clause}", names, values
