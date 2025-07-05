# Configuration example for testing the FastAPI service
# Generated on: 2025-07-05T16:56:10.172448

# Sample Project Complete Details JSON Structure (from frontend)
SAMPLE_XDR_CONFIG = {
    "project_id": 248,
    "created_date": "2025-07-05T16:56:10.166Z",
    "updated_date": "2025-07-05T16:56:10.166Z",
    "project_title": "NGC Bank",
    "project_domain": "www.ngcsbanks.com",
    "project_platform": "Web",
    "details": {
        "goals": [
            {
                "goal_id": 6,
                "goal_name": "Maximize the percentage of visitors who complete desired actions, driving revenue growth and customer acquisition",
                "kpi_categories": [
                    {
                        "kpi_category_id": 2,
                        "kpi_category_name": "Conversion",
                        "kpis": [
                            {
                                "kpi_id": 9,
                                "kpi_name": "Conversion Rate",
                                "metrics": [
                                    {
                                        "metric_id": 10,
                                        "metric_name": "Form Load",
                                        "events": [
                                            {
                                                "event_id": 1,
                                                "event_name": "event40",
                                                "event_details": null,
                                                "event_scope": "Multiple",
                                                "event_trigger_type": "Page Load"
                                            }
                                        ]
                                    },
                                    {
                                        "metric_id": 11,
                                        "metric_name": "Form Start",
                                        "events": [
                                            {
                                                "event_id": 2,
                                                "event_name": "event41",
                                                "event_details": null,
                                                "event_scope": "Multiple",
                                                "event_trigger_type": "Non-Page Load"
                                            }
                                        ]
                                    },
                                    {
                                        "metric_id": 12,
                                        "metric_name": "Form Complete",
                                        "events": [
                                            {
                                                "event_id": 3,
                                                "event_name": "event42",
                                                "event_details": null,
                                                "event_scope": "Multiple",
                                                "event_trigger_type": "Page Load"
                                            }
                                        ]
                                    },
                                    {
                                        "metric_id": 13,
                                        "metric_name": "Form Steps Complete",
                                        "events": [
                                            {
                                                "event_id": 4,
                                                "event_name": "event43",
                                                "event_details": null,
                                                "event_scope": "Multiple",
                                                "event_trigger_type": "Non-Page Load"
                                            }
                                        ]
                                    },
                                    {
                                        "metric_id": 14,
                                        "metric_name": "Abandonment",
                                        "events": [
                                            {
                                                "event_id": 5,
                                                "event_name": "event44",
                                                "event_details": null,
                                                "event_scope": "Multiple",
                                                "event_trigger_type": "Page Load"
                                            }
                                        ]
                                    },
                                    {
                                        "metric_id": 15,
                                        "metric_name": "Form Completion Time",
                                        "events": [
                                            {
                                                "event_id": 6,
                                                "event_name": "event45",
                                                "event_details": null,
                                                "event_scope": "Multiple",
                                                "event_trigger_type": "Page Load"
                                            }
                                        ]
                                    },
                                    {
                                        "metric_id": 16,
                                        "metric_name": "Validation Errors",
                                        "events": [
                                            {
                                                "event_id": 7,
                                                "event_name": "event46",
                                                "event_details": null,
                                                "event_scope": "Multiple",
                                                "event_trigger_type": "Page Load"
                                            }
                                        ]
                                    }
                                ],
                                "dimensions": [
                                    {
                                        "dimension_id": 6,
                                        "dimension_name": "Form Name",
                                        "dimension_details": null,
                                        "evars": [
                                            {
                                                "evar_id": 50,
                                                "evar_name": "eVar40",
                                                "evar_details": null,
                                                "data_layer_path": []
                                            }
                                        ],
                                        "properties": [
                                            {
                                                "property_id": 6,
                                                "property_name": "Device Type",
                                                "property_details": null
                                            }
                                        ]
                                    },
                                    {
                                        "dimension_id": 7,
                                        "dimension_name": "Form Category",
                                        "dimension_details": null,
                                        "evars": [
                                            {
                                                "evar_id": 2,
                                                "evar_name": "eVar41",
                                                "evar_details": null,
                                                "data_layer_path": [
                                                    "form.name"
                                                ]
                                            }
                                        ],
                                        "properties": [
                                            {
                                                "property_id": 7,
                                                "property_name": "Field Name",
                                                "property_details": null
                                            }
                                        ]
                                    },
                                    {
                                        "dimension_id": 8,
                                        "dimension_name": "Application Status",
                                        "dimension_details": null,
                                        "evars": [
                                            {
                                                "evar_id": 3,
                                                "evar_name": "eVar42",
                                                "evar_details": null,
                                                "data_layer_path": [
                                                    "form.name"
                                                ]
                                            }
                                        ],
                                        "properties": [
                                            {
                                                "property_id": 8,
                                                "property_name": "User Type",
                                                "property_details": null
                                            }
                                        ]
                                    },
                                    {
                                        "dimension_id": 9,
                                        "dimension_name": "Field Abandonment",
                                        "dimension_details": null,
                                        "evars": [
                                            {
                                                "evar_id": 4,
                                                "evar_name": "eVar43",
                                                "evar_details": null,
                                                "data_layer_path": [
                                                    "form.name"
                                                ]
                                            }
                                        ],
                                        "properties": [
                                            {
                                                "property_id": 9,
                                                "property_name": "Segment",
                                                "property_details": null
                                            }
                                        ]
                                    },
                                    {
                                        "dimension_id": 10,
                                        "dimension_name": "Validation Error Name with Field Name",
                                        "dimension_details": null,
                                        "evars": [
                                            {
                                                "evar_id": 7,
                                                "evar_name": "eVar46",
                                                "evar_details": null,
                                                "data_layer_path": [
                                                    "form.name"
                                                ]
                                            }
                                        ],
                                        "properties": [
                                            {
                                                "property_id": 10,
                                                "property_name": "Browser",
                                                "property_details": null
                                            }
                                        ]
                                    }
                                ]
                            }
                        ]
                    }
                ]
            }
        ],
        "project_title": "NGC Bank",
        "project_domain": "www.ngcsbanks.com",
        "project_platform": "Web",
        "project_details": null
    },
    "goals": [],
    "project_details": null
}

# Sample Autotag Form Fields (from frontend autotag configuration)
SAMPLE_CREDENTIALS = {
    "client_secret": "p8e-gFEJ3oP4Rcr4YnkYwMI3usR1BxG-fQDB",
    "api_key": "e6658088e43947e1a735fb03d55a22bc",
    "ims_org": "71A2F92C57DB73627F000101@AdobeOrg",
    "technical_account_id": "COb1810b6d6b6e44b396ec27f59817a292",
    "ims": "ims-na1.adobelogin.com",
    "scopes": "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles",
    "company_id": "COb1810b6d6b6e44b396ec27f59817a292"
}
