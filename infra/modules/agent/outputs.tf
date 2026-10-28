output "runtime_arn" {
  value = aws_bedrockagentcore_agent_runtime.support.agent_runtime_arn
}

output "memory_id" {
  value = aws_bedrockagentcore_memory.conversations.id
}

output "memory_arn" {
  value = aws_bedrockagentcore_memory.conversations.arn
}
