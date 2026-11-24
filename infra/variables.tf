variable "target" {
  description = "Where the stack runs: aws or localstack."
  type        = string
  default     = "localstack"

  validation {
    condition     = contains(["aws", "localstack"], var.target)
    error_message = "target must be aws or localstack."
  }
}

variable "localstack_endpoint" {
  description = "LocalStack gateway as seen from this machine. Used only when target is localstack."
  type        = string
  default     = "http://localhost.localstack.cloud:4566"
}

variable "localstack_site_name" {
  description = "Fixed CloudFront distribution ID on LocalStack, so the web app is at http://<name>.cloudfront.localhost.localstack.cloud. Set when the distribution is created."
  type        = string
  default     = "agentcore"
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "project" {
  description = "Name prefix for every resource and the value of the Project tag."
  type        = string
  default     = "stacklift-support"
}

variable "model_id" {
  description = "OpenRouter model id used by the agent."
  type        = string
  default     = "google/gemini-3.8-flash"
}

variable "openai_base_url" {
  description = "OpenAI-compatible API base URL."
  type        = string
  default     = "https://openrouter.ai/api/v1"
}

variable "runtime_idle_timeout" {
  description = "Seconds an idle agent session lives."
  type        = number
  default     = 300
}

variable "runtime_max_lifetime" {
  description = "Maximum seconds an agent session lives."
  type        = number
  default     = 900
}

variable "invoker_max_concurrency" {
  description = "Maximum tickets the agent works at the same time."
  type        = number
  default     = 3
}

variable "notification_email" {
  description = "Optional address for team notifications. Empty means no email."
  type        = string
  default     = ""
}

variable "demo_mode" {
  description = "Show the persona switcher in the web app. Unset means on for LocalStack and off for AWS."
  type        = bool
  default     = null
}

variable "log_retention_days" {
  type    = number
  default = 7
}

variable "enable_long_term_memory" {
  description = "Extract customer preferences and facts into AgentCore long-term memory."
  type        = bool
  default     = false
}

variable "enable_specialist_agent" {
  description = "Route return and claim tools through a second agent runtime."
  type        = bool
  default     = false
}

variable "enable_stop_session" {
  description = "Stop the agent session when a ticket no longer needs the agent."
  type        = bool
  default     = false
}
