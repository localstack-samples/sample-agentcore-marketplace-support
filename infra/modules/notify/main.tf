variable "name" {
  type = string
}

variable "notification_email" {
  description = "Optional address that receives team notifications. Empty means no email."
  type        = string
}

resource "aws_sns_topic" "notifications" {
  name = "${var.name}-notifications"
}

resource "aws_sns_topic_subscription" "team_email" {
  count = var.notification_email == "" ? 0 : 1

  topic_arn     = aws_sns_topic.notifications.arn
  protocol      = "email"
  endpoint      = var.notification_email
  filter_policy = jsonencode({ audience = ["team"] })
}

output "topic_arn" {
  value = aws_sns_topic.notifications.arn
}
