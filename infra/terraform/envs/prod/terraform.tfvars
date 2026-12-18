# Production settings. Project id, sign-in pool and alert email come from the pipeline.
site_id               = "healthcare-atlas"
enable_research_agent = true
enable_chatbot        = true

# The research agent's weekly maintenance schedule (Sundays 2:03 AM Chicago time).
# Switched from 3 runs/night (3 1-3 * * *) once initial country + Track B + Parts 10-11 queues finished.
# Set true to pause again; runs started by hand work either way.
research_schedule_paused = false

# Model runner for the scheduled Cloud Run research job.
# Switched from "anthropic" to "vertex_gemini" (Flash-Lite triage -> Flash draft -> cold Pro review)
# to run inside GCP Vertex AI on billing-account quota with no Anthropic API key spend.
research_model_provider = "vertex_gemini"

# The live site's address. Firebase issues the SSL certificate once the DNS
# records from the custom_domain_dns_updates output are in place. Those records
# go into the johnbojanski.com zone by hand (it lives in another project), so
# the dns block below stays unused.
custom_domain = "healthcare.johnbojanski.com"

# To let Terraform manage the records instead:
# dns = {
#   project_id = "project-that-holds-the-zone"
#   zone_name  = "example-org"
#   records    = [] # fill from the custom_domain_dns_updates output after the first apply
# }
