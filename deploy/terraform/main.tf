# Phase 1 of docs/deployment-plan.md. Short lived: destroy after the evidence is captured.
terraform {
  required_version = ">= 1.9"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 6.0, < 8.0"
    }
  }
}

variable "project" { type = string }

variable "region" {
  type    = string
  default = "europe-west1"
}

variable "tag" {
  type        = string
  description = "Image tag already pushed to the repository"
  default     = ""
}

variable "jwks_file" {
  type        = string
  description = "Public key set only. The signing key is never uploaded."
  default     = "../../.auth/jwks.json"
}

provider "google" {
  project = var.project
  region  = var.region
}

data "google_project" "this" {}

locals {
  repository = "${var.region}-docker.pkg.dev/${var.project}/${google_artifact_registry_repository.images.repository_id}"
  services = {
    vision = { name = "turbine-vision", port = 8801, url_env = "VISION_PUBLIC_URL" }
    mcp    = { name = "turbine-mcp", port = 8802, url_env = "MCP_PUBLIC_URL" }
  }
  # Cloud Run's fixed address form, known before the service exists.
  urls = {
    for key, service in local.services :
    key => "https://${service.name}-${data.google_project.this.number}.${var.region}.run.app"
  }
}

# Left enabled on destroy: other work in the project may use them.
resource "google_project_service" "needed" {
  for_each = toset([
    "run.googleapis.com",
    "artifactregistry.googleapis.com",
    "secretmanager.googleapis.com",
    "aiplatform.googleapis.com",
  ])
  service            = each.value
  disable_on_destroy = false
}

resource "google_artifact_registry_repository" "images" {
  repository_id = "turbine-phase1"
  location      = var.region
  format        = "DOCKER"
  depends_on    = [google_project_service.needed]
}

resource "google_secret_manager_secret" "jwks" {
  secret_id = "turbine-jwks"
  replication {
    auto {}
  }
  depends_on = [google_project_service.needed]
}

resource "google_secret_manager_secret_version" "jwks" {
  secret      = google_secret_manager_secret.jwks.id
  secret_data = file(var.jwks_file)
}

# One identity per service, each with only what it needs.
resource "google_service_account" "service" {
  for_each   = local.services
  account_id = each.value.name
}

resource "google_project_iam_member" "model_calls" {
  for_each = local.services
  project  = var.project
  role     = "roles/aiplatform.user"
  member   = "serviceAccount:${google_service_account.service[each.key].email}"
}

resource "google_secret_manager_secret_iam_member" "read_jwks" {
  for_each  = local.services
  secret_id = google_secret_manager_secret.jwks.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.service[each.key].email}"
}

resource "google_cloud_run_v2_service" "service" {
  for_each            = var.tag == "" ? {} : local.services
  name                = each.value.name
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = false

  template {
    service_account                  = google_service_account.service[each.key].email
    max_instance_request_concurrency = 8
    timeout                          = "300s"

    scaling {
      min_instance_count = 0
      max_instance_count = 1
    }

    containers {
      image = "${local.repository}/${each.key}:${var.tag}"
      ports { container_port = each.value.port }
      resources {
        limits            = { cpu = "1", memory = "1Gi" }
        cpu_idle          = true
        startup_cpu_boost = true
      }
      env {
        name  = each.value.url_env
        value = local.urls[each.key]
      }
      env {
        name  = "AUTH_ISSUER"
        value = "urn:turbine:dev-issuer"
      }
      env {
        name  = "AUTH_JWKS"
        value = "/secrets/jwks.json"
      }
      env {
        name  = "GOOGLE_CLOUD_PROJECT"
        value = var.project
      }
      env {
        name  = "GOOGLE_CLOUD_LOCATION"
        value = "eu"
      }
      volume_mounts {
        name       = "jwks"
        mount_path = "/secrets"
      }
    }

    volumes {
      name = "jwks"
      secret {
        secret = google_secret_manager_secret.jwks.secret_id
        items {
          version = "latest"
          path    = "jwks.json"
        }
      }
    }
  }

  depends_on = [
    google_secret_manager_secret_version.jwks,
    google_secret_manager_secret_iam_member.read_jwks,
    google_project_iam_member.model_calls,
  ]
}

# Public address; the application checks the tokens.
resource "google_cloud_run_v2_service_iam_member" "public" {
  for_each = google_cloud_run_v2_service.service
  name     = each.value.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "allUsers"
}

output "repository" { value = local.repository }
output "urls" { value = local.urls }
