# Plans locaux uniquement. Le fournisseur simulé ne contacte pas Google.
mock_provider "google" {
  mock_resource "google_service_account" {
    override_during = plan
    defaults = {
      name  = "projects/predylics-example/serviceAccounts/predylics-webhook@predylics-example.iam.gserviceaccount.com"
      email = "predylics-webhook@predylics-example.iam.gserviceaccount.com"
    }
  }
}

variables {
  project       = "predylics-example"
  region        = "europe-west1"
  graph_version = "v25.0"
  image         = "europe-west1-docker.pkg.dev/predylics-example/piolet/api@sha256:0000000000000000000000000000000000000000000000000000000000000000"
}


run "preparation" {
  command = plan
  assert {
    condition     = length(google_cloud_run_v2_service.component) == 0 && length(google_cloud_scheduler_job.publish) == 0 && google_sql_database_instance.postgres.deletion_protection && google_sql_database_instance.postgres.settings[0].connector_enforcement == "REQUIRED" && google_artifact_registry_repository.images.docker_config[0].immutable_tags
    error_message = "Services avant activation ou données non protégées."
  }
}

run "runtime" {
  command = plan
  variables {
    runtime = jsondecode(file("runtime.example.json"))
  }
  assert {
    condition     = length(google_cloud_run_v2_service.component) == 2 && google_cloud_run_v2_service.component["webhook"].template[0].service_account == google_service_account.component["webhook"].email && google_cloud_run_v2_service.component["orders"].template[0].containers[0].image == var.image && length(google_cloud_run_v2_service.publisher) == 1 && length(google_monitoring_alert_policy.incident) == 1 && length(google_cloud_scheduler_job.publish) == 1
    error_message = "Identité, service, publication ou alerte manquante."
  }
  assert {
    condition     = length(google_sql_database.domain) == 1 && google_cloud_tasks_queue.domain["orders"].name == "piolet-orders" && google_cloud_tasks_queue.domain["orders"].retry_config[0].max_attempts == 5 && length(google_cloud_run_v2_service_iam_member.worker) == 1 && !contains(keys(google_secret_manager_secret_iam_member.component), "webhook-WHATSAPP_TOKEN")
    error_message = "Violation de la séparation entre réception et envoi."
  }
  assert {
    condition     = contains(keys(google_secret_manager_secret_iam_member.component), "orders-GROQ_API_KEY") && !contains(keys(google_secret_manager_secret_iam_member.component), "publisher-GROQ_API_KEY")
    error_message = "La voix doit être réservée au consommateur PIOLET."
  }
}
run "configuration_invalide" {
  command = plan
  variables {
    region        = "eu"
    project       = "INVALID"
    image         = "api:latest"
    graph_version = "25"
  }
  expect_failures = [var.project, var.image, var.region, var.graph_version]
}
run "acces_public_refuse" {
  command = plan
  variables {
    runtime = merge(jsondecode(file("runtime.example.json")), { relay_account = "allUsers" })
  }
  expect_failures = [var.runtime]
}
run "secret_non_epingle" {
  command = plan
  variables {
    runtime = merge(jsondecode(file("runtime.example.json")), { secret_versions = {} })
  }
  expect_failures = [var.runtime]
}
