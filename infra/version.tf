terraform {
  required_version = ">= 1.17"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 5.16"
    }
  }

  # Terraform recuerda lo que creó en este archivo de Azure. preparar.sh crea la cuenta y el
  # despliegue le pasa su nombre.
  backend "azurerm" {
    container_name   = "estado"
    key              = "normativa.tfstate"
    use_azuread_auth = true
  }
}

provider "azurerm" {
  # GitHub solo tiene permiso sobre el grupo de recursos, así que preparar.sh activa los servicios.
  resource_provider_registrations = "none"
  features {}
}
