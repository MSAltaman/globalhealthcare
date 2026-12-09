# Production settings. Project id, sign-in pool and alert email come from the pipeline.
site_id               = "healthcare-atlas"
enable_research_agent = true

# The research agent's nightly schedule (1:03, 2:03, 3:03 Chicago time).
# Unpaused 9 Dec 2026 after the first topic run (access-1: $1.45, 6.6 minutes).
# Set true to pause again; runs started by hand work either way.
research_schedule_paused = false

# Where Claude runs. Google denied Vertex AI quota for Claude on this new
# billing account (2026-11-29), so runs bill through an Anthropic API key in
# the anthropic-api-key secret. To move back once Google grants quota:
#   research_model_provider = "vertex"
research_model_provider = "anthropic"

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
