variable "name" {
  type = string
}

variable "agentcore_name" {
  description = "Name prefix for AgentCore resources, which allow only letters, digits and underscores."
  type        = string
}

variable "repo_root" {
  type = string
}

variable "model_id" {
  type = string
}

variable "openai_base_url" {
  type = string
}

variable "idle_timeout" {
  type = number
}

variable "max_lifetime" {
  type = number
}

variable "openrouter_secret_arn" {
  type = string
}

variable "gateway" {
  description = "Gateway URL and the Cognito client the agent uses to call it."
  type = object({
    url               = string
    discovery_url     = string
    token_url         = string
    client_id         = string
    client_secret_arn = string
    scope             = string
  })
}

variable "enable_long_term_memory" {
  type = bool
}

variable "enable_specialist_agent" {
  type = bool
}
