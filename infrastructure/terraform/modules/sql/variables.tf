variable "sql_server_name" {
  description = "Globally unique SQL server name"
  type        = string
}

variable "database_name" {
  description = "Application database name"
  type        = string
}

variable "resource_group_name" {
  description = "Resource group name"
  type        = string
}

variable "location" {
  description = "Azure region"
  type        = string
}

variable "sql_admin_username" {
  description = "SQL bootstrap administrator username"
  type        = string
  sensitive   = true
}

variable "sql_admin_password" {
  description = "SQL bootstrap administrator password"
  type        = string
  sensitive   = true
}

variable "database_sku" {
  description = "Azure SQL Database SKU"
  type        = string
  default     = "Basic"
}

variable "tags" {
  description = "Resource tags"
  type        = map(string)
}

variable "environment" {
  description = "env"
  type        = string
  default     = "dev"
}
