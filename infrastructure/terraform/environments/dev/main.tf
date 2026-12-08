
locals {
  resource_prefix = "${var.project_name}-${var.environment}"

  common_tags = {
    project     = var.project_name
    environment = var.environment
    managed_by  = "terraform"
    workload    = "case-management-api"
  }
}

resource "azurerm_resource_group" "main" {
  name     = "rg-${local.resource_prefix}"
  location = var.location

  tags = local.common_tags
}

resource "random_string" "app_suffix" {
  length  = 5
  upper   = false
  special = false
}

resource "azurerm_service_plan" "api" {
  name                = "asp-${local.resource_prefix}"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name

  os_type  = "Linux"
  sku_name = var.app_service_sku

  tags = local.common_tags
}

resource "azurerm_linux_web_app" "api" {
  name                = "${local.resource_prefix}-${random_string.app_suffix.result}"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  service_plan_id     = azurerm_service_plan.api.id

  https_only = true

  identity {
    type = "SystemAssigned"
  }

  site_config {
    always_on                         = true
    health_check_path                 = "/health"
    health_check_eviction_time_in_min = 2
    minimum_tls_version               = "1.2"

    application_stack {
      python_version = "3.11"
    }

    app_command_line = "python -m uvicorn app.main:app --host 0.0.0.0 --port 8000"
  }

  app_settings = {
    ENVIRONMENT                    = var.environment
    SCM_DO_BUILD_DURING_DEPLOYMENT = "true"
  }

  tags = local.common_tags
}

resource "random_string" "storage_suffix" {
  length  = 6
  upper   = false
  special = false
}

locals {
  storage_account_name = "immigration${var.environment}${random_string.storage_suffix.result}"
}

module "storage" {
  source = "../../modules/storage"

  storage_account_name = local.storage_account_name
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location

  tags = local.common_tags
}

resource "azurerm_role_assignment" "api_storage_blob_contributor" {
  scope                = module.storage.storage_account_id
  role_definition_name = "Storage Blob Data Contributor"

  principal_id = azurerm_linux_web_app.api.identity[0].principal_id
}

resource "random_string" "sql_suffix" {
  length  = 5
  upper   = false
  special = false
}

locals {
  sql_server_name   = "immigration-${var.environment}-${random_string.sql_suffix.result}"
  sql_database_name = "case-management-db"
}
module "sql" {
  source = "../../modules/sql"
  sql_server_name       = local.sql_server_name
  database_name         = local.sql_database_name
  resource_group_name   = azurerm_resource_group.main.name
  location              = azurerm_resource_group.main.location
  sql_admin_username = var.sql_admin_username
  sql_admin_password = var.sql_admin_password
  database_sku = "Basic"
  tags = local.common_tags
}
