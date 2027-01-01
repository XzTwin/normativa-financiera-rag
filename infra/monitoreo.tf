# Cuánto se usa, cuánto tarda, cuánto cuesta y quién se entera si algo falla.

resource "azurerm_log_analytics_workspace" "normativa" {
  name                = "normativa"
  resource_group_name = local.grupo
  location            = local.region
  sku                 = "PerGB2018"
  retention_in_days   = 30
  daily_quota_gb      = 0.15 # los primeros 5 GB del mes son gratis
}

resource "azurerm_application_insights" "normativa" {
  name                = "normativa"
  resource_group_name = local.grupo
  location            = local.region
  application_type    = "web"
  workspace_id        = azurerm_log_analytics_workspace.normativa.id
}

resource "azurerm_consumption_budget_resource_group" "mensual" {
  name              = "mensual"
  resource_group_id = data.azurerm_resource_group.normativa.id
  amount            = var.presupuesto
  time_grain        = "Monthly"

  time_period {
    start_date = formatdate("YYYY-MM-'01T00:00:00Z'", plantimestamp())
  }

  dynamic "notification" {
    for_each = [50, 100]
    content {
      operator      = "GreaterThan"
      threshold     = notification.value
      contact_roles = ["Owner"]
    }
  }

  lifecycle {
    ignore_changes = [time_period] # la fecha solo importa al crearlo
  }
}

# Cada pregunta deja una línea en el registro, sin lo que se preguntó (ver api.py). Con esas líneas
# se arma el panel.
locals {
  uso = <<-KQL
    traces
    | where message startswith '{"tipo"'
    | extend uso = parse_json(message)
    | extend tipo = tostring(uso.tipo)
  KQL

  panel = [
    {
      titulo   = "Preguntas por día y cómo terminaron"
      tipo     = "barchart"
      consulta = <<-KQL
        | where tipo == "pregunta"
        | summarize preguntas = count() by bin(timestamp, 1d), resultado = tostring(uso.modo)
      KQL
    },
    {
      titulo   = "Segundos por respuesta: la mitad tarda menos que p50 y el 95% menos que p95"
      tipo     = "timechart"
      consulta = <<-KQL
        | where tipo == "pregunta" and toint(uso.tokens_salida) > 0
        | summarize p50 = percentile(todouble(uso.segundos), 50),
            p95 = percentile(todouble(uso.segundos), 95) by bin(timestamp, 1h)
      KQL
    },
    {
      titulo   = "Dólares por día en el modelo"
      tipo     = "barchart"
      consulta = <<-KQL
        | where tipo == "pregunta"
        | summarize dolares = sum(
            toint(uso.tokens_entrada) * ${var.modelo.dolares_entrada} / 1000000.0
            + toint(uso.tokens_salida) * ${var.modelo.dolares_salida} / 1000000.0
          ) by bin(timestamp, 1d)
      KQL
    },
    {
      titulo   = "¿Te sirvió esta respuesta?"
      tipo     = "piechart"
      consulta = <<-KQL
        | where tipo == "opinion"
        | summarize respuestas = count() by opinion = iff(tobool(uso.sirvio), "Sí", "No")
      KQL
    },
    {
      titulo   = "Artículos más citados"
      tipo     = "table"
      consulta = <<-KQL
        | where tipo == "pregunta" and tostring(uso.modo) == "respuesta"
        | mv-expand articulo = uso.citas to typeof(string)
        | summarize veces = count() by articulo
        | top 15 by veces
      KQL
    },
  ]
}

resource "azurerm_application_insights_workbook" "panel" {
  name                = uuidv5("url", "normativa-financiera-rag/panel")
  display_name        = "Derechos del usuario financiero"
  resource_group_name = local.grupo
  location            = local.region
  source_id           = lower(azurerm_application_insights.normativa.id)

  data_json = jsonencode({
    version             = "Notebook/1.0"
    fallbackResourceIds = [lower(azurerm_application_insights.normativa.id)]
    items = [for parte in local.panel : {
      type = 3
      content = {
        version       = "KqlItem/1.0"
        title         = parte.titulo
        query         = "${local.uso}${parte.consulta}"
        size          = 0
        queryType     = 0
        resourceType  = "microsoft.insights/components"
        visualization = parte.tipo
        timeContext   = { durationMs = 30 * 24 * 60 * 60 * 1000 }
      }
    }]
  })
}

# Avisa por correo al dueño de la suscripción cuando el modelo está fallando.
resource "azurerm_monitor_action_group" "correo" {
  name                = "correo"
  short_name          = "correo"
  resource_group_name = local.grupo

  arm_role_receiver {
    name                    = "dueno"
    role_id                 = "8e3af657-a8ff-443c-a75c-2fe8c4bcb635" # Owner
    use_common_alert_schema = true
  }
}

resource "azurerm_monitor_scheduled_query_rules_alert_v2" "fallas" {
  name                 = "el-modelo-falla"
  display_name         = "El modelo está fallando"
  description          = "En la última hora, varias preguntas se quedaron sin respuesta del modelo."
  resource_group_name  = local.grupo
  location             = local.region
  scopes               = [azurerm_application_insights.normativa.id]
  severity             = 2
  evaluation_frequency = "PT15M"
  window_duration      = "PT1H"

  criteria {
    query                   = "traces | where message startswith 'El modelo falló'"
    time_aggregation_method = "Count"
    operator                = "GreaterThanOrEqual"
    threshold               = 3
  }

  action {
    action_groups = [azurerm_monitor_action_group.correo.id]
  }
}
