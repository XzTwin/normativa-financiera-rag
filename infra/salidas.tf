output "pagina" {
  value = "https://${azurerm_container_app.rag.ingress[0].fqdn}"
}

output "registro" {
  value = azurerm_container_registry.imagenes.name
}

output "modelos" {
  value = local.direccion_modelos
}

output "ai_search" {
  value = azurerm_search_service.normas.endpoint
}
