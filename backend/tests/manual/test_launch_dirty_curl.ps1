# Manual Reactor API check for unpublished Launch resources.
# Set these environment variables before running:
#   $env:ADOBE_ACCESS_TOKEN = "<ims bearer token>"
#   $env:ADOBE_API_KEY      = "<client id>"
#   $env:ADOBE_IMS_ORG      = "<ims org id>"
#   $env:ADOBE_PROPERTY_ID  = "<launch property id>"

$ErrorActionPreference = "Stop"

$token = $env:ADOBE_ACCESS_TOKEN
$apiKey = $env:ADOBE_API_KEY
$orgId = $env:ADOBE_IMS_ORG
$propertyId = $env:ADOBE_PROPERTY_ID

if (-not $token -or -not $apiKey -or -not $orgId -or -not $propertyId) {
    Write-Error "Set ADOBE_ACCESS_TOKEN, ADOBE_API_KEY, ADOBE_IMS_ORG, and ADOBE_PROPERTY_ID."
}

$headers = @(
    "Authorization: Bearer $token"
    "x-api-key: $apiKey"
    "x-gw-ims-org-id: $orgId"
    "Accept: application/vnd.api+json;revision=1"
)

foreach ($resourceType in @("rules", "data_elements", "extensions")) {
    Write-Host "`n=== dirty $resourceType ===" -ForegroundColor Cyan
    $url = "https://reactor.adobe.io/properties/$propertyId/$resourceType?filter%5Bdirty%5D=true&page%5Bsize%5D=100"
    curl.exe -sS --globoff -X GET $url -H $headers[0] -H $headers[1] -H $headers[2] -H $headers[3]
}

Write-Host "`nDone." -ForegroundColor Green
