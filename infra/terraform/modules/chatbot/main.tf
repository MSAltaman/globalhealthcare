# Public Global Healthcare Atlas Advocacy Chatbot on Cloud Run:
#   - Least-privilege service account (Vertex AI + own ledger/flags bucket + logs only)
#   - No GitHub token, no Cloud Run job invocation, no BigQuery write access
#   - Scale-to-zero (min=0, max=2 instances) with monthly spend ledger & flagged-point email alerts

variable "project_id" {
  type = string
}

variable "region" {
  type = string
}

variable "env" {
  type = string
}

variable "deployer_email" {
  type = string
}

variable "notification_channel_id" {
  type = string
}

variable "core_cap_usd" {
  type    = number
  default = 10
}

variable "ext_cap_usd" {
  type    = number
  default = 4
}

variable "ext_monthly_limit" {
  type    = number
  default = 300
}

variable "grant_run_viewer" {
  type    = bool
  default = true
}

resource "google_artifact_registry_repository" "chatbot" {
  project       = var.project_id
  location      = var.region
  repository_id = "atlas-chat"
  format        = "DOCKER"
  description   = "Advocacy chatbot container images"

  cleanup_policies {
    id     = "keep-recent"
    action = "KEEP"
    most_recent_versions {
      keep_count = 10
    }
  }
}

resource "google_storage_bucket" "chat_state" {
  project                     = var.project_id
  name                        = "${var.project_id}-chat-state"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  lifecycle_rule {
    condition {
      age            = 90
      matches_prefix = ["flags/"]
    }
    action {
      type = "Delete"
    }
  }
}

resource "google_service_account" "chat" {
  project      = var.project_id
  account_id   = "atlas-chat"
  display_name = "Atlas advocacy chatbot"
}

# Strictly scoped: Vertex AI inference + Cloud Logging only (no GitHub, no Cloud Run jobs, no BigQuery).
resource "google_project_iam_member" "chat" {
  for_each = toset(["roles/aiplatform.user", "roles/logging.logWriter"])
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.chat.email}"
}

resource "google_storage_bucket_iam_member" "chat_state" {
  bucket = google_storage_bucket.chat_state.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.chat.email}"
}

resource "google_cloud_run_v2_service" "chat" {
  project             = var.project_id
  name                = "atlas-chat"
  location            = var.region
  deletion_protection = false
  ingress             = "INGRESS_TRAFFIC_ALL"

  template {
    service_account                  = google_service_account.chat.email
    timeout                          = "30s"
    max_instance_request_concurrency = 20

    scaling {
      min_instance_count = 0
      max_instance_count = 2
    }

    containers {
      # Placeholder until chat.yml pushes the chatbot image.
      image = "us-docker.pkg.dev/cloudrun/container/hello"

      resources {
        limits = { cpu = "1", memory = "512Mi" }
      }

      env {
        name  = "GOOGLE_CLOUD_PROJECT"
        value = var.project_id
      }
      env {
        name  = "GOOGLE_GENAI_USE_VERTEXAI"
        value = "True"
      }
      env {
        name  = "CHAT_ENV"
        value = var.env
      }
      env {
        name  = "CHAT_STATE_BUCKET"
        value = google_storage_bucket.chat_state.name
      }
      env {
        name  = "CHAT_CORE_CAP_USD"
        value = tostring(var.core_cap_usd)
      }
      env {
        name  = "CHAT_EXT_CAP_USD"
        value = tostring(var.ext_cap_usd)
      }
      env {
        name  = "CHAT_EXT_MONTHLY_LIMIT"
        value = tostring(var.ext_monthly_limit)
      }
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

# Public browser endpoint; requests are gated inside the service by Origin, PoW challenge, rate limits, and spend caps.
resource "google_cloud_run_v2_service_iam_member" "public_invoker" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_service.chat.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}

resource "google_artifact_registry_repository_iam_member" "deployer" {
  project    = var.project_id
  location   = var.region
  repository = google_artifact_registry_repository.chatbot.name
  role       = "roles/artifactregistry.writer"
  member     = "serviceAccount:${var.deployer_email}"
}

resource "google_cloud_run_v2_service_iam_member" "deployer" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_service.chat.name
  role     = "roles/run.developer"
  member   = "serviceAccount:${var.deployer_email}"
}

resource "google_project_iam_member" "deployer_run_viewer" {
  count   = var.grant_run_viewer ? 1 : 0
  project = var.project_id
  role    = "roles/run.viewer"
  member  = "serviceAccount:${var.deployer_email}"
}

resource "google_service_account_iam_member" "deployer_acts_as_chat" {
  service_account_id = google_service_account.chat.name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${var.deployer_email}"
}

# Notify author when a credible counterargument/gap is flagged or a budget cap is reached (rate limited by code to <=5/day).
resource "google_monitoring_alert_policy" "chat_alerts" {
  project      = var.project_id
  display_name = "Atlas chatbot flagged counterargument or cap (${var.env})"
  combiner     = "OR"

  conditions {
    display_name = "Credible counterargument flagged or chat budget cap reached"
    condition_matched_log {
      filter = "resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"${google_cloud_run_v2_service.chat.name}\" AND (jsonPayload.event=\"good_point_flagged\" OR jsonPayload.event=\"budget_cap_reached\")"
    }
  }

  alert_strategy {
    notification_rate_limit {
      period = "300s"
    }
  }

  notification_channels = [var.notification_channel_id]
}

output "service_url" {
  value = google_cloud_run_v2_service.chat.uri
}
