output "cloud_run_url" {
  value       = google_cloud_run_v2_service.adk_agent.uri
  description = "Deployed ADK agent Cloud Run URL."
}

output "service_account_email" {
  value       = google_service_account.agent_runner.email
  description = "Least-privilege service account for the ADK agent."
}
