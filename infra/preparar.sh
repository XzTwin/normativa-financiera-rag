#!/usr/bin/env bash
# Prepara una cuenta de Azure para que GitHub publique la aplicación. Se corre una sola vez, en
# https://shell.azure.com, con la cuenta dueña de la suscripción. Repetirlo no rompe nada.
#
# No crea contraseñas. GitHub y la aplicación se identifican con Azure, y cada uno tiene solo los
# permisos que necesita. Ninguno de los dos puede dar permisos a otros.
set -euo pipefail

GRUPO="normativa"
REGION="eastus2"
# GitHub firma cada corrida con los números del dueño y del repositorio, que nunca se repiten.
# Salen de https://api.github.com/repos/XzTwin/normativa-financiera-rag
SUJETO="repo:XzTwin@103043691/normativa-financiera-rag@1514115120:environment:produccion"

suscripcion=$(az account show --query id --output tsv)
cuenta="normativaestado$(printf %s "$suscripcion" | sha1sum | cut -c1-6)"

echo "1 de 5. Activo los servicios de Azure que se van a usar (tarda un par de minutos)"
for servicio in App CognitiveServices ContainerRegistry Insights ManagedIdentity \
  OperationalInsights Search Storage; do
  az provider register --namespace "Microsoft.$servicio" --wait &
done
wait

echo "2 de 5. Creo el grupo y el lugar donde Terraform anota lo que va creando"
grupo=$(az group create --name "$GRUPO" --location "$REGION" --query id --output tsv)
estado=$(az storage account create --name "$cuenta" --resource-group "$GRUPO" \
  --sku Standard_LRS --allow-blob-public-access false --allow-shared-key-access false \
  --min-tls-version TLS1_2 --query id --output tsv)
az storage container-rm create --name estado --storage-account "$cuenta" \
  --resource-group "$GRUPO" --output none

echo "3 de 5. Creo las dos identidades y les doy permisos solo sobre ese grupo"
permitir() { # permitir <identidad> <rol> <sobre qué>
  az role assignment create --assignee-object-id "$1" --assignee-principal-type ServicePrincipal \
    --role "$2" --scope "$3" --output none
}
app=$(az identity create --name normativa-app --resource-group "$GRUPO" \
  --query principalId --output tsv)
permitir "$app" "AcrPull" "$grupo"
permitir "$app" "Cognitive Services OpenAI User" "$grupo"

github=$(az identity create --name normativa-github --resource-group "$GRUPO" \
  --query principalId --output tsv)
permitir "$github" "Contributor" "$grupo"
permitir "$github" "Cognitive Services OpenAI User" "$grupo"
permitir "$github" "Search Service Contributor" "$grupo"
permitir "$github" "Search Index Data Contributor" "$grupo"
permitir "$github" "Storage Blob Data Contributor" "$estado"

az identity federated-credential create --name github --identity-name normativa-github \
  --resource-group "$GRUPO" --issuer https://token.actions.githubusercontent.com \
  --subject "$SUJETO" --audiences api://AzureADTokenExchange --output none

echo "4 de 5. Estos son los modelos chicos que tu cuenta puede usar, en miles de tokens por minuto"
az cognitiveservices usage list --location "$REGION" --output table --query "[?limit > \`0\` && \
  contains(name.value, 'GlobalStandard') && (contains(name.value, 'mini') || \
  contains(name.value, 'nano') || contains(name.value, 'luna') || \
  contains(name.value, 'embedding-3-small'))].{modelo: name.value, limite: limit}"

cat <<FIN

5 de 5. Falta un paso, en GitHub. Entra a
https://github.com/XzTwin/normativa-financiera-rag/settings/variables/actions
y crea estas tres variables con el botón "New repository variable". No son secretas.

AZURE_CLIENT_ID        $(az identity show --name normativa-github --resource-group "$GRUPO" \
  --query clientId --output tsv)
AZURE_TENANT_ID        $(az account show --query tenantId --output tsv)
AZURE_SUBSCRIPTION_ID  $suscripcion
FIN
