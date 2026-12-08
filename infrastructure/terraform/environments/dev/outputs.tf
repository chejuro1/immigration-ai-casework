output "deployment_environment" {
  description = "Deployment environment"
  value       = var.environment
}

output "azure_location" {
  description = "Azure deployment region"
  value       = var.location
}

output "resource_prefix" {
  description = "Resource naming prefix"
  value       = local.resource_prefix
}

output "resource_group_name" {
  description = "Azure Resource Group name"
  value       = azurerm_resource_group.main.name
}

output "resource_group_id" {
  description = "Azure Resource Group ID"
  value       = azurerm_resource_group.main.id
}
output "app_service_name" {
  description = "Azure App Service name"
  value       = azurerm_linux_web_app.api.name
}

output "app_service_hostname" {
  description = "App Service hostname"
  value       = azurerm_linux_web_app.api.default_hostname
}

output "app_service_url" {
  description = "App Service HTTPS URL"
  value       = "https://${azurerm_linux_web_app.api.default_hostname}"
}

output "app_service_principal_id" {
  description = "Managed Identity principal ID"
  value       = azurerm_linux_web_app.api.identity[0].principal_id
}

output "app_service_plan_id" {
  description = "App Service Plan ID"
  value       = azurerm_service_plan.api.id
}
output "storage_account_name" {
  value = module.storage.storage_account_name
}

output "storage_container_name" {
  value = module.storage.container_name
}

output "storage_blob_endpoint" {
  value = module.storage.storage_endpoint
}

output "sql_server_fqdn" {
  value = module.sql.sql_server_fqdn
}

output "sql_database_name" {
  value = module.sql.database_name
}

output "sql_server_id" {
  value = module.sql.sql_server_id
}
