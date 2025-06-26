// Types for extension responses
export interface ExtensionResponse {
  data: {
    id: string;
    type: string;
    attributes: {
      name: string;
      settings: string;
      [key: string]: any;
    };
  };
}

// Function to create Adobe Analytics Extension
export async function createAnalyticsExtension(propertyId: string, reportSuites: {
  production: string;
  development: string;
  staging: string;
}): Promise<ExtensionResponse> {
  const response = await fetch(`https://reactor.adobe.io/properties/${propertyId}/extensions`, {
    method: 'POST',
    headers: {
      'Accept': 'application/vnd.api+json;revision=1',
      'Content-Type': 'application/vnd.api+json',
      'Authorization': `Bearer ${sessionStorage.getItem('autotag_bearer_token')}`,
      'X-Api-Key': sessionStorage.getItem('autotag_client_id') || '',
      'X-Gw-Ims-Org-Id': sessionStorage.getItem('autotag_org_id') || ''
    },
    body: JSON.stringify({
      data: {
        type: "extensions",
        attributes: {
          delegate_descriptor_id: "adobe-analytics::extensionConfiguration::config",
          settings: JSON.stringify({
            libraryCode: {
              type: "managed",
              accounts: {
                production: [reportSuites.production],
                development: [reportSuites.development],
                staging: [reportSuites.staging]
              },
              useActivityMap: true,
              scopeTrackerGlobally: false
            },
            trackerProperties: {
              currencyCode: "USD",
              trackInlineStats: true,
              trackDownloadLinks: true,
              trackExternalLinks: true,
              linkDownloadFileTypes: ["doc", "docx", "eps", "jpg", "png", "svg", "xls", "ppt", "pptx", "pdf", "xlsx", "tab", "csv", "zip", "txt", "vsd", "vxd", "xml", "js", "css", "rar", "exe", "wma", "mov", "avi", "wmv", "mp3", "wav", "m4v"]
            },
            orgId: sessionStorage.getItem('autotag_org_id')?.split('@')[0]
          })
        },
        relationships: {
          extension_package: {
            data: {
              id: "EP31dbb9c60e404ba1aa6e746d49be6f29",
              type: "extension_packages"
            }
          }
        }
      }
    })
  });

  if (!response.ok) {
    throw new Error('Failed to create Analytics extension');
  }

  return await response.json();
}

// Function to create Common Analytics Plugins Extension
export async function createAnalyticsPluginsExtension(propertyId: string): Promise<ExtensionResponse> {
  const response = await fetch(`https://reactor.adobe.io/properties/${propertyId}/extensions`, {
    method: 'POST',
    headers: {
      'Accept': 'application/vnd.api+json;revision=1',
      'Content-Type': 'application/vnd.api+json',
      'Authorization': `Bearer ${sessionStorage.getItem('autotag_bearer_token')}`,
      'X-Api-Key': sessionStorage.getItem('autotag_client_id') || '',
      'X-Gw-Ims-Org-Id': sessionStorage.getItem('autotag_org_id') || ''
    },
    body: JSON.stringify({
      data: {
        type: "extensions",
        attributes: {
          delegate_descriptor_id: "common-analytics-plugins::extensionConfiguration::config",
          revision: false,
          settings: "{\"ns\":{\"id\":\"ns\",\"obj\":\"window\",\"desc\":\"The Numbers Suite is a series of plugins that allow for...\<ol\>\<li\>zeroPad - a number of zeroes to the beginning of a number\</li\>\<li\>randomNumber - generate a random number with a specific number of digits\</li\>\<li\>twoDecimals - round a number to the closest hundreth (for currency)\</li\>\</ol\>\<p\>This plugin suite is depricated.\</p\>\",\"name\":\"Numbers Suite\",\"display\":true,\"doclink\":\"//docs.adobe.com/content/help/en/analytics/implementation/vars/plugins/numberssuite.html\",\"version\":\"1.0\",\"depricated\":true},\"pt\":{\"id\":\"pt\",\"obj\":\"tracker\",\"desc\":\"Executes a function on a list of Adobe Analytics variables.\",\"name\":\"pt\",\"display\":true,\"doclink\":\"//docs.adobe.com/content/help/en/analytics/implementation/vars/plugins/pt-plugin.html\",\"version\":\"3.0\",\"depricated\":false}}"
        },
        relationships: {
          extension_package: {
            data: {
              id: "EP88bc9a95368c457498f7139d263446ba",
              type: "extension_packages"
            }
          }
        }
      }
    })
  });

  if (!response.ok) {
    throw new Error('Failed to create Analytics Plugins extension');
  }

  return await response.json();
}

// Function to create Client Data Layer Extension
export async function createClientDataLayerExtension(propertyId: string): Promise<ExtensionResponse> {
  const response = await fetch(`https://reactor.adobe.io/properties/${propertyId}/extensions`, {
    method: 'POST',
    headers: {
      'Accept': 'application/vnd.api+json;revision=1',
      'Content-Type': 'application/vnd.api+json',
      'Authorization': `Bearer ${sessionStorage.getItem('autotag_bearer_token')}`,
      'X-Api-Key': sessionStorage.getItem('autotag_client_id') || '',
      'X-Gw-Ims-Org-Id': sessionStorage.getItem('autotag_org_id') || ''
    },
    body: JSON.stringify({
      data: {
        type: "extensions",
        attributes: {
          delegate_descriptor_id: "gcoe-adobe-client-data-layer::extensionConfiguration::config",
          settings: JSON.stringify({
            dataLayerName: "adobeDataLayer",
            injectLibrary: true
          })
        },
        relationships: {
          extension_package: {
            data: {
              id: "EP6e4c031a8b7640d7ac3fab013fa28b17",
              type: "extension_packages"
            }
          }
        }
      }
    })
  });

  if (!response.ok) {
    throw new Error('Failed to create Client Data Layer extension');
  }

  return await response.json();
}

// Function to create all extensions in parallel
export async function createAllExtensions(propertyId: string, reportSuites: {
  production: string;
  development: string;
  staging: string;
}): Promise<{
  analytics: ExtensionResponse;
  plugins: ExtensionResponse;
  dataLayer: ExtensionResponse;
}> {
  try {
    const [analytics, plugins, dataLayer] = await Promise.all([
      createAnalyticsExtension(propertyId, reportSuites),
      createAnalyticsPluginsExtension(propertyId),
      createClientDataLayerExtension(propertyId)
    ]);

    return {
      analytics,
      plugins,
      dataLayer
    };
  } catch (error) {
    console.error('Error creating extensions:', error);
    throw error;
  }
} 