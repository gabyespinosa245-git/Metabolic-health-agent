variable "project_id" {
  type        = string
  description = "GCP Project ID for deploying the ADK agent."
}

variable "region" {
  type        = string
  default     = "us-central1"
  description = "GCP region for Cloud Run and Artifact Registry."
}

variable "gemini_secret_id" {
  type        = string
  default     = "gemini-api-key"
  description = "Secret Manager secret ID storing the Gemini API key."
}

variable "container_image" {
  type        = string
  default     = "us-central1-docker.pkg.dev/example/metabolic-health-adk/agent:latest"
  description = "Container image URI for Cloud Run."
}
