
resource "azurerm_storage_account" "main" {
  name                     = var.storage_account_name
  resource_group_name       = var.resource_group_name
  location                 = var.location
  account_tier             = "Standard"
  account_replication_type  = "LRS"
  account_kind             = "StorageV2"

  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false
  public_network_access_enabled   = true

  shared_access_key_enabled = false

  tags = var.tags
}

resource "azurerm_storage_container" "documents" {
  name                  = "case-documents"
  storage_account_id    = azurerm_storage_account.main.id
  container_access_type  = "private"
}
