
resource "azurerm_mssql_server" "main" {
  name                           = var.sql_server_name
  resource_group_name            = var.resource_group_name
  location                       = var.location
  version                        = "12.0"
  administrator_login            = var.sql_admin_username
  administrator_login_password   = var.sql_admin_password
  minimum_tls_version            = "1.2"

  public_network_access_enabled = true

  tags = var.tags
}

resource "azurerm_mssql_database" "main" {
  name           = var.database_name
  server_id      = azurerm_mssql_server.main.id
  sku_name       = var.database_sku
  max_size_gb    = 2
  zone_redundant = false

  tags = var.tags
}

resource "azurerm_mssql_firewall_rule" "azure_services" {
  name             = "AllowAzureServices"
  server_id        = azurerm_mssql_server.main.id
  start_ip_address = "0.0.0.0"
  end_ip_address   = "0.0.0.0"
}

resource "random_string" "sql_suffix" {
  length  = 5
  upper   = false
  special = false
}

locals {
  sql_server_name = "immigration-${var.environment}-${random_string.sql_suffix.result}"
  sql_database_name = "case-management-db"
}
