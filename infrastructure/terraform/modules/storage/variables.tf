
variable "storage_account_name" {
  description = "Globally unique Azure Storage account name"
  type        = string
}

variable "resource_group_name" {
  description = "Azure resource group"
  type        = string
}

variable "location" {
  description = "Azure region"
  type        = string
}

variable "tags" {
  description = "Resource tags"
  type        = map(string)
}
