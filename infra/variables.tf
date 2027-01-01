variable "grupo" {
  description = "Grupo de recursos donde vive todo. Lo crea preparar.sh."
  type        = string
  default     = "normativa"
}

variable "imagen" {
  description = "Etiqueta de la imagen que se publica. El despliegue usa el commit."
  type        = string
  default     = "inicial"
}

variable "modelo" {
  description = "Modelo que redacta las respuestas, con su precio por millón de tokens."
  type = object({
    nombre          = string
    version         = string
    dolares_entrada = number
    dolares_salida  = number
  })
  default = {
    nombre          = "gpt-5.4-mini"
    version         = "2026-03-17"
    dolares_entrada = 0.75
    dolares_salida  = 4.5
  }
}

variable "presupuesto" {
  description = "Dólares al mes. Azure avisa por correo al dueño de la cuenta, pero no corta el servicio. El tope real es RAG_PREGUNTAS_POR_DIA."
  type        = number
  default     = 10
}
