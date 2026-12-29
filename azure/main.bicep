// The REST API as an Azure Container App. It sleeps when nobody uses it, so it normally stays within the free monthly amount.
targetScope = 'resourceGroup'

param location string = resourceGroup().location
param image string
@secure()
@minLength(24)
param apiKey string

resource place 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'retention-environment'
  location: location
  properties: {} // no Log Analytics, because it costs money. Live logs still work: az containerapp logs show
}

resource api 'Microsoft.App/containerApps@2024-03-01' = {
  name: 'retention-api'
  location: location
  properties: {
    environmentId: place.id
    configuration: {
      ingress: { external: true, targetPort: 8001, allowInsecure: false }
      secrets: [ { name: 'api-key', value: apiKey } ]
    }
    template: {
      containers: [
        {
          name: 'api'
          image: image
          resources: { cpu: json('0.5'), memory: '1Gi' }
          env: [ { name: 'API_KEY', secretRef: 'api-key' } ]
          probes: [
            {
              type: 'Startup'
              httpGet: { path: '/health', port: 8001 }
              periodSeconds: 5
              failureThreshold: 30
            }
            {
              type: 'Liveness'
              httpGet: { path: '/health', port: 8001 }
              periodSeconds: 30
            }
          ]
        }
      ]
      scale: { minReplicas: 0, maxReplicas: 1 }
    }
  }
}

output url string = 'https://${api.properties.configuration.ingress.fqdn}'
