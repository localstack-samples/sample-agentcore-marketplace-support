import boto3
import pytest

from stacklift import aws as stack_aws
from stacklift.turns import TurnFailed


class FailingRunner:
    def handle(self, work_item: dict, final_attempt: bool) -> None:
        raise TurnFailed("no finish_turn")


def test_a_failed_turn_is_visible_again_for_a_quick_retry(aws, monkeypatch):
    from invoker import handler as invoker

    stack_aws.client.cache_clear()
    sqs = boto3.client("sqs")
    attributes = {"FifoQueue": "true", "ContentBasedDeduplication": "true"}
    url = sqs.create_queue(QueueName="work.fifo", Attributes=attributes)["QueueUrl"]
    sqs.send_message(QueueUrl=url, MessageBody='{"ticket_id": "T-1"}', MessageGroupId="T-1")
    message = sqs.receive_message(QueueUrl=url, VisibilityTimeout=600)["Messages"][0]
    monkeypatch.setenv("WORK_QUEUE_URL", url)
    monkeypatch.setattr(invoker, "RETRY_DELAY_SECONDS", 0)
    monkeypatch.setattr(invoker, "_runner", FailingRunner)
    record = {
        "body": message["Body"],
        "receiptHandle": message["ReceiptHandle"],
        "attributes": {"ApproximateReceiveCount": "1"},
    }

    with pytest.raises(TurnFailed):
        invoker.handler({"Records": [record]}, None)

    assert sqs.receive_message(QueueUrl=url).get("Messages")
    stack_aws.client.cache_clear()
