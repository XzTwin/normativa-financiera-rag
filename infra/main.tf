data "azurerm_client_config" "actual" {}

# El grupo y la identidad los crea preparar.sh, que es el único que puede dar permisos.
data "azurerm_resource_group" "normativa" {
  name = var.grupo
}

data "azurerm_user_assigned_identity" "app" {
  name                = "normativa-app"
  resource_group_name = var.grupo
}

locals {
  grupo  = data.azurerm_resource_group.normativa.name
  region = data.azurerm_resource_group.normativa.location
  # Algunos nombres no se pueden repetir en todo Azure. Este final sale de la suscripción.
  sufijo = substr(sha1(data.azurerm_client_config.actual.subscription_id), 0, 6)
  # Lo mismo que usa el despliegue para evaluar, así se mide lo que después se publica.
  aplicacion        = jsondecode(file("${path.module}/aplicacion.json"))
  direccion_modelos = "${azurerm_cognitive_account.modelos.endpoint}openai/v1/"
}

# ---------------------------------------------------------------- Modelos

resource "azurerm_cognitive_account" "modelos" {
  name                  = "normativa-modelos-${local.sufijo}"
  custom_subdomain_name = "normativa-modelos-${local.sufijo}"
  resource_group_name   = local.grupo
  location              = local.region
  kind                  = "OpenAI"
  sku_name              = "S0"
  local_auth_enabled    = false # nadie entra con una clave, solo con una identidad de Azure
}

resource "azurerm_cognitive_deployment" "chat" {
  name                 = local.aplicacion.RAG_MODELO_CHAT
  cognitive_account_id = azurerm_cognitive_account.modelos.id

  model {
    format  = "OpenAI"
    name    = var.modelo.nombre
    version = var.modelo.version
  }
  sku {
    name     = "GlobalStandard"
    capacity = 100 # miles de tokens por minuto, unas 10 preguntas
  }
}

resource "azurerm_cognitive_deployment" "embeddings" {
  name                 = local.aplicacion.RAG_MODELO_EMBEDDINGS
  cognitive_account_id = azurerm_cognitive_account.modelos.id

  model {
    format  = "OpenAI"
    name    = "text-embedding-3-small"
    version = "1"
  }
  sku {
    name     = "GlobalStandard"
    capacity = 100
  }

  depends_on = [azurerm_cognitive_deployment.chat] # Azure no acepta crear dos a la vez
}

# Solo para comparar su búsqueda con la propia (ver buscador_azure.py).
resource "azurerm_search_service" "normas" {
  name                         = "normativa-${local.sufijo}"
  resource_group_name          = local.grupo
  location                     = local.region
  sku                          = "free" # 50 MB y 3 índices. Hay una por suscripción.
  local_authentication_enabled = false
}

# ---------------------------------------------------------------- La aplicación

resource "azurerm_container_registry" "imagenes" {
  name                = "normativa${local.sufijo}"
  resource_group_name = local.grupo
  location            = local.region
  sku                 = "Standard" # gratis 12 meses en una cuenta nueva
  # Con el otro modo, el permiso de GitHub sobre el grupo no alcanzaría para subir imágenes.
  role_assignment_mode = "LegacyRegistryPermissions"
}

resource "azurerm_container_app_environment" "normativa" {
  name                       = "normativa"
  resource_group_name        = local.grupo
  location                   = local.region
  logs_destination           = "log-analytics"
  log_analytics_workspace_id = azurerm_log_analytics_workspace.normativa.id
}

resource "azurerm_container_app" "rag" {
  name                         = "derechos-financieros"
  resource_group_name          = local.grupo
  container_app_environment_id = azurerm_container_app_environment.normativa.id
  revision_mode                = "Single"

  identity {
    type         = "UserAssigned"
    identity_ids = [data.azurerm_user_assigned_identity.app.id]
  }

  registry {
    server   = azurerm_container_registry.imagenes.login_server
    identity = data.azurerm_user_assigned_identity.app.id
  }

  ingress {
    external_enabled = true
    target_port      = 8000
    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  template {
    min_replicas = 0 # sin visitas no cuesta nada, a cambio la primera espera unos segundos
    max_replicas = 1 # los límites por persona viven en la memoria de un solo servidor

    container {
      name   = "rag"
      image  = "${azurerm_container_registry.imagenes.login_server}/rag:${var.imagen}"
      cpu    = 0.5
      memory = "1Gi"

      dynamic "env" {
        for_each = merge(local.aplicacion, {
          RAG_BASE_URL                          = local.direccion_modelos
          AZURE_CLIENT_ID                       = data.azurerm_user_assigned_identity.app.client_id
          AZURE_TOKEN_CREDENTIALS               = "ManagedIdentityCredential"
          APPLICATIONINSIGHTS_CONNECTION_STRING = azurerm_application_insights.normativa.connection_string
        })
        content {
          name  = env.key
          value = env.value
        }
      }

      startup_probe {
        transport               = "HTTP"
        port                    = 8000
        path                    = "/api/estado"
        failure_count_threshold = 10 # al arrancar carga las normas y sus vectores
      }
      liveness_probe {
        transport = "HTTP"
        port      = 8000
        path      = "/api/estado"
      }
    }

    http_scale_rule {
      name                = "visitas"
      concurrent_requests = "20"
    }
  }
}
