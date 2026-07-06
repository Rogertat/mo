API Endpoint :  https://reactor.adobe.io/rules/RL31c8e8c7bc034ad7ba96caabb3e1a923/rule_components

{
    "data": [
        {
            "id": "RCc3002714869a49039e588df7f0c26fab",
            "type": "rule_components",
            "attributes": {
                "created_at": "2026-04-02T13:30:32.155Z",
                "delegate_descriptor_id": "adobe-alloy::actions::update-variable",
                "deleted_at": null,
                "dirty": true,
                "name": "Adobe Experience Platform Web SDK - Update variable",
                "negate": false,
                "order": 0,
                "rule_order": 50.0,
                "timeout": 2000,
                "delay_next": true,
                "published": false,
                "published_at": null,
                "revision_number": 0,
                "updated_at": "2026-04-02T13:30:32.155Z",
                "created_by_email": "elanchezhiyan.e@xerago.com",
                "created_by_display_name": "Elanchezhiyan E",
                "updated_by_email": "elanchezhiyan.e@xerago.com",
                "updated_by_display_name": "Elanchezhiyan E",
                "settings": "{\"data\":{\"web\":{\"fillOutForm\":{\"webFormName\":\"%Form Name%\"}},\"_aeppsemea\":{\"fillOutForm\":{\"status\":\"%Form Application Status%\",\"formLoad\":{\"value\":1},\"formType\":\"%Form Category%\",\"errorMessage\":\"%Form Validation Error%\",\"adandonmentFieldName\":\"%Form Field Abandonment%\"}}},\"schema\":{\"id\":\"https://ns.adobe.com/aeppsemea/schemas/d1ecd7a931b4d40e4f741e8aef091de363e925bbd75646b\",\"version\":\"1.0\"},\"dataElementId\":\"DE8bc072663f644a2586105f8625f4dcb9\",\"dataElementName\":\"XDM Variable\"}"
            },
            "relationships": {
                "updated_with_extension_package": {
                    "links": {
                        "related": "https://reactor.adobe.io/rule_components/RCc3002714869a49039e588df7f0c26fab/updated_with_extension_package"
                    },
                    "data": {
                        "id": "EPfd38906b039d483aa87b02feaed763e4",
                        "type": "extension_packages"
                    }
                },
                "updated_with_extension": {
                    "links": {
                        "related": "https://reactor.adobe.io/rule_components/RCc3002714869a49039e588df7f0c26fab/updated_with_extension"
                    },
                    "data": {
                        "id": "EX5c51f19e088d4f68a466db892e5fa443",
                        "type": "extensions"
                    }
                },
                "extension": {
                    "links": {
                        "related": "https://reactor.adobe.io/rule_components/RCc3002714869a49039e588df7f0c26fab/extension"
                    },
                    "data": {
                        "id": "EXb7990c0f855b4c27b65256454cafd654",
                        "type": "extensions"
                    }
                },
                "notes": {
                    "links": {
                        "related": "https://reactor.adobe.io/rule_components/RCc3002714869a49039e588df7f0c26fab/notes"
                    }
                },
                "origin": {
                    "links": {
                        "related": "https://reactor.adobe.io/rule_components/RCc3002714869a49039e588df7f0c26fab/origin"
                    },
                    "data": {
                        "id": "RCc3002714869a49039e588df7f0c26fab",
                        "type": "rule_components"
                    }
                },
                "property": {
                    "links": {
                        "related": "https://reactor.adobe.io/properties/PRe53bf76dbc984ecdb39bfabe06be58fb"
                    },
                    "data": {
                        "id": "PRe53bf76dbc984ecdb39bfabe06be58fb",
                        "type": "properties"
                    }
                },
                "rules": {
                    "links": {
                        "related": "https://reactor.adobe.io/rule_components/RCc3002714869a49039e588df7f0c26fab/rules"
                    }
                }
            },
            "links": {
                "extension": "https://reactor.adobe.io/extensions/EXb7990c0f855b4c27b65256454cafd654",
                "origin": "https://reactor.adobe.io/rule_components/RCc3002714869a49039e588df7f0c26fab",
                "rules": "https://reactor.adobe.io/rule_components/RCc3002714869a49039e588df7f0c26fab/rules",
                "self": "https://reactor.adobe.io/rule_components/RCc3002714869a49039e588df7f0c26fab"
            },
            "meta": {
                "latest_revision_number": 0
            }
        },
        {
            "id": "RC0c4af505f44c445e8d529e7f1ea94d80",
            "type": "rule_components",
            "attributes": {
                "created_at": "2026-04-02T13:24:33.619Z",
                "delegate_descriptor_id": "gcoe-adobe-client-data-layer::events::datalayer-push",
                "deleted_at": null,
                "dirty": true,
                "name": "Adobe Client Data Layer - Data Pushed",
                "negate": false,
                "order": 0,
                "rule_order": 50.0,
                "timeout": 2000,
                "delay_next": true,
                "published": false,
                "published_at": null,
                "revision_number": 0,
                "updated_at": "2026-04-02T13:24:33.619Z",
                "created_by_email": "elanchezhiyan.e@xerago.com",
                "created_by_display_name": "Elanchezhiyan E",
                "updated_by_email": "elanchezhiyan.e@xerago.com",
                "updated_by_display_name": "Elanchezhiyan E",
                "settings": "{\"scope\":\"all\",\"method\":\"specificEvent\",\"eventKey\":\"formLoad\"}"
            },
            "relationships": {
                "updated_with_extension_package": {
                    "links": {
                        "related": "https://reactor.adobe.io/rule_components/RC0c4af505f44c445e8d529e7f1ea94d80/updated_with_extension_package"
                    },
                    "data": {
                        "id": "EP6e4c031a8b7640d7ac3fab013fa28b17",
                        "type": "extension_packages"
                    }
                },
                "updated_with_extension": {
                    "links": {
                        "related": "https://reactor.adobe.io/rule_components/RC0c4af505f44c445e8d529e7f1ea94d80/updated_with_extension"
                    },
                    "data": {
                        "id": "EX0807b9802a35408c881abf382b2721ee",
                        "type": "extensions"
                    }
                },
                "extension": {
                    "links": {
                        "related": "https://reactor.adobe.io/rule_components/RC0c4af505f44c445e8d529e7f1ea94d80/extension"
                    },
                    "data": {
                        "id": "EXe5498797e42548a9a21ca145f8cad208",
                        "type": "extensions"
                    }
                },
                "notes": {
                    "links": {
                        "related": "https://reactor.adobe.io/rule_components/RC0c4af505f44c445e8d529e7f1ea94d80/notes"
                    }
                },
                "origin": {
                    "links": {
                        "related": "https://reactor.adobe.io/rule_components/RC0c4af505f44c445e8d529e7f1ea94d80/origin"
                    },
                    "data": {
                        "id": "RC0c4af505f44c445e8d529e7f1ea94d80",
                        "type": "rule_components"
                    }
                },
                "property": {
                    "links": {
                        "related": "https://reactor.adobe.io/properties/PRe53bf76dbc984ecdb39bfabe06be58fb"
                    },
                    "data": {
                        "id": "PRe53bf76dbc984ecdb39bfabe06be58fb",
                        "type": "properties"
                    }
                },
                "rules": {
                    "links": {
                        "related": "https://reactor.adobe.io/rule_components/RC0c4af505f44c445e8d529e7f1ea94d80/rules"
                    }
                }
            },
            "links": {
                "extension": "https://reactor.adobe.io/extensions/EXe5498797e42548a9a21ca145f8cad208",
                "origin": "https://reactor.adobe.io/rule_components/RC0c4af505f44c445e8d529e7f1ea94d80",
                "rules": "https://reactor.adobe.io/rule_components/RC0c4af505f44c445e8d529e7f1ea94d80/rules",
                "self": "https://reactor.adobe.io/rule_components/RC0c4af505f44c445e8d529e7f1ea94d80"
            },
            "meta": {
                "latest_revision_number": 0
            }
        },
        {
            "id": "RC1ca0aee846144045898f0b86df56a451",
            "type": "rule_components",
            "attributes": {
                "created_at": "2026-04-02T13:30:32.135Z",
                "delegate_descriptor_id": "adobe-alloy::actions::send-event",
                "deleted_at": null,
                "dirty": true,
                "name": "Adobe Experience Platform Web SDK - Send event",
                "negate": false,
                "order": 1,
                "rule_order": 50.0,
                "timeout": 2000,
                "delay_next": true,
                "published": false,
                "published_at": null,
                "revision_number": 0,
                "updated_at": "2026-04-02T13:30:32.135Z",
                "created_by_email": "elanchezhiyan.e@xerago.com",
                "created_by_display_name": "Elanchezhiyan E",
                "updated_by_email": "elanchezhiyan.e@xerago.com",
                "updated_by_display_name": "Elanchezhiyan E",
                "settings": "{\"xdm\":\"%XDM Variable%\",\"type\":\"_aeppsemea.form.formLoad\",\"instanceName\":\"alloy\"}"
            },
            "relationships": {
                "updated_with_extension_package": {
                    "links": {
                        "related": "https://reactor.adobe.io/rule_components/RC1ca0aee846144045898f0b86df56a451/updated_with_extension_package"
                    },
                    "data": {
                        "id": "EPfd38906b039d483aa87b02feaed763e4",
                        "type": "extension_packages"
                    }
                },
                "updated_with_extension": {
                    "links": {
                        "related": "https://reactor.adobe.io/rule_components/RC1ca0aee846144045898f0b86df56a451/updated_with_extension"
                    },
                    "data": {
                        "id": "EX5c51f19e088d4f68a466db892e5fa443",
                        "type": "extensions"
                    }
                },
                "extension": {
                    "links": {
                        "related": "https://reactor.adobe.io/rule_components/RC1ca0aee846144045898f0b86df56a451/extension"
                    },
                    "data": {
                        "id": "EXb7990c0f855b4c27b65256454cafd654",
                        "type": "extensions"
                    }
                },
                "notes": {
                    "links": {
                        "related": "https://reactor.adobe.io/rule_components/RC1ca0aee846144045898f0b86df56a451/notes"
                    }
                },
                "origin": {
                    "links": {
                        "related": "https://reactor.adobe.io/rule_components/RC1ca0aee846144045898f0b86df56a451/origin"
                    },
                    "data": {
                        "id": "RC1ca0aee846144045898f0b86df56a451",
                        "type": "rule_components"
                    }
                },
                "property": {
                    "links": {
                        "related": "https://reactor.adobe.io/properties/PRe53bf76dbc984ecdb39bfabe06be58fb"
                    },
                    "data": {
                        "id": "PRe53bf76dbc984ecdb39bfabe06be58fb",
                        "type": "properties"
                    }
                },
                "rules": {
                    "links": {
                        "related": "https://reactor.adobe.io/rule_components/RC1ca0aee846144045898f0b86df56a451/rules"
                    }
                }
            },
            "links": {
                "extension": "https://reactor.adobe.io/extensions/EXb7990c0f855b4c27b65256454cafd654",
                "origin": "https://reactor.adobe.io/rule_components/RC1ca0aee846144045898f0b86df56a451",
                "rules": "https://reactor.adobe.io/rule_components/RC1ca0aee846144045898f0b86df56a451/rules",
                "self": "https://reactor.adobe.io/rule_components/RC1ca0aee846144045898f0b86df56a451"
            },
            "meta": {
                "latest_revision_number": 0
            }
        }
    ],
    "meta": {
        "pagination": {
            "current_page": 1,
            "next_page": null,
            "prev_page": null,
            "total_pages": 1,
            "total_count": 3
        }
    }
}