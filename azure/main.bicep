// The retention planner on Azure: a REST API, and a job that scores new customer files every morning.
// Nothing here uses a stored password. The job and GitHub sign in with their own identities, and each may only do its own work.
targetScope = 'resourceGroup'

param location string = resourceGroup().location
param image string
@secure()
@minLength(24)
param apiKey string
@description('Money for offers per file, in euros')
param budget int = 2000
@description('The person who may upload files and read results. Empty: nobody.')
param personId string = ''
@description('Who may deploy from GitHub: the subject that GitHub sends. Repositories made after July 2026 send their numbers too.')
param githubSubject string = 'repo:12gouravss@79088594/retention-planner@1515881385:ref:refs/heads/main'

var roles = {
  readFiles: '2a2b9908-6ea1-4ae2-8e65-a410df84e7d1' // Storage Blob Data Reader
  writeFiles: 'ba92f5b4-2d11-453d-a403-e96b0029c9fe' // Storage Blob Data Contributor
  change: 'b24988ac-6180-42a0-ab88-20f7382dd24c' // Contributor
  deployJobs: '4e3d2b60-56ae-4dc6-a233-09c8e5a82e68' // Container Apps Jobs Contributor
}

// ---------- Logs ----------

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'retention-logs'
  location: location
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
    workspaceCapping: { dailyQuotaGb: json('0.1') } // at most 3 GB a month, and 5 GB a month are free
  }
}

// ---------- Files ----------

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: 'retention${uniqueString(resourceGroup().id)}'
  location: location
  kind: 'StorageV2'
  sku: { name: 'Standard_LRS' }
  properties: {
    allowSharedKeyAccess: false // only identities, no account key
    allowBlobPublicAccess: false
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
  }

  resource blobs 'blobServices' = {
    name: 'default'
    properties: { deleteRetentionPolicy: { enabled: true, days: 7 } }
    resource incoming 'containers' = { name: 'incoming' }
    resource results 'containers' = { name: 'results' }
  }

  // Customer data should not stay longer than needed.
  resource cleaning 'managementPolicies' = {
    name: 'default'
    properties: {
      policy: {
        rules: [
          {
            name: 'delete-old-files'
            type: 'Lifecycle'
            definition: {
              filters: { blobTypes: [ 'blockBlob' ], prefixMatch: [ 'incoming/', 'results/' ] }
              actions: { baseBlob: { delete: { daysAfterModificationGreaterThan: 30 } } }
            }
          }
        ]
      }
    }
    dependsOn: [ blobs ]
  }
}

// ---------- API and job ----------

// Without a mode Azure may choose "express", and express runs no jobs. So far only preview versions know this setting.
resource place 'Microsoft.App/managedEnvironments@2025-10-02-preview' = {
  name: 'retention-environment'
  location: location
  properties: {
    #disable-next-line BCP037
    environmentMode: 'WorkloadProfiles'
    workloadProfiles: [ { name: 'Consumption', workloadProfileType: 'Consumption' } ]
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: { customerId: logs.properties.customerId, sharedKey: logs.listKeys().primarySharedKey }
    }
  }
}

// It sleeps when nobody uses it, so it normally stays within the free monthly amount.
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

resource job 'Microsoft.App/jobs@2024-03-01' = {
  name: 'retention-job'
  location: location
  identity: { type: 'SystemAssigned' }
  properties: {
    environmentId: place.id
    configuration: {
      triggerType: 'Schedule'
      scheduleTriggerConfig: { cronExpression: '0 4 * * *', parallelism: 1, replicaCompletionCount: 1 } // 04:00 UTC
      replicaTimeout: 1800
      replicaRetryLimit: 0 // the next run finishes what is missing, and a rejected file stays visible as a failed run
    }
    template: {
      containers: [
        {
          name: 'score'
          image: image
          command: [ 'python', 'score_files.py' ]
          resources: { cpu: json('0.5'), memory: '1Gi' }
          env: [
            { name: 'STORAGE_URL', value: storage.properties.primaryEndpoints.blob }
            { name: 'BUDGET', value: string(budget) }
          ]
        }
      ]
    }
  }
}

// The job may read new files and write results, and nothing else.
resource jobReads 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage::blobs::incoming.id, job.id, roles.readFiles)
  scope: storage::blobs::incoming
  properties: {
    principalId: job.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.readFiles)
  }
}

resource jobWrites 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage::blobs::results.id, job.id, roles.writeFiles)
  scope: storage::blobs::results
  properties: {
    principalId: job.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.writeFiles)
  }
}

resource personWrites 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(personId)) {
  name: guid(storage.id, personId, roles.writeFiles)
  scope: storage
  properties: {
    principalId: personId
    principalType: 'User'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.writeFiles)
  }
}

// ---------- Deployment from GitHub ----------

resource github 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'retention-github'
  location: location

  // GitHub proves with a short-lived token that it is the main branch of this repository.
  resource main 'federatedIdentityCredentials' = {
    name: 'main-branch'
    properties: {
      issuer: 'https://token.actions.githubusercontent.com'
      subject: githubSubject
      audiences: [ 'api://AzureADTokenExchange' ]
    }
  }
}

// It may change the API and the job. It can't delete the storage or change who has access.
resource githubChangesApi 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(api.id, github.id, roles.change)
  scope: api
  properties: {
    principalId: github.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.change)
  }
}

resource githubChangesJobs 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(resourceGroup().id, github.id, roles.deployJobs)
  properties: {
    principalId: github.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.deployJobs)
  }
}

output url string = 'https://${api.properties.configuration.ingress.fqdn}'
output storage string = storage.name
output githubClient string = github.properties.clientId
