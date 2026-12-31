# Phase 2 of docs/deployment-plan.md: the workflow API and its database.
# Nothing here is created unless workflow = true. Destroy on the day it is created.

variable "workflow" {
  type        = bool
  description = "Also create the workflow API and its Cloud SQL database"
  default     = false
}

# Passed as TF_VAR_* from the shell. They are held in the local state file, which git ignores.
variable "db_password" {
  type      = string
  sensitive = true
  default   = ""
  validation {
    condition     = can(regex("^[0-9a-f]*$", var.db_password))
    error_message = "Use a hex string, so it is safe inside a connection URL."
  }
}

variable "vision_token" {
  type        = string
  description = "One-day token for turbine-vision with vision:inspect"
  sensitive   = true
  default     = ""
}

variable "mcp_token" {
  type        = string
  description = "One-day token for turbine-mcp with documents:read and records:read"
  sensitive   = true
  default     = ""
}

locals {
  database     = var.workflow ? 1 : 0
  run_workflow = var.workflow && var.tag != "" ? 1 : 0
  workflow_secrets = var.workflow ? {
    DATABASE_URL       = "postgresql://turbine:${var.db_password}@/turbine?host=/cloudsql/${google_sql_database_instance.workflow[0].connection_name}"
    VISION_AGENT_TOKEN = var.vision_token
    MCP_TOKEN          = var.mcp_token
  } : {}
  secret_names = var.workflow ? toset(["DATABASE_URL", "VISION_AGENT_TOKEN", "MCP_TOKEN"]) : toset([])
}

resource "google_project_service" "sql" {
  count              = local.database
  service            = "sqladmin.googleapis.com"
  disable_on_destroy = false
}

resource "google_sql_database_instance" "workflow" {
  count               = local.database
  name                = "turbine-workflow"
  region              = var.region
  database_version    = "POSTGRES_17"
  deletion_protection = false

  settings {
    edition           = "ENTERPRISE" # shared-core machines are not in the default edition
    tier              = "db-f1-micro"
    availability_type = "ZONAL"
    disk_size         = 10
    disk_autoresize   = false
    backup_configuration { enabled = false }
    # A public address with no allowed networks: only the Cloud SQL connector can reach it.
    ip_configuration { ipv4_enabled = true }
  }

  depends_on = [google_project_service.sql]
}

resource "google_sql_database" "workflow" {
  count    = local.database
  name     = "turbine"
  instance = google_sql_database_instance.workflow[0].name
  # Open connections block deleting it; deleting the instance removes it.
  deletion_policy = "ABANDON"
}

resource "google_sql_user" "workflow" {
  count    = local.database
  name     = "turbine"
  instance = google_sql_database_instance.workflow[0].name
  password = var.db_password
  # It owns the tables, so it cannot be dropped; deleting the instance removes it.
  deletion_policy = "ABANDON"
}

resource "google_secret_manager_secret" "workflow" {
  for_each  = local.secret_names
  secret_id = "turbine-${lower(replace(each.key, "_", "-"))}"
  replication {
    auto {}
  }
  depends_on = [google_project_service.needed]
}

resource "google_secret_manager_secret_version" "workflow" {
  for_each    = local.secret_names
  secret      = google_secret_manager_secret.workflow[each.key].id
  secret_data = local.workflow_secrets[each.key]
}

resource "google_service_account" "workflow" {
  count      = local.database
  account_id = "turbine-workflow"
}

resource "google_project_iam_member" "workflow" {
  for_each = var.workflow ? toset(["roles/aiplatform.user", "roles/cloudsql.client"]) : toset([])
  project  = var.project
  role     = each.value
  member   = "serviceAccount:${google_service_account.workflow[0].email}"
}

resource "google_secret_manager_secret_iam_member" "workflow" {
  for_each  = local.secret_names
  secret_id = google_secret_manager_secret.workflow[each.key].id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.workflow[0].email}"
}

resource "google_secret_manager_secret_iam_member" "workflow_jwks" {
  count     = local.database
  secret_id = google_secret_manager_secret.jwks.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.workflow[0].email}"
}

resource "google_cloud_run_v2_service" "workflow" {
  count               = local.run_workflow
  name                = "turbine-workflow"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = false

  lifecycle {
    precondition {
      condition     = var.db_password != "" && var.vision_token != "" && var.mcp_token != ""
      error_message = "db_password, vision_token and mcp_token are required with workflow = true."
    }
  }

  template {
    service_account                  = google_service_account.workflow[0].email
    max_instance_request_concurrency = 8
    timeout                          = "300s"

    # One instance: the decision lock and the rate limits are held in memory.
    scaling {
      min_instance_count = 0
      max_instance_count = 1
    }

    containers {
      image = "${local.repository}/workflow:${var.tag}"
      ports { container_port = 8800 }
      resources {
        limits            = { cpu = "1", memory = "1Gi" }
        cpu_idle          = true
        startup_cpu_boost = true
      }
      dynamic "env" {
        for_each = {
          AUTH_ISSUER           = "urn:turbine:dev-issuer"
          AUTH_JWKS             = "/secrets/jwks.json"
          GOOGLE_CLOUD_PROJECT  = var.project
          GOOGLE_CLOUD_LOCATION = "eu"
          VISION_AGENT_URL      = local.urls["vision"]
          MCP_URL               = local.urls["mcp"]
        }
        content {
          name  = env.key
          value = env.value
        }
      }
      dynamic "env" {
        for_each = local.secret_names
        content {
          name = env.value
          value_source {
            secret_key_ref {
              secret  = google_secret_manager_secret.workflow[env.value].secret_id
              version = "latest"
            }
          }
        }
      }
      volume_mounts {
        name       = "jwks"
        mount_path = "/secrets"
      }
      volume_mounts {
        name       = "cloudsql"
        mount_path = "/cloudsql"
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
    volumes {
      name = "cloudsql"
      cloud_sql_instance {
        instances = [google_sql_database_instance.workflow[0].connection_name]
      }
    }
  }

  depends_on = [
    google_secret_manager_secret_version.workflow,
    google_secret_manager_secret_version.jwks,
    google_secret_manager_secret_iam_member.workflow,
    google_secret_manager_secret_iam_member.workflow_jwks,
    google_project_iam_member.workflow,
    google_sql_database.workflow,
    google_sql_user.workflow,
    google_cloud_run_v2_service.service,
    # The workflow calls both services as it starts, so they must be public by then.
    google_cloud_run_v2_service_iam_member.public,
  ]
}

# Public address; the application checks the tokens.
resource "google_cloud_run_v2_service_iam_member" "workflow_public" {
  count    = local.run_workflow
  name     = google_cloud_run_v2_service.workflow[0].name
  location = var.region
  role     = "roles/run.invoker"
  member   = "allUsers"
}

output "workflow_url" {
  value = local.run_workflow == 1 ? google_cloud_run_v2_service.workflow[0].uri : null
}
